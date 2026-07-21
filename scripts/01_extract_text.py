"""PDF → scenario_src/{seg_id}.{version}.txt"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.extract import split_segments  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pdf", required=True, help="백마고지 전투 시나리오.pdf 경로")
    p.add_argument("--out", default="scenario_src", help="출력 디렉터리")
    p.add_argument("--include-v1", action="store_true",
                   help="대조용 v1도 함께 저장한다. 파이프라인은 v2만 쓴다")
    a = p.parse_args()

    from pypdf import PdfReader

    pages = [pg.extract_text() or "" for pg in PdfReader(a.pdf).pages]
    text = "\n".join(pages)
    # pypdf가 남기는 NUL과 기타 제어문자 제거. nz()의 \s는 NUL을 지우지
    # 못해 source_line을 오염시키고, git이 텍스트 파일을 바이너리로 본다.
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    # 페이지 머리말/쪽번호 제거
    text = re.sub(r"백\s*마\s*고\s*지\s*전\s*투\s*시\s*나\s*리\s*오\s*\n?\s*\d+", "", text)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    segs = [s for s in split_segments(text) if a.include_v1 or s.version == "v2"]
    for s in segs:
        (out / f"{s.seg_id}.{s.version}.txt").write_text(s.body, encoding="utf-8")
    print(f"세그먼트 {len(segs)}개 추출 → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
