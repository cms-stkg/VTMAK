"""시나리오 원문에서 레지스트리 후보를 캐낸다.

entity_registry / location_registry를 손으로 채우는 것은 비현실적이므로
원문 패턴에서 후보를 뽑아 CSV 초안을 만든다. 생성된 CSV는 사람이 검토해
type_group·좌표·UUID를 채우는 것을 전제로 한다.

  엔티티: 'EntityClass( 역할명 )' — PDF 추출에서 여는 괄호가 자주 유실되므로
          닫는 괄호를 기준으로 잡고, 바로 앞의 라틴문자 구간을 클래스로 본다.
  장소:   '...에서', '...을/를 향해', '...방향으로', '...주변에' 앞의 명사구.

띄어쓰기 변형은 nz() 정규화로 하나의 키에 모이므로, 가장 자주 등장한
표기를 대표 surface로 삼는다.
"""
from __future__ import annotations

import argparse
import collections
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.config import nz  # noqa: E402

ROLE_RE = re.compile(r"([A-Za-z][A-Za-z0-9 \-]{2,30})?\s*\(?\s*"
                     r"([가-힣0-9][가-힣0-9A-Za-z·\- ]{1,28}?)\s*\)")
LOC_RE = re.compile(r"([가-힣0-9][가-힣0-9A-Za-z·\- ]{1,20}?)\s*"
                    r"(?:에서|을\s*향해|를\s*향해|방향으로|방향을|주변에|인근에)")

# 상태 전환 절은 장소가 아니라 상태를 서술하므로 채굴 전에 제거한다
TRANSITION_CLAUSE_RE = re.compile(r"[^.]*?상태에서[^.]*?상태로\s*전환[^.]*\.")
LEADING_PARTICLE_RE = re.compile(r"^(?:[두세네다섯모든]+\s*객체는|객체는|은|는|이|가|과|와|도|을|를)\s+")

# 클래스명을 못 잡았을 때 역할명 키워드로 type_group을 추정한다.
# 순서가 중요하다: '대전차팀'은 '전차'를, '박격포'는 '포병'을 포함한다.
ROLE_KEYWORD_TYPE_GROUP = [
    ("대전차", "보병 - RPG 계열"),
    ("근접화력", "보병 - RPG 계열"),
    ("박격포", "포병 - 박격포(m9333he 계열)"),
    ("자주포", "포병 - 155mm 자주포"),
    ("포병", "포병 - 155mm 자주포"),
    ("전차", "차량/장갑차 - M2HB 계열"),
    ("장갑차", "차량/장갑차 - M2HB 계열"),
    ("보급차량", "차량/장갑차 - M2HB 계열"),
    ("수송", "차량/장갑차 - M2HB 계열"),
    ("대공화기", "차량/장갑차 - M2HB 계열"),
    ("공격팀", "보병 - 소총(M4 계열)"),
    ("증원팀", "보병 - 소총(M4 계열)"),
    ("방어팀", "보병 - 소총(M4 계열)"),
    ("역습팀", "보병 - 소총(M4 계열)"),
    ("지원팀", "보병 - 소총(M4 계열)"),
    ("관측반", "보병 - 소총(M4 계열)"),
    ("지휘관", "보병 - 소총(M4 계열)"),
    ("통신", "보병 - 소총(M4 계열)"),
]

# 엔티티 클래스 → task_catalog 의 객체_타입_그룹
TYPE_GROUP = {
    "US Army M4": "보병 - 소총(M4 계열)",
    "US Army XM107": "보병 - 소총(M4 계열)",
    "Russian Soldier AK47": "보병 - 소총(M4 계열)",
    "Russian Soldier Sniper-127": "보병 - 소총(M4 계열)",
    "US Army Javelin": "보병 - RPG 계열",
    "Turkish Soldier RPG": "보병 - RPG 계열",
    "Russian Soldier SA7": "보병 - RPG 계열",
    "T 69 MBT": "차량/장갑차 - M2HB 계열",
    "T 80 MBT": "차량/장갑차 - M2HB 계열",
    "T 72 MBT": "차량/장갑차 - M2HB 계열",
    "M1A2 Abrams MBT": "차량/장갑차 - M2HB 계열",
    "LAV III APC": "차량/장갑차 - M2HB 계열",
    "M113 APC": "차량/장갑차 - M2HB 계열",
    "BTR 60 APC": "차량/장갑차 - M2HB 계열",
    "BTR 80 APC": "차량/장갑차 - M2HB 계열",
    "M1028 FMTV Canvas Cargo Truck": "차량/장갑차 - M2HB 계열",
    "M1083A1 FMTV Flatbed Truck": "차량/장갑차 - M2HB 계열",
    "GAZ 66 Truck": "차량/장갑차 - M2HB 계열",
    "M35 Truck": "차량/장갑차 - M2HB 계열",
    "ZPU 4 AA Gun": "차량/장갑차 - M2HB 계열",
    "M109 Howitzer": "포병 - 155mm 자주포",
    "AHS Krab Howitzer": "포병 - 155mm 자주포",
    "CAESAR SP Howitzer": "포병 - 155mm 자주포",
    "MO 120RT 61 Mortar": "포병 - 박격포(m9333he 계열)",
    "M901 Patriot Launcher": "미분류",
    "MIM 104 Patriot Launcher": "미분류",
}

STATE_RE = re.compile(r"([가-힣0-9A-Za-z·\- ]{2,16}?)\s*상태(?:에서|로|를)")
ACTION_RE = re.compile(r"([가-힣]{2,10})(?:을|를)?\s*"
                       r"(?:실시한다|취한다|한다|된다|입는다|감소한다|유지한다)\s*\.")

# 원문 상태어 → dataset/.../ontology/states.yaml 의 11개 상태.
# 순서가 중요하다: '공격 이동'은 '이동'을, '사격 준비'는 '사격'을 포함한다.
STATE_KEYWORD_ONTOLOGY = [
    ("전투 불능", "Destroyed"), ("전투불능", "Destroyed"), ("파괴", "Destroyed"),
    ("공격 이동", "Approaching"), ("공격이동", "Approaching"),
    ("사격 준비", "Emplaced"), ("사격준비", "Emplaced"),
    ("사격 중지", "Halted"), ("사격중지", "Halted"),
    ("후퇴", "Withdrawing"),
    ("점령", "Occupying"),
    ("제압", "Halted"), ("정차", "Halted"), ("중지", "Halted"),
    ("피격", "Engaging"), ("피해", "Engaging"), ("손상", "Engaging"),
    ("교전", "Engaging"),
    ("사격", "Firing"),
    ("조준", "Emplaced"), ("정렬", "Emplaced"), ("준비", "Emplaced"),
    ("이동", "Moving"),
    ("방어", "Occupying"),
    ("관측", "Holding"), ("감시", "Holding"), ("대기", "Holding"),
    ("적재", "Holding"), ("지휘", "Holding"), ("보고", "Holding"),
]

# 결과(OBSERVED) 계층으로 분류할 행동 키워드.
# '사격'/'공격'이 붙으면 능동 행동이므로 제외한다 — '제압사격'은 계획된
# 사격이지 결과가 아니다.
OBSERVED_KEYWORDS = ("착탄", "피격", "제압", "손상", "피해", "불능", "파괴",
                     "둔화", "감소")
ACTIVE_KEYWORDS = ("사격", "공격")

# 행동이 아니라 상태 서술의 잔재인 후보
ACTION_STOPWORDS = ("전환", "상태")

WEAPONS = {
    "보병 - 소총(M4 계열)": "M4 rifle",
    "보병 - RPG 계열": "Handheld RPG Launcher",
    "차량/장갑차 - M2HB 계열": "M2HB Machine Gun",
    "포병 - 155mm 자주포": "Indirect-Fire-Gun:M107-155mm",
    "포병 - 박격포(m9333he 계열)": "Indirect-Fire-Gun:m9333he",
}


def load_text(src: Path) -> str:
    return "".join(f.read_text(encoding="utf-8") for f in sorted(src.glob("*.v2.txt")))


def mine_entities(text: str) -> list[dict]:
    """nz 키별로 (대표 surface, 최빈 클래스, 등장수)를 모은다."""
    forms: dict[str, collections.Counter] = {}
    classes: dict[str, collections.Counter] = {}
    for m in ROLE_RE.finditer(text):
        role = _clean_role(m.group(2))
        key = nz(role)
        if len(key) < 3 or key.isdigit():
            continue
        forms.setdefault(key, collections.Counter())[role] += 1
        cls = re.sub(r"\s+", " ", m.group(1) or "").strip()
        if cls:
            classes.setdefault(key, collections.Counter())[cls] += 1

    rows = []
    for key, form_counter in sorted(forms.items(), key=lambda kv: -sum(kv[1].values())):
        surface = form_counter.most_common(1)[0][0]
        cls_counter = classes.get(key)
        entity_class = cls_counter.most_common(1)[0][0] if cls_counter else ""
        type_group = _type_group(entity_class, key)
        rows.append({
            "surface": surface,
            "object_id": _object_id(surface),
            "entity_class": entity_class,
            "type_group": type_group,
            "faction": "RED" if surface.startswith("적") else "BLUE",
            "uuid": "",
            "weapons": WEAPONS.get(type_group, ""),
            "_count": sum(form_counter.values()),
        })
    return rows


LATIN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9.\-]*")


def _clean_role(captured: str) -> str:
    """괄호 앞에서 딸려 온 앞머리를 떼고 역할명만 남긴다.

    '40 에 US Army XM107 백마고지 관측반' → '백마고지 관측반'
    '백마고지 정상 동측에서 T 72 MBT 적 전차 1' → '적 전차 1'
    '284 고지 관측반' → 그대로 (라틴 토큰이 없으므로 숫자를 보존한다)
    """
    role = re.sub(r"\s+", " ", captured).strip()
    tokens = list(LATIN_TOKEN_RE.finditer(role))
    if tokens:
        # 마지막 라틴 토큰(장비 클래스명) 뒤부터가 역할명이다.
        # 'XM107'처럼 숫자로 끝나는 클래스명을 잘라먹지 않으려면
        # 글자 단위가 아니라 토큰 단위로 끊어야 한다.
        role = role[tokens[-1].end():]
    role = re.sub(r"^\s*\d{1,2}\s*에\s*", "", role)       # '40 에 '
    role = re.sub(r"^\s*(?:에서|에게|에|과|와|,)\s*", "", role)  # 조사 잔재
    return role.strip()


def _type_group(entity_class: str, role_key: str) -> str:
    """클래스명 우선, 없으면 역할명 키워드로 추정한다."""
    by_class = {nz(k): v for k, v in TYPE_GROUP.items()}
    hit = by_class.get(nz(entity_class))
    if hit:
        return hit
    for keyword, group in ROLE_KEYWORD_TYPE_GROUP:
        if keyword in role_key:
            return group
    return "미분류"


def mine_locations(text: str, entity_keys: set[str]) -> list[dict]:
    text = TRANSITION_CLAUSE_RE.sub(" ", text)
    forms: dict[str, collections.Counter] = {}
    for m in LOC_RE.finditer(text):
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        while True:
            stripped = LEADING_PARTICLE_RE.sub("", name)
            if stripped == name:
                break
            name = stripped
        if name.endswith("상태") or name.endswith("객체"):
            continue
        key = nz(name)
        if len(key) < 3 or key in entity_keys:
            continue
        forms.setdefault(key, collections.Counter())[name] += 1

    rows = []
    for key, counter in sorted(forms.items(), key=lambda kv: -sum(kv[1].values())):
        surface = counter.most_common(1)[0][0]
        rows.append({
            "surface": surface,
            "location_id": _location_id(surface),
            "ref_kind": "COORD",
            "ref_value": "0.0 0.0 0.0",
            "_count": sum(counter.values()),
        })
    return rows


def mine_states(text: str) -> list[dict]:
    forms: dict[str, collections.Counter] = {}
    for m in STATE_RE.finditer(text):
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        while True:
            stripped = LEADING_PARTICLE_RE.sub("", name)
            if stripped == name:
                break
            name = stripped
        key = nz(name)
        if len(key) < 2 or len(key) > 10:
            continue
        forms.setdefault(key, collections.Counter())[name] += 1

    rows = []
    for key, counter in sorted(forms.items(), key=lambda kv: -sum(kv[1].values())):
        surface = counter.most_common(1)[0][0]
        rows.append({"surface": surface, "state_id": _ontology_state(key),
                     "_count": sum(counter.values())})
    return rows


def mine_actions(text: str) -> list[dict]:
    text = TRANSITION_CLAUSE_RE.sub(" ", text)
    forms: dict[str, collections.Counter] = {}
    for m in ACTION_RE.finditer(text):
        # 캡처가 탐욕적이라 조사와 '실시'가 딸려 온다.
        # '간접사격을실시' → '간접사격', '사격을' → '사격'
        name = m.group(1).strip()
        name = re.sub(r"(?:을|를)?\s*실시$", "", name)
        name = re.sub(r"(?:을|를|이|가)$", "", name)
        key = nz(name)
        if len(key) < 2 or any(w in key for w in ACTION_STOPWORDS):
            continue
        forms.setdefault(key, collections.Counter())[name] += 1

    rows = []
    for key, counter in sorted(forms.items(), key=lambda kv: -sum(kv[1].values())):
        surface = counter.most_common(1)[0][0]
        observed = (any(k in key for k in OBSERVED_KEYWORDS)
                    and not any(k in key for k in ACTIVE_KEYWORDS))
        rows.append({
            "surface": surface,
            "action_id": "ACT_" + re.sub(r"[^0-9A-Za-z가-힣]", "", surface),
            # L4는 시뮬레이션 결과이므로 plan에 넣지 않는다. 나머지는 일단
            # L1로 두고, catalog 대조에서 미매핑으로 걸리면 사람이 L2/L3로
            # 옮기며 expansion을 채운다.
            "layer": "L4" if observed else "L1",
            "expansion": "",
            "kg_relation": "firesAt" if observed else "",
            "_count": sum(counter.values()),
        })
    return rows


def _ontology_state(key: str) -> str:
    for keyword, state in STATE_KEYWORD_ONTOLOGY:
        if nz(keyword) in key:
            return state
    return "Unknown"


def _object_id(surface: str) -> str:
    return "OBJ_" + re.sub(r"[^0-9A-Za-z가-힣]", "", surface)


def _location_id(surface: str) -> str:
    return "LOC_" + re.sub(r"[^0-9A-Za-z가-힣]", "", surface)


# 사람이 채우는 칸. 덮어쓰기 대상 파일에 이미 값이 있으면 보존한다.
HAND_FILLED = {"expansion", "layer", "kg_relation", "uuid", "ref_value",
               "ref_kind", "type_group", "state_id"}


def _merge_hand_filled(path: Path, rows: list[dict], key: str) -> None:
    """기존 파일에서 사람이 채운 칸을 가져와 덮어쓰기를 막는다.

    좌표·UUID·expansion을 손으로 채운 뒤 --suffix "" 로 재채굴하면 그 값이
    통째로 날아간다. 같은 surface가 있으면 사람이 채운 칸을 물려받는다.
    """
    if not path.exists():
        return
    with open(path, encoding="utf-8-sig", newline="") as f:
        old = {nz(r.get(key, "")): r for r in csv.DictReader(f)}
    for r in rows:
        prev = old.get(nz(r.get(key, "")))
        if not prev:
            continue
        for col in HAND_FILLED & set(r) & set(prev):
            if prev[col]:
                r[col] = prev[col]


def _write(path: Path, rows: list[dict], fields: list[str], min_count: int) -> int:
    kept = [r for r in rows if r["_count"] >= min_count]
    _merge_hand_filled(path, kept, fields[0])
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in kept:
            w.writerow({k: r[k] for k in fields})
    return len(kept)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--src", default="scenario_src")
    p.add_argument("--out", default="config", help="후보 CSV 출력 디렉터리")
    p.add_argument("--suffix", default=".candidates",
                   help="기존 파일을 덮지 않도록 붙이는 접미사. ''이면 덮어쓴다")
    p.add_argument("--min-count", type=int, default=1)
    a = p.parse_args()

    text = re.sub(r"\s+", " ", load_text(Path(a.src)))
    ents = mine_entities(text)
    locs = mine_locations(text, {nz(e["surface"]) for e in ents})
    states = mine_states(text)
    actions = mine_actions(text)

    out = Path(a.out)
    ne = _write(out / f"entity_registry{a.suffix}.csv", ents,
                ["surface", "object_id", "entity_class", "type_group",
                 "faction", "uuid", "weapons"], a.min_count)
    nl = _write(out / f"location_registry{a.suffix}.csv", locs,
                ["surface", "location_id", "ref_kind", "ref_value"], a.min_count)
    ns = _write(out / f"state_lexicon{a.suffix}.csv", states,
                ["surface", "state_id"], a.min_count)
    na = _write(out / f"action_lexicon{a.suffix}.csv", actions,
                ["surface", "action_id", "layer", "expansion", "kg_relation"],
                a.min_count)
    unclassified = [e["surface"] for e in ents if e["type_group"] == "미분류"]
    unknown_states = [s["surface"] for s in states if s["state_id"] == "Unknown"]
    print(f"엔티티 {ne} / 장소 {nl} / 상태 {ns} / 행동 {na} 후보 → {out}")
    if unclassified:
        print(f"type_group 미분류 {len(unclassified)}개: {unclassified[:10]}")
    if unknown_states:
        print(f"온톨로지 미매핑 상태 {len(unknown_states)}개: {unknown_states[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
