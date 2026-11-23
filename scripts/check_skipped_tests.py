"""pytest 결과(JUnit XML)에서 건너뛴 테스트 수를 확인한다. CI에서 쓴다.

화면·끌어다 놓기·LibreOffice 테스트는 환경이 없으면 건너뛰므로, CI가 통과해도
실제로는 확인하지 않았을 수 있다. 허용한 수보다 많이 건너뛰면 실패로 끝낸다.

사용법: python scripts/check_skipped_tests.py <결과.xml> --max-skipped 1
"""

import argparse
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--max-skipped", type=int, default=0)
    args = parser.parse_args()

    skipped = [
        (case.get("classname", ""), case.get("name", ""), skip.get("message", ""))
        for case in ElementTree.parse(args.report).iter("testcase")
        for skip in case.findall("skipped")
    ]
    for classname, name, message in skipped:
        print(f"건너뜀: {classname}::{name} — {message}")
    print(f"건너뛴 테스트 {len(skipped)}개 (허용 {args.max_skipped}개)")
    return 1 if len(skipped) > args.max_skipped else 0


if __name__ == "__main__":
    sys.exit(main())
