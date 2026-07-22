# .scnx 내부 포맷 (golden `ys2.scnx` 분석)

VR-Forces 4.9 GUI로 저작한 기준 시나리오 `ys2.scnx`를 역분석한 결과.
"특정 객체가 다른 객체를 쏘고 3초 멈췄다 라우트를 따라 좌표까지 이동"을 구현.
TemplateScnxWriter 구현의 근거 자료.

## 컨테이너

`.scnx` = ZIP. 내부 파일(마스터 `.scn`이 나머지를 참조):

| 파일 | 내용 | 형식 |
|---|---|---|
| `ys2.scn` | 마스터 인덱스(터레인·시작시각·하위파일 참조) | S-expression |
| `ys2.oob` | order-of-battle — 엔티티·라우트·control-point 전부 | S-expression |
| `ys2.pln` | 객체별 플랜(Task/Set 시퀀스) | S-expression |
| `ys2.ovl` | overlay(로컬 오브젝트) | boost XML (여기선 비어있음) |
| `ys2.orb` | `(orbat )` | S-expression (거의 빈값) |
| `ys2.omp` | object-map | - |
| `ys2.xtr` | scenario-extras | - |
| `.sgr/.osrx/.spt/.gui_settings` | 선택그룹·관측뷰·스크립트·GUI설정 | boost XML (대부분 빈값) |

## `.scn` (마스터) — 핵심 필드

```
(Scenario
   (Terrain-Database "..\userData\terrains\Ala Moana.mtf")
   (Order-Of-Battle "ys2.oob") (Plan "ys2.pln") (Overlay "ys2.ovl") ...
   (exercise-start-time 1783159200.000000)     ; unix epoch(초)
   (Simulation-Model-Set-Files "$(DATA_DIR)\simulationModelSets\EntityLevel.sms")
   (scenario-name "yewon_test")
   (ScenarioExtentInformation "-5.49905e+06,-2.25051e+06,2.31113e+06,670.21")  ; ECEF 중심+반경
   (version 3.200000))
```

## 좌표계 — **ECEF geocentric 미터** (중요)

GUI는 위경도(`21:23:14 N, 157:44:36 W, 84`)로 표시하지만 파일엔 지구중심
직교좌표(미터)로 저장된다. 예: `(location 3140936.865 5440262.234 1100248.707)`
(원점거리 ≈ 6.37e6 m). → map_pack은 위경도로 두고 writer가 WGS84로 변환
([geometry.py](../vtmak/scnx/geometry.py) `Coord.to_ecef`). 백마고지정상(21.3872,
-157.7434, 84) 변환값이 위 ScenarioExtent 중심과 일치해 교차검증됨.

## `.oob` — 모든 객체가 `local-vrf-object`

엔티티·라우트·control-point·waypoint가 전부 같은 레코드 형태. 총 45개 관측.

```
(local-vrf-object
   (vrf-entity "vrf-entity")
   (object-identifier "1:3001:229")        ; DIS ID (site:host:entity)
   (object-type 1 (3 1 0 5 1 6 0))         ; DIS 열거형(entity_class → dis_catalog)
   (marking-text "Chicken 1")              ; 콜사인/표기
   (uuid "VRF_UUID:0079950f-...")          ; 파일 간 참조 키
   (state-repository ... (force ForceNeutral) ... 위치(ECEF) ...))
```

- **엔티티**: `object-type 1 (kind 7튜플)`, force(ForceFriendly/Opposing/Neutral), 위치.
- **라우트**: `object-type 1 (17 0 0 2 0 0 0)`, marking-text `"Route 4"`, 정점(waypoint) 목록.
- **control-point/waypoint**: `object-type 1 (16 0 0 1 0 0 0)`, marking-text `"Waypoint 1"`, 위치(ECEF).
  플랜의 "좌표로 이동"은 이 waypoint를 uuid로 참조(= Tactical Graphic 점).

## `.pln` — 플랜 = `(Block (Set…)(Task…))`

```
( (Plan-File (version "2.0"))
  (Plan
     (plan-name "VRF_UUID:<플랜 소유 엔티티 uuid>")   ; 엔티티에 플랜 연결
     (plan-variables (DtRwPlanSimulationObject ...))   ; boilerplate
     (Block
        (Task (task-type "fire-at-target") (auto-select-weapon True)
              (weapon-to-fire "") (target "VRF_UUID:<uuid>") (max-rounds-to-fire 1))
        (Task (task-type "wait-duration") (seconds-to-wait 3.000000))
        (Task (task-type "move-along") (route "VRF_UUID:<route uuid>")
              (traversal-direction 0) (start-at-closest-point True))
        (Task (task-type "move-to") (control-point "VRF_UUID:<waypoint uuid>")
              (continue-moving-flag False)))
     (plan-execution-stack )) )
```

- 참조 표기는 **`"VRF_UUID:<uuid>"`** (task_catalog placeholder 채움 방식과 일치).
- task-type 문자열이 task_catalog.csv와 정확히 일치(move-along/move-to/
  move-to-location-task/fire-at-target/ffe-on-{entity,location,target}/
  set-aiming-point/set-speed/set-target/wait-duration/embark/disembark/follow-entity).
- **wait-duration** 태스크 존재 → 정차·대기 구간을 `(seconds-to-wait N)`으로 실체화
  가능(현재 파이프라인은 noop 처리, 향후 timetable 구간 길이로 채울 수 있음).
- "좌표로 이동"은 GUI에선 좌표지만 파일엔 **control-point 참조**로 저장.

## TemplateScnxWriter — 구현 완료 ([writer.py](../vtmak/scnx/writer.py))

`--writer template --golden ys2.scnx`. golden 정상 레코드를 슬롯 템플릿으로
복제·치환한다(손편집 비권장 포맷이라 합성보다 복제가 안전).

1. `.scn`: golden 원본에서 stem(ys2→시나리오명)·scenario-name만 치환, terrain 유지.
2. `.oob`: entities → golden 엔티티 레코드(platform kind1 / lifeform kind3, dis[0]로 선택)
   복제 후 object-identifier·object-type(DIS)·marking·uuid·force·position(ECEF) 치환.
   control_objects → golden 점(kind16)/라우트(kind17) 레코드 복제·치환.
3. `.pln`: 고정 Plan 래퍼(`(Plan (plan-name "VRF_UUID:<엔티티uuid>") (plan-variables …)
   (Block <PLN블록들>))`)로 감쌈.
4. boilerplate(.ovl/.orb/.sgr/.osrx/.spt/.omp/.xtr/.gui_settings)는 golden 원본을 stem만 바꿔 복제.
5. ZIP → `.scnx`.

**로컬 검증**(pytest): 유효 zip·golden과 동일 확장자 집합·`.scn/.oob/.pln` 괄호 균형·
DIS/uuid 치환·Plan 래핑. **DIS 미확정(dis_catalog 공백) 엔티티는 저작 거부**(ValueError).

### 남은 VERIFY-ON-TARGET (GUI 로드로 확정)
- 엔티티 자세(orientation-tait-bryan): 원문에 방위 없어 golden 템플릿 값 유지.
- ROUTE 정점(body-vertices) 주입: 현재 데이터에 ROUTE ref_kind 없음 — 정점 스펙 확정 시 확장.
- object-identifier 번호 채번 규칙(현재 `1:3001:N` 순차).
