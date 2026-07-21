"""PDF 원문 → 세그먼트별 텍스트.

일차 블록으로 자른 뒤, 각 블록 안의 날짜 헤딩('10 월 6 일 오전, ...')
등장 지점을 버전 경계로 삼는다. 실측 결과 14개 블록 전부에서 헤딩이
정확히 2개(v1/v2) 나온다. 5일차-2는 두 헤딩의 제목이 동일하지만 등장
횟수는 2회라 이 방식으로 정상 분할된다.

이벤트 시각의 되감기는 경계 신호로 쓸 수 없다. 4일차(3회)와
6일차-1(2회)처럼 한 버전 안에서도 원문이 시각을 역행 서술하기 때문에
과분할된다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

DAY_RE = re.compile(r"(\d+)\s*일차\s*(?:-\s*(\d+))?\s*시나리오")
HEAD_RE = re.compile(r"\d+\s*월\s*\d+\s*일[^\n]*")
TIME_RE = re.compile(r"(\d{2}):(\d{2})\s*에")


@dataclass(frozen=True)
class SegmentText:
    seg_id: str
    version: str  # v1 | v2
    body: str


def to_seconds(mm: str, ss: str) -> int:
    return int(mm) * 60 + int(ss)


def split_segments(text: str) -> list[SegmentText]:
    marks = list(DAY_RE.finditer(text))
    out: list[SegmentText] = []
    for i, m in enumerate(marks):
        seg_id = f"{m.group(1)}일차" + (f"-{m.group(2)}" if m.group(2) else "")
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        block = text[m.end():end]
        runs = _split_runs(block)
        for j, body in enumerate(runs):
            # 런이 하나뿐이면 정본으로 본다. 여럿이면 마지막 런이 v2,
            # 나머지 앞선 런들은 v1으로 묶는다.
            version = "v2" if (len(runs) == 1 or j == len(runs) - 1) else "v1"
            out.append(SegmentText(seg_id, version, body))
    return _merge_v1_runs(out)


def _split_runs(block: str) -> list[str]:
    """날짜 헤딩 지점에서 블록을 버전별 런으로 자른다.

    헤딩이 없으면 블록 전체를 한 런으로 본다. 이벤트가 하나도 없는
    런(목차·배치도 설명 등)은 버린다.
    """
    heads = list(HEAD_RE.finditer(block))
    if not heads:
        return [block] if TIME_RE.search(block) else []
    starts = [h.end() for h in heads]
    bounds = starts + [len(block)]
    runs = [block[bounds[k]:bounds[k + 1]] for k in range(len(starts))]
    return [r for r in runs if TIME_RE.search(r)]


def _merge_v1_runs(segs: list[SegmentText]) -> list[SegmentText]:
    """같은 (seg_id, v1) 런이 여러 개면 하나로 합친다."""
    merged: list[SegmentText] = []
    for s in segs:
        if merged and merged[-1].seg_id == s.seg_id and merged[-1].version == s.version == "v1":
            merged[-1] = SegmentText(s.seg_id, "v1", merged[-1].body + s.body)
        else:
            merged.append(s)
    return merged
