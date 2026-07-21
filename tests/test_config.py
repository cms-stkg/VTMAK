from vtmak.config import Registry, nz


def test_nz_strips_all_whitespace():
    assert nz("US Army XM107  백마고지  관측반") == "USArmyXM107백마고지관측반"
    assert nz("") == ""


def test_registry_lookup_is_whitespace_insensitive(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "entity_registry.csv").write_text(
        "surface,object_id,entity_class,type_group,faction,uuid,weapons\n"
        "아군 포병 1,BLUE_ARTY_1,M109 Howitzer,포병 - 155mm 자주포,BLUE,"
        "uuid-1,Indirect-Fire-Gun:M107-155mm\n",
        encoding="utf-8",
    )
    (cfg / "location_registry.csv").write_text(
        "surface,location_id,ref_kind,ref_value\n"
        "백마고지 정상,LOC_HILL_TOP,COORD,127.0 38.0 300.0\n",
        encoding="utf-8",
    )
    (cfg / "action_lexicon.csv").write_text(
        "surface,action_id,layer,expansion,kg_relation\n"
        "간접사격,INDIRECT_FIRE,L1,Entity 대상 간접사격,firesAt\n"
        "방어자세,TAKE_DEFENSE,L3,통제점으로 이동|객체 조준,emplacedAt\n",
        encoding="utf-8",
    )
    (cfg / "state_lexicon.csv").write_text(
        "surface,state_id\n사격,Firing\n대기,Holding\n", encoding="utf-8"
    )

    reg = Registry.load(cfg)

    # PDF 추출본의 불규칙한 공백으로 조회해도 찾아야 한다
    assert reg.entities["아군포병1"].object_id == "BLUE_ARTY_1"
    assert reg.entities[nz("아군  포병  1")].type_group == "포병 - 155mm 자주포"
    assert reg.entities["아군포병1"].weapons == ("Indirect-Fire-Gun:M107-155mm",)
    assert reg.locations["백마고지정상"].ref_kind == "COORD"
    assert reg.actions["간접사격"].layer == "L1"
    assert reg.actions["방어자세"].expansion == ("통제점으로 이동", "객체 조준")
    assert reg.states["사격"].state_id == "Firing"
