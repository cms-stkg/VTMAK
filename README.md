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
│  └─ timetable/       객체별 타임테이블
├─ tests/              자동 테스트 코드
└─ task_catalog.csv    VR-Forces .pln Task 문법 목록
```

- scripts/
    - 01_extract_text.py - (노션 pdf)PDF에서 텍스트를 추출하고 시나리오를 구간별로 나눔
    - 00_mine_registry.py - 시나리오 원문에서 객체명, 지명, 행동, 상태 후보를 자동으로 찾아 CSV 사전 초안을 만듦
    - 02_parse_events.py - 구간별 시나리오 텍스트를 읽어서 사건 데이터로 바꾸고, 무결성 검증까지 수행함
- vtmak/
    - config.py - config/ 폴더의 csv 사전을 읽어서 프로그램이 사용할 수 있도록 준비함
    - extract.py - PDF에서 추출된 전체 텍스트를 시나리오 구간별로 나눔
    - events.py - 시나리오 문장을 이벤트로 바꿈
    - gates.py - 잘못 해석된 문장이나 빠진 정보를 자동으로 찾아냄
- config/
    - entity_registry.csv - 시나리오에 등장하는 객체 정보를 관리함
    - location_registry.csv - 시나리오의 지명과 VR-Forces 위치 정보를 연결함
    - state_lexicon.csv - 원문에 등장하는 여러 상태 표현을 통일된 상태 체계로 연결함
    - action_lexicon.csv - 원문의 행동을 표준 행동 ID와 연결함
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
