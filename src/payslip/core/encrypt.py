"""④ pypdf로 PDF에 AES-256 암호를 건다."""

import secrets
from pathlib import Path

from pypdf import PdfWriter

from payslip import config


def encrypt_pdf(source: Path, destination: Path, password: str) -> None:
    """source PDF를 password로 암호화해 destination에 저장한다.

    - 암호화 방식은 config.PDF_ENCRYPTION_ALGORITHM(AES-256)으로 고정한다.
    - 소유자 암호는 매번 무작위로 만들어, 열람 암호로 권한 설정을 바꿀 수 없게 한다.
    - destination이 이미 있으면 덮어쓰지 않고 FileExistsError를 낸다.
    - 저장 중 실패하면 반쯤 쓰인 destination을 지운다.
    """
    if not password:
        raise ValueError("비밀번호가 비어 있어 암호화할 수 없습니다.")

    writer = PdfWriter(clone_from=source)
    writer.encrypt(
        user_password=password,
        owner_password=secrets.token_urlsafe(32),
        algorithm=config.PDF_ENCRYPTION_ALGORITHM,
    )
    with destination.open("xb") as output:
        try:
            writer.write(output)
        except BaseException:
            output.close()
            destination.unlink(missing_ok=True)
            raise
