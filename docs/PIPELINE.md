# VTMAK — 시나리오 원문 → VR-Forces `.scnx` 자동생성 파이프라인 (전체 문서)

이 문서는 시나리오 원문 텍스트를 입력받아 VR-Forces 4.9 `.scnx` 시나리오
파일을 **스크립트로 결정적으로 자동 생성**하는 파이프라인의 전체 설명이다.
새 시나리오에 활용하는 방법까지 포함한다.

---

## 1. 목적과 최종 산출

- **목적**: VR-Forces에서 실행할 `.scnx` 파일을 자동 생성해, 시뮬레이션 결과를
  Data Logger로 수집하고 시공간 지식그래프(STKG) 데이터셋을 구축한다.
- **배경 전환**: 원래 Remote Control API(C++/VR-Link)로 만들려 했으나 조직 PC의
  `vl3` 라이선스 부재로 막혀, **`.scnx` 내부 파일을 직접 작성하는 방식**으로 전환.
  이 파이프라인이 그 구현체다(VR-Forces 없이 로컬에서 전 과정 + 검증).
- **최종 산출**:
  - 일차별 14개: `build/scnx/day{N}[_{M}].scnx` (각 5분)
  - 캠페인 1개: `build/campaign/campaign.scnx` (14일치 연결, 70분, 62객체)

---

## 2. 이번에 개발·개선한 것 (요약)

파이프라인 전반부(원문→events→timetable)는 이미 있었고, **후반부 `.scnx` 저작
백엔드 전체를 신규 개발**했으며 VR-Forces GUI 실측으로 다음을 해결했다.

| # | 개발/개선 | 핵심 |
|---|---|---|
| 1 | `.scnx` 저작 백엔드(`vtmak/scnx/`) 신규 | golden 레코드 복제·치환으로 실제 로드가능 파일 생성 |
| 2 | golden `.scnx` 포맷 역분석 | 컨테이너 구조·ECEF 좌표·oob/pln 구조 규명(`docs/scnx_format.md`) |
| 3 | DIS 26개 모델 확정 | golden object-type + `VRFEntityCatalog.pdf`에서 애매 8종 |
| 4 | `.omp`(object-map) 재생성 | golden uuid 참조 문제 → 내 객체 uuid로 (객체 안 뜨던 문제 해결) |
| 5 | DIS별 정확 레코드 복제 | "종류별 대표 복제"→모델 불일치 실행 hang 해결 |
| 6 | marking ASCII화 | 한글 marking이 DIS 11byte 한계 초과·깨짐·클릭불가 해결 |
| 7 | 좌표계 ECEF 확정 + 지형좌표 수확 | golden Tactical Graphics 실좌표를 이름으로 매칭 |
| 8 | Ground Clamping 요구 규명 | 고도는 클램프(표시)로 처리 — 로드 시 켜기 필수 |
| 9 | 간접사격 최소사거리(2km) 스킵 | 자기위치 사격·근거리 사격 오류 완전 제거 |
| 10 | 이름 앵커링 | 미매핑 지명을 이름 비슷한 실지형 주변에 배치 |
| 11 | 플랜 보강(백마고지 탈환) | 플랜 없던 객체에 이동/사격 기본행동 → 태스크 커버리지 49%→98% |
| 12 | jitter | 같은 지점 공유 객체 겹침 제거 |
| 13 | 캠페인 병합 + wait-duration 타이밍 | 14일치→단일 70분 시나리오, 62객체 |

---

## 3. 전체 아키텍처 (입력 → 처리 → 출력)

```
[입력 3종]                         [처리: 스크립트 체인, 전부 결정적]         [출력]
────────────                       ──────────────────────────────           ──────
① scenario_src/*.v2.txt   ─ 01 ─▶ 텍스트 세그먼트 분할
   (PDF 추출 원문 14일차)   ─ 02 ─▶ 이벤트 build/events/*.jsonl  + G1검증
                           ─ 03 ─▶ 타임테이블 build/timetable/*.csv + G2검증
② config/ (사전·좌표·매핑)  ─ 04 ─▶ 확정스펙→PLN→.scnx        + G3검증  ─▶ build/scnx/*.scnx (14)
③ golden ys2(1).scnx       ─ 05 ─▶ 14일치 병합→70분 캠페인             ─▶ build/campaign/campaign.scnx
   (포맷/레코드 템플릿)
```

- **결정적**: 같은 입력이면 언제 돌려도 동일한 `.scnx`.
- **VR-Forces 불필요**: 로컬에서 스펙 조립·PLN 생성·정합성 검증까지 전부 수행.

---

## 4. 파이프라인 단계 상세

| 스크립트 | 입력 | 출력 | 검증 | 설명 |
|---|---|---|---|---|
| `00_mine_registry.py` | 원문 | `config/*.candidates.csv` | — | 원문에서 객체·지명·행동·상태 후보 자동 채굴 |
| `01_extract_text.py` | PDF | `scenario_src/*.v2.txt` | — | PDF→일차/버전 세그먼트 |
| `02_parse_events.py` | `.v2.txt` + config | `build/events/*.jsonl` | **G1** | 문장→이벤트(문법분석 없이 최장일치+조사 판정) |
| `03_build_timetable.py` | events | `build/timetable/*.csv` | **G2** | 이벤트→객체별 타임테이블 |
| `04_compile_scnx.py` | events + config + golden | `build/scnx/*.scnx` | **G3** | 스펙 조립→PLN→`.scnx` 저작 (일차별 14개) |
| `05_build_campaign.py` | events + config + golden | `build/campaign/campaign.scnx` | **G3** | 14일치 병합→70분 단일 캠페인 |
| `harvest_golden.py` | golden `.scnx` | `config/map_pack.json`, `dis_catalog.csv` | — | 지형 실좌표·DIS를 golden에서 수확 |
| `make_terrain_probe.py` | golden | `build/probe/*.scnx` | — | (선택) 지형 고도 프로브 |

**검증 게이트**: G1(이벤트: 행위자/행동/시각/인과), G2(타임테이블: 커버리지/
연속성), G3(`.scnx`: 참조무결성/좌표/DIS/괄호/사거리). 위반은 조건 ID와 함께
보고. G3의 C3.6 FAIL 상당수는 **의도적 스킵**(사거리 미달 포병·목표없는 사격·
미분류)이라 파일 생성·작동엔 지장 없음.

---

## 5. 핵심 모듈 (`vtmak/scnx/`, 약 1,100줄)

| 모듈 | 역할 |
|---|---|
| `golden.py` | golden `.scnx` 파서 — 엔티티/라우트/점 레코드 템플릿과 boilerplate 추출 |
| `ids.py` | 결정적 UUID(uuid5) — 파일 간 ID 일관성 |
| `geometry.py` | 좌표(ECEF↔WGS84 위경도), 자동배치(bounds), **이름 앵커링** |
| `catalog.py` | `task_catalog`/`dis_catalog`/`action_task_map` 로더 |
| `plan.py` | 이벤트→PLN 태스크. 템플릿 선택·placeholder 채움·**사거리 검사**·wait-duration |
| `spec.py` | events+config→확정 스펙 조립 + **플랜 보강**(백마고지 탈환) |
| `writer.py` | golden 레코드 복제·치환으로 `.scn/.oob/.pln/.omp` 저작 + ZIP |
| `gates.py` | G3 정합성 검증 |

---

## 6. config 파일 (사용자가 관리하는 데이터)

| 파일 | 내용 | 채우는 법 |
|---|---|---|
| `entity_registry.csv` | 객체surface→object_id/entity_class/type_group/faction/무기 | 00 채굴 후 수동 검토 |
| `location_registry.csv` | 지명surface→location_id/ref_kind | 00 채굴 후 검토 |
| `action_lexicon.csv` | 행동surface→action_id/layer | 00 채굴 후 검토 |
| `state_lexicon.csv` | 상태surface→state_id | 00 채굴 후 검토 |
| `action_task_map.csv` | action_id→task_kind(move/fire_direct/fire_indirect/aim/noop…) | 수동 |
| `dis_catalog.csv` | entity_class→DIS 7튜플 (26/26 채움) | `harvest_golden.py` + `VRFEntityCatalog.pdf` |
| `map_pack.json` | 지형 실좌표(points) + 자동배치(bounds) + terrain | `harvest_golden.py`로 golden에서 수확 |
| `task_catalog.csv` | (type_group,행동)→실제 `.pln` S-expression 템플릿 | 수동(사전 구축됨) |

---

## 7. `.scnx` 내부 포맷과 저작 방식

`.scnx` = ZIP. 마스터 `.scn`(S-expression)이 하위 파일을 참조. 상세는
`docs/scnx_format.md`.

| 내부 파일 | 내용 | 생성 방식 |
|---|---|---|
| `<stem>.scn` | 마스터(terrain·하위파일·시간설정) | golden 복제 + stem/이름 치환 |
| `<stem>.oob` | 엔티티·라우트·점 (모두 `local-vrf-object`) | golden **DIS별 실제 레코드** 복제 + 위치/uuid/force/DIS/marking 치환 |
| `<stem>.pln` | 객체별 플랜 `(Plan (plan-name uuid) (Block Task…))` | spec의 PLN 태스크를 Plan 래퍼로 감쌈 |
| `<stem>.omp` | object-map(전 객체 uuid 목록) | spec 객체 uuid로 생성 |
| 나머지(.ovl/.orb/.sgr/…) | boilerplate | golden 원본 복제 |

**핵심 사실**:
- 좌표 = **ECEF geocentric 미터** (writer가 WGS84 위경도→ECEF 변환).
- 참조 표기 = `"VRF_UUID:<uuid>"`.
- 엔티티는 **DIS가 정확히 일치하는 golden 실레코드**를 복제(시스템·부품 일치 →
  로드/실행 안전).

---

## 8. 좌표·배치·플랜 로직 (핵심 규칙)

- **좌표 출처**: golden `ys2(1).scnx`의 Tactical Graphics(백마고지 정상·적 포병진지
  등 8지형)를 이름으로 매칭해 `map_pack.points`에 실좌표로. 나머지 지명은
  이름이 비슷한 실지형 주변(±250m)에 앵커링, 그 외는 지형 bounding box 안에 자동배치.
- **스케일 1.85배**: 실제 지형이 1.8km로 좁아 포병 최소사거리(2km) 미달 → 중심
  기준 1.85배 확대(상대배치 유지). `map_pack.points`에 반영됨.
- **고도**: 위경도만 결정, 고도는 0 → **VR-Forces에서 Ground Clamping(표시)로
  지형에 붙임** (로드 시 켜기 필수).
- **jitter**: 같은 지점 공유 객체를 object_id 해시로 ±25m 흩어 겹침 방지.
- **간접사격 사거리**: 사수-목표 2km 미만이면 태스크를 만들지 않음 → 오류 0.
- **플랜 보강**: 실제 이벤트가 없는 객체에 백마고지 탈환 기본행동(기동부대→
  백마고지 정상·사면으로 이동, 포병→적진지 간접사격) 부여. 커버리지 98%.
- **캠페인 타이밍**: 14일치 이벤트를 offset(i×300초)으로 연결, 태스크 사이에
  wait-duration을 넣어 각 일차 시각에 실행.

---

## 9. 실행 방법

```bash
# 전제: build/events/*.jsonl 존재 (없으면 02 먼저)
python scripts/02_parse_events.py            # 원문→이벤트 (+G1)
python scripts/03_build_timetable.py         # 이벤트→타임테이블 (+G2)

# 일차별 14개 .scnx
python scripts/04_compile_scnx.py --writer template --golden "ys2 (1).scnx"

# 캠페인 단일 70분 .scnx
python scripts/05_build_campaign.py --golden "ys2 (1).scnx"
```

---

## 10. VR-Forces에서 사용 시 (필수)

1. `.scnx` 로드
2. **`Settings → Ground Clamping` 켜기 + Cutoff 최대** ← 안 켜면 객체가 땅속/공중
3. 실행(Run). 캠페인(70분)은 **time-multiplier(배속) 5~10배**로 두면 실관찰 7~14분.
4. Data Logger로 결과 수집 → STKG.

---

## 11. 새 시나리오에 활용하는 법 (단계별)

### A. 같은 지형(Ala Moana)·같은 객체군, 다른 전개
1. 새 원문을 `scenario_src/`에 넣거나 `build/events/*.jsonl`을 교체
2. `python scripts/02_parse_events.py` → `03` → `04`(또는 `05`)
→ 끝. config 재사용.

### B. 새 지형 / 새 지명
1. VR-Forces GUI에서 새 지형에 **Tactical Graphics로 지명 배치**(이름은
   `location_registry`의 surface와 맞추기) → 저장한 golden `.scnx` 확보
2. `python scripts/harvest_golden.py --golden <새>.scnx --only coords`
   → `map_pack.json`의 실좌표·bounds 갱신
3. (포병 사거리 필요 시) 지형이 좁으면 지명을 2km+ 벌려 배치하거나 스케일 적용
4. `04`/`05` 실행

### C. 새 객체 모델(엔티티 종류) 추가
1. `entity_registry.csv`에 객체 추가(entity_class = VR-Forces 모델명)
2. GUI에 그 모델을 marking=모델명으로 배치→저장→
   `harvest_golden.py --golden <>.scnx --only dis` (또는 `VRFEntityCatalog.pdf`에서
   `dis_catalog.csv` 채움)
3. `task_catalog.csv`에 그 type_group의 행동 템플릿이 없으면 추가
4. `04`/`05` 실행

### D. 플랜 보강 대상(목표 지형) 변경
- `vtmak/scnx/spec.py`의 `_OBJECTIVES`(기동 목표)와 `_ENEMY_TARGETS`(포병 목표)
  location_id 리스트를 수정.

---

## 12. 재현성 / 한계 / 개선점

**강점**: 원문만 바꾸면 자동 생성(결정적·재현). VR-Forces 없이 검증. 테스트 59개.

**한계·개선 필요**:
1. **`map_pack` 1.85배 스케일이 일회성 적용값**으로 파일에 박힘 → `harvest_golden.py`
   재실행 시 초기화. 스케일을 config 옵션/스크립트로 넣으면 완전 재현 가능(가장 약한 부분).
2. **golden 의존**: 엔티티 레코드·boilerplate를 `ys2(1).scnx`에서 복제. golden 교체 시 재작업.
3. **플랜 보강 목표가 코드 상수**(spec.py). 다른 전투로 바꾸려면 코드 수정.
4. G3 C3.6 FAIL이 "의도적 스킵"과 "진짜 문제"를 미구분 → 리포트 정리 여지.
5. 고도가 Ground Clamping(표시) 의존 → Data Logger 고도값은 근사.
6. 4개 객체(M901 미분류)만 태스크 없음(무기체계 미확정).

---

## 13. 파일 맵

```
VTMAK/
├─ scenario_src/*.v2.txt        입력 원문 14세그먼트
├─ config/
│  ├─ entity_registry.csv · location_registry.csv · action_lexicon.csv · state_lexicon.csv
│  ├─ action_task_map.csv · dis_catalog.csv · map_pack.json
│  └─ *.candidates.csv          (00 채굴 후보)
├─ task_catalog.csv             .pln 태스크 문법 템플릿
├─ scripts/
│  ├─ 00_mine_registry · 01_extract_text · 02_parse_events · 03_build_timetable
│  ├─ 04_compile_scnx            일차별 .scnx
│  ├─ 05_build_campaign          캠페인 .scnx
│  ├─ harvest_golden             golden→좌표/DIS 수확
│  └─ make_terrain_probe         (선택) 고도 프로브
├─ vtmak/
│  ├─ config·extract·events·timetable·gates       (전반부 IR)
│  └─ scnx/ golden·ids·geometry·catalog·plan·spec·writer·gates   (.scnx 저작)
├─ tests/                        59개 (pytest)
├─ docs/ scnx_format.md · PIPELINE.md(이 문서)
├─ ys2.scnx · ys2 (1).scnx       golden 샘플
└─ build/ events/ timetable/ scnx/ campaign/   (산출물, gitignore)
```
