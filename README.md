# VTMAK
## Project Structure

```text
VTMAK dataset/
├─ scripts/            실행용 스크립트
├─ vtmak/              핵심 처리 로직
├─ config/             사용자가 관리하는 설정 및 매핑 정보
├─ scenario_src/       PDF에서 추출한 구간별 시나리오 원문
├─ build/
│  ├─ events/          해석 및 검증이 완료된 이벤트 데이터
│  ├─ timetable/       객체별 타임테이블
│  └─ scnx/            확정 스펙·PLN·.scnx 산출(파일 직접 생성)
├─ tests/              자동 테스트 코드
└─ task_catalog.csv    VR-Forces .pln Task 문법 목록
```

### 파이프라인 방향

PDF 원문 → events → timetable → **확정 스펙 → .scnx**. 마지막 단계(04)는
`.scnx` 내부 파일을 직접 작성해 압축하는 **파일 직접 생성 방식**이다(Remote
Control API가 조직 PC의 vl3 라이선스 부재로 막혀 전환됨). VR-Forces 없이
로컬에서 스펙 조립·PLN 생성·정합성 검증(G3)까지 전부 돈다. golden `ys2.scnx`의
실제 레코드를 슬롯 템플릿으로 복제·치환해 저작한다.

### ⚠️ 생성된 .scnx를 VR-Forces에서 열 때 (필수)

**Ground Clamping을 반드시 켜야 한다.** 객체 좌표는 위경도만 결정적이고 고도는
0(자동배치 구역)이라, 켜지 않으면 지형에 따라 땅속·공중에 배치된다.

1. `Settings → Ground Clamping` (또는 `Settings → Display → Entity Display
   Settings → Enable Ground Clamping`)
2. **Ground Clamping Cutoff Distance Scale를 최대**로 (전체 객체가 지형에 붙음)

그러면 객체가 모두 지형 위에 붙고, 이동 플랜이 정상 작동한다.

**배치 = 피아 클러스터** (`config/map_pack.json`의 `auto_placement.clusters`):
백마고지(21.3873,-157.7434) 양쪽에 아군(BLUE)·적군(RED)을 조밀하게 둔다.
두 클러스터 중심 거리가 ~2.8km라 아군↔적군 간접사격이 최소사거리 2km를
넘겨 포병이 발사된다(교차 쌍 100%). location 이름에 `enemy_markers`(기본
"적") 포함 시 RED쪽, 아니면 BLUE쪽. 클러스터 중심·반경은 육지/사거리에
맞게 조정. jitter(±25m)로 같은 편 객체도 겹치지 않는다.

- scripts/
    - 01_extract_text.py - (노션 pdf)PDF에서 텍스트를 추출하고 시나리오를 구간별로 나눔
    - 00_mine_registry.py - 시나리오 원문에서 객체명, 지명, 행동, 상태 후보를 자동으로 찾아 CSV 사전 초안을 만듦
    - 02_parse_events.py - 구간별 시나리오 텍스트를 읽어서 사건 데이터로 바꾸고, 무결성 검증까지 수행함
    - 03_build_timetable.py - 이벤트를 객체별 타임테이블로 투영하고 G2 검증
    - 04_compile_scnx.py - 이벤트를 확정 스펙으로 조립하고 PLN을 생성해 .scnx로 내보냄(+G3 검증). --writer dir(로컬 검토) | template(golden 기반 실제 저작)
    - harvest_golden.py - golden .scnx에서 좌표(지명 점/지역→map_pack)와 DIS(엔티티 marking=모델명→dis_catalog)를 한 번에 자동 수확
- vtmak/
    - config.py - config/ 폴더의 csv 사전을 읽어서 프로그램이 사용할 수 있도록 준비함
    - extract.py - PDF에서 추출된 전체 텍스트를 시나리오 구간별로 나눔
    - events.py - 시나리오 문장을 이벤트로 바꿈
    - gates.py - 잘못 해석된 문장이나 빠진 정보를 자동으로 찾아냄
    - scnx/ - .scnx 저작 백엔드
        - ids.py - 파일 간 ID 일관성을 위한 결정적 UUID 발급(uuid5)
        - geometry.py - map_pack 로더, LOC_id → 좌표 해석
        - catalog.py - task_catalog / dis_catalog / action_task_map 로더
        - plan.py - PLANNED 이벤트를 task_catalog 템플릿에 채워 PLN 블록 생성
        - spec.py - events+레지스트리+map_pack을 결정적 확정 스펙으로 조립
        - golden.py - golden .scnx 파서(좌표 수확 + writer 레코드 템플릿·boilerplate 공유)
        - writer.py - IScnxWriter(DirWriter: 로컬 검토 / TemplateScnxWriter: golden 레코드 복제·치환으로 실제 .scnx 저작)
        - gates.py - G3: 파일 간 참조·좌표·DIS·PLN 정합성 검증
- config/
    - entity_registry.csv - 시나리오에 등장하는 객체 정보를 관리함
    - location_registry.csv - 시나리오의 지명과 VR-Forces 위치 정보를 연결함
    - state_lexicon.csv - 원문에 등장하는 여러 상태 표현을 통일된 상태 체계로 연결함
    - action_lexicon.csv - 원문의 행동을 표준 행동 ID와 연결함
    - action_task_map.csv - action_id를 task_kind(move/fire/aim/noop…)로 분류
    - dis_catalog.csv - entity_class → DIS 7튜플(VRFEntityCatalog.pdf 출처)
    - map_pack.json - LOC_id별 실제 좌표·경로(GUI에서 채움)
    - task_catalog.csv - 실제 .pln 파일에 들어가는 VR-Forces task 문법을 저장함
- scenario_src/
    - PDF에서 추출한 구간별 원문이 들어감
- tests/
    - 자동 테스트 코드가 들어가 있음
        - 공백 제거가 정상 동작하는가
        - 최장 표현이 선택되는가
        - 행위자와 장소가 구분되는가
        - 원인과 결과가 연결되는가
        - 미등록 표현이 검출되는가
