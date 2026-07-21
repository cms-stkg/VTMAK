from vtmak.extract import split_segments

SAMPLE = """
1 일차 -1 시나리오
초기 배치도
10 월 6 일 오전
00:00 에 A 는 대기한다. 01:00 에 B 는 이동한다.
10 월 6 일 오전 - 버전 2
00:00 에 A 는 위치한다. 00:30 에 B 는 정렬한다. 02:00 에 C 는 사격한다.
1 일차 -2 시나리오
10 월 6 일 야간
00:00 에 D 는 하달한다.
10 월 6 일 야간 - 버전 2
00:00 에 D 는 위치한다. 03:00 에 E 는 후퇴한다.
"""


def test_splits_by_day_block_and_date_heading():
    segs = split_segments(SAMPLE)
    ids = [(s.seg_id, s.version) for s in segs]
    assert ids == [
        ("1일차-1", "v1"), ("1일차-1", "v2"),
        ("1일차-2", "v1"), ("1일차-2", "v2"),
    ]


def test_v2_body_contains_only_its_own_events():
    segs = split_segments(SAMPLE)
    v2 = [s for s in segs if s.seg_id == "1일차-1" and s.version == "v2"][0]
    assert "02:00" in v2.body
    assert "01:00" not in v2.body  # v1 이벤트가 새어 들어오면 안 된다


def test_single_run_segment_is_labelled_v2():
    # 버전 구분이 없는 세그먼트는 정본(v2)으로 취급한다
    segs = split_segments("3 일차 시나리오\n00:00 에 A 는 대기한다.")
    assert [(s.seg_id, s.version) for s in segs] == [("3일차", "v2")]
