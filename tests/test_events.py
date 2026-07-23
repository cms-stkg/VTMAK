import pytest

from vtmak.config import Registry
from vtmak.events import parse_segment


@pytest.fixture
def reg(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "entity_registry.csv").write_text(
        "surface,object_id,entity_class,type_group,faction,uuid,weapons\n"
        "아군 박격포 1,BLUE_MTR_1,MO 120RT 61 Mortar,포병 - 박격포(m9333he 계열),BLUE,u1,Indirect-Fire-Gun:m9333he\n"
        "적 제 340 연대 공격팀 1,RED_ATK_1,Russian Soldier AK47,보병 - 소총(M4 계열),RED,u2,M4 rifle\n",
        encoding="utf-8",
    )
    (cfg / "location_registry.csv").write_text(
        "surface,location_id,ref_kind,ref_value\n"
        "아군 포병·박격포 사격진지,LOC_BLUE_FIRE,COORD,1.0 2.0 3.0\n"
        "적 북측 접근로,LOC_RED_APPROACH,COORD,4.0 5.0 6.0\n",
        encoding="utf-8",
    )
    (cfg / "action_lexicon.csv").write_text(
        "surface,action_id,layer,expansion,kg_relation\n"
        # 뭉뚱그린 '사격'을 일부러 먼저 둔다. 상태 서술('… 사격 상태로
        # 전환한다')에도 등장하므로, 행동 탐색이 상태 문장을 걸러내지 않으면
        # 이쪽이 '간접사격'을 밀어낸다.
        "사격,FIRE_GENERIC,L1,대상 직접사격,firesAt\n"
        "간접사격,INDIRECT_FIRE,L1,좌표 대상 간접사격,firesAt\n"
        "착탄,IMPACT,L4,,firesAt\n"
        "피격,HIT,L4,,firesAt\n",
        encoding="utf-8",
    )
    (cfg / "state_lexicon.csv").write_text(
        "surface,state_id\n대기,Holding\n사격,Firing\n공격 이동,Moving\n피격,Engaging\n",
        encoding="utf-8",
    )
    return Registry.load(cfg)


def test_parses_planned_fire_event(reg):
    body = ("01:40 에 MO 120RT 61 Mortar( 아군 박격포 1)은 아군 포병 · 박격포 "
            "사격진지에서 적 북측 접근로를 향해 간접사격을 실시한다 . "
            "MO 120RT 61 Mortar( 아군 박격포 1)은 대기 상태에서 사격 상태로 전환한다 .")
    events, unknown = parse_segment(body, "1일차-2", "v2", reg)
    assert unknown == []
    assert len(events) == 1
    e = events[0]
    assert e.time_s == 100
    assert e.layer == "PLANNED"
    assert e.actors == ["BLUE_MTR_1"]
    assert e.location == "LOC_BLUE_FIRE"
    assert e.targets == ["LOC_RED_APPROACH"]
    assert e.action == "INDIRECT_FIRE"
    assert (e.state_from, e.state_to) == ("Holding", "Firing")
    assert e.event_id == "1일차-2-E0001"


def test_impact_event_is_observed_with_location_affected(reg):
    body = "01:42 에 적 북측 접근로 주변에 박격포탄이 착탄한다 ."
    events, _ = parse_segment(body, "1일차-2", "v2", reg)
    e = events[0]
    assert e.layer == "OBSERVED"
    assert e.actors == []
    assert e.affected == ["LOC_RED_APPROACH"]
    assert e.action == "IMPACT"


def test_hit_event_moves_actor_to_affected(reg):
    body = ("01:45 에 Russian Soldier AK47( 적 제 340 연대 공격팀 1)은 적 북측 접근로 "
            "인근에서 박격포탄 착탄으로 이동 속도가 감소한다 . "
            "Russian Soldier AK47( 적 제 340 연대 공격팀 1)은 공격 이동 상태에서 피격 상태로 전환한다 .")
    events, _ = parse_segment(body, "1일차-2", "v2", reg)
    e = events[0]
    assert e.layer == "OBSERVED"
    assert e.affected == ["RED_ATK_1"]
    assert e.actors == []


def test_entity_target_is_not_swallowed_as_actor(reg):
    # '… 적 제 340 연대 공격팀 1)을 향해' — 역할명 뒤 닫는 괄호를 걷어내지
    # 않으면 ')'가 행위자 조사로 잡혀 대상이 아군의 동료로 둔갑한다.
    body = ("02:00 에 MO 120RT 61 Mortar( 아군 박격포 1)은 아군 포병 · 박격포 "
            "사격진지에서 Russian Soldier AK47( 적 제 340 연대 공격팀 1)을 향해 "
            "간접사격을 실시한다 .")
    events, _ = parse_segment(body, "1일차-2", "v2", reg)
    e = events[0]
    assert e.actors == ["BLUE_MTR_1"]
    assert e.targets == ["RED_ATK_1"]


def test_anaphoric_actor_is_inherited_from_previous_event(reg):
    body = ("01:30 에 MO 120RT 61 Mortar( 아군 박격포 1)은 아군 포병 · 박격포 "
            "사격진지에서 적 북측 접근로를 향해 간접사격을 실시한다 . "
            "01:40 에 두 객체는 아군 포병 · 박격포 사격진지에서 적 북측 접근로를 "
            "향해 간접사격을 실시한다 .")
    events, _ = parse_segment(body, "1일차-2", "v2", reg)
    assert events[1].actors == ["BLUE_MTR_1"]


def test_unknown_surface_is_reported_not_swallowed(reg):
    body = "02:00 에 알 수 없는 부대 는 미등록 지점에서 간접사격을 실시한다 ."
    events, unknown = parse_segment(body, "1일차-2", "v2", reg)
    assert events[0].actors == []
    assert unknown  # 후보가 보고되어야 한다
