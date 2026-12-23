"""④ pypdf로 PDF에 AES-256 암호를 걸고, 만든 PDF를 다시 열어 암호가 제대로 걸렸는지 확인한다."""

import secrets
from pathlib import Path
from typing import TYPE_CHECKING

from payslip import config

if TYPE_CHECKING:
    from pypdf import PdfReader

# AES-256으로 암호를 걸면 PDF의 /Encrypt에 V5·R6과 AESV3 방식이 적힌다. (RC4는 V1·V2, AES-128은 V4)
AES_256_VERSION = 5
AES_256_REVISION = 6
AES_256_METHOD = "/AESV3"


class EncryptionCheckError(Exception):
    """만든 PDF의 암호가 기대와 다를 때. 메시지는 담당자가 읽을 문장이며 암호를 담지 않는다."""


def encrypt_pdf(source: Path, destination: Path, password: str) -> None:
    """source PDF를 password로 암호화해 destination에 저장한다.

    - 암호화 방식은 config.PDF_ENCRYPTION_ALGORITHM(AES-256)으로 고정한다.
    - 소유자 암호는 매번 무작위로 만들어, 열람 암호로 권한 설정을 바꿀 수 없게 한다.
    - destination이 이미 있으면 덮어쓰지 않고 FileExistsError를 낸다.
    - 저장 중 실패하면 반쯤 쓰인 destination을 지운다.
    """
    if not password:
        raise ValueError("비밀번호가 비어 있어 암호화할 수 없습니다.")

    from pypdf import PdfWriter  # 창을 먼저 띄우려고 쓸 때 불러온다 (core/warmup.py)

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


def verify_encrypted_pdf(source: Path, encrypted: Path, password: str) -> None:
    """encrypted를 다시 열어 직원에게 보내도 되는 PDF인지 확인한다. 아니면 EncryptionCheckError.

    - 암호가 걸려 있고, 암호 없이는 열리지 않는다.
    - 방식이 AES-256이다. (약한 RC4나 AES-128이 아니다)
    - 그 직원의 암호(주민번호 뒷자리)로 열린다.
    - 쪽 수가 암호화 전 PDF(source)와 같다. (한 쪽 이상)
    """
    from pypdf import PasswordType, PdfReader

    try:
        expected_pages = len(PdfReader(source).pages)
        reader = PdfReader(encrypted)
        if not reader.is_encrypted:
            raise EncryptionCheckError("PDF에 암호가 걸리지 않았습니다.")
        if reader.decrypt("") != PasswordType.NOT_DECRYPTED:
            raise EncryptionCheckError("암호 없이도 열리는 PDF가 만들어졌습니다.")
        if not _uses_aes_256(reader):
            raise EncryptionCheckError("AES-256이 아닌 방식으로 암호가 걸렸습니다.")

        reader = PdfReader(encrypted)
        if reader.decrypt(password) != PasswordType.USER_PASSWORD:
            raise EncryptionCheckError("직원의 주민번호 뒷자리로 열리지 않습니다.")
        actual_pages = len(reader.pages)
    except EncryptionCheckError:
        raise
    except Exception as error:  # 깨진 PDF 등: 무엇이 잘못됐는지보다 '확인 못 함'이 중요하다
        raise EncryptionCheckError("만든 PDF를 다시 열어 확인하지 못했습니다.") from error

    if expected_pages == 0 or actual_pages != expected_pages:
        raise EncryptionCheckError(
            f"쪽 수가 원래 PDF와 다릅니다. (원래 {expected_pages}쪽, 만든 PDF {actual_pages}쪽)"
        )


def _uses_aes_256(reader: "PdfReader") -> bool:
    settings = reader.trailer["/Encrypt"].get_object()
    if settings.get("/V") != AES_256_VERSION or settings.get("/R") != AES_256_REVISION:
        return False
    filters = settings.get("/CF", {})
    used = {settings.get("/StmF"), settings.get("/StrF")}
    return all(filters.get(name, {}).get("/CFM") == AES_256_METHOD for name in used)
