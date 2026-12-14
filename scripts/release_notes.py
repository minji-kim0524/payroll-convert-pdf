"""배포 태그를 확인하고, CHANGELOG.md에서 그 버전의 내용을 꺼내 릴리스 설명으로 쓴다. CI에서 쓴다.

태그(v0.2.0)가 __version__(0.2.0)과 다르거나, CHANGELOG.md에 `## 0.2.0 — 날짜` 항목이
없거나 비어 있으면 실패로 끝낸다. 그래서 버전을 올리지 않고 태그만 붙이는 실수를 막는다.

태그를 빼면 태그 확인 없이 지금 __version__의 CHANGELOG 항목만 확인한다.
태그를 붙이기 전에 "배포"를 손으로 돌려 미리 점검할 때 쓴다.

사용법: python scripts/release_notes.py v0.2.0 --output release-notes.md
        python scripts/release_notes.py --output release-notes.md   (미리 점검)
"""

import argparse
import re
import sys
from pathlib import Path

from payslip import __version__

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


class ReleaseError(Exception):
    """배포할 수 없는 상태. 메시지는 고칠 방법을 담는다."""


def check_tag(tag: str, version: str) -> None:
    """태그가 'v' + 버전인지 확인한다."""
    if tag != f"v{version}":
        raise ReleaseError(
            f"태그 {tag}가 src/payslip/__init__.py의 버전 {version}과 다릅니다. "
            f"태그는 v{version}이어야 합니다."
        )


def release_notes(changelog: str, version: str) -> str:
    """CHANGELOG에서 `## 버전 — YYYY-MM-DD` 제목 아래, 다음 `## ` 제목 전까지를 돌려준다."""
    heading = re.compile(rf"^## {re.escape(version)} — \d{{4}}-\d{{2}}-\d{{2}}$")
    lines = changelog.splitlines()
    start = next((i for i, line in enumerate(lines) if heading.match(line.strip())), None)
    if start is None:
        raise ReleaseError(
            f"CHANGELOG.md에 '## {version} — 날짜' 항목이 없습니다. "
            "'다음 버전'을 이 번호와 배포 날짜로 바꿔 주세요."
        )
    body: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    notes = "\n".join(body).strip()
    if not notes:
        raise ReleaseError(f"CHANGELOG.md의 {version} 항목이 비어 있습니다.")
    return notes + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", nargs="?", help="배포 태그 (예: v0.2.0). 빼면 미리 점검")
    parser.add_argument("--changelog", type=Path, default=CHANGELOG)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    tag = args.tag or f"v{__version__}"
    try:
        if args.tag is not None:
            check_tag(args.tag, __version__)
        notes = release_notes(args.changelog.read_text(encoding="utf-8"), __version__)
    except ReleaseError as error:
        print(f"[오류] {error}", file=sys.stderr)
        return 1
    args.output.write_text(notes, encoding="utf-8")
    note = "" if args.tag is not None else " (태그 없이 미리 점검)"
    print(f"{tag} 릴리스 설명을 {args.output}에 썼습니다.{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
