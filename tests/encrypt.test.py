"""core/encrypt.py 테스트."""

import pytest
from make_fixtures import write_blank_pdf
from pypdf import PasswordType, PdfReader, PdfWriter

from payslip.core.encrypt import EncryptionCheckError, encrypt_pdf, verify_encrypted_pdf

PASSWORD = "0000001"


@pytest.fixture
def plain_pdf(tmp_path):
    return write_blank_pdf(tmp_path / "plain.pdf")


def test_encrypt_pdf_correct_password_opens_as_user(plain_pdf, tmp_path):
    destination = tmp_path / "out.pdf"

    encrypt_pdf(plain_pdf, destination, PASSWORD)

    reader = PdfReader(destination)
    assert reader.is_encrypted
    assert reader.decrypt(PASSWORD) == PasswordType.USER_PASSWORD
    assert len(reader.pages) == 1


def test_encrypt_pdf_wrong_password_cannot_open(plain_pdf, tmp_path):
    destination = tmp_path / "out.pdf"

    encrypt_pdf(plain_pdf, destination, PASSWORD)

    assert PdfReader(destination).decrypt("0000002") == PasswordType.NOT_DECRYPTED


def test_encrypt_pdf_uses_aes_256_not_rc4(plain_pdf, tmp_path):
    destination = tmp_path / "out.pdf"

    encrypt_pdf(plain_pdf, destination, PASSWORD)

    encrypt_dict = PdfReader(destination).trailer["/Encrypt"]
    assert encrypt_dict["/V"] == 5  # V5 = AES-256 (RC4는 V1·V2)
    assert encrypt_dict["/CF"]["/StdCF"]["/CFM"] == "/AESV3"


def test_encrypt_pdf_existing_destination_raises_and_keeps_file(plain_pdf, tmp_path):
    destination = tmp_path / "out.pdf"
    destination.write_bytes(b"existing")

    with pytest.raises(FileExistsError):
        encrypt_pdf(plain_pdf, destination, PASSWORD)

    assert destination.read_bytes() == b"existing"


def test_encrypt_pdf_empty_password_raises_value_error(plain_pdf, tmp_path):
    with pytest.raises(ValueError, match="비밀번호"):
        encrypt_pdf(plain_pdf, tmp_path / "out.pdf", "")

    assert not (tmp_path / "out.pdf").exists()


# ── 만든 PDF 다시 검사 ─────────────────────────────


def write_pdf(path, pages=1, user_password=None, algorithm="AES-256"):
    """검사할 PDF를 만든다. user_password를 주면 algorithm으로 암호를 건다."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if user_password is not None:
        writer.encrypt(user_password, owner_password="owner-only", algorithm=algorithm)
    with path.open("wb") as output:
        writer.write(output)
    return path


def check_fails(plain_pdf, encrypted, match):
    with pytest.raises(EncryptionCheckError, match=match) as caught:
        verify_encrypted_pdf(plain_pdf, encrypted, PASSWORD)
    assert PASSWORD not in str(caught.value)  # 안내 문구에 암호를 넣지 않는다


def test_verify_accepts_pdf_made_by_encrypt_pdf(plain_pdf, tmp_path):
    destination = tmp_path / "out.pdf"
    encrypt_pdf(plain_pdf, destination, PASSWORD)

    verify_encrypted_pdf(plain_pdf, destination, PASSWORD)


def test_verify_rejects_pdf_without_password(plain_pdf, tmp_path):
    check_fails(plain_pdf, write_pdf(tmp_path / "out.pdf"), "암호가 걸리지 않았습니다")


def test_verify_rejects_pdf_that_opens_with_empty_password(plain_pdf, tmp_path):
    check_fails(plain_pdf, write_pdf(tmp_path / "out.pdf", user_password=""), "암호 없이도")


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128"])
def test_verify_rejects_weaker_encryption(plain_pdf, tmp_path, algorithm):
    encrypted = write_pdf(tmp_path / "out.pdf", user_password=PASSWORD, algorithm=algorithm)
    check_fails(plain_pdf, encrypted, "AES-256이 아닌")


def test_verify_rejects_pdf_locked_with_other_password(plain_pdf, tmp_path):
    encrypted = write_pdf(tmp_path / "out.pdf", user_password="0000002")
    check_fails(plain_pdf, encrypted, "주민번호 뒷자리로 열리지 않습니다")


def test_verify_rejects_different_page_count(tmp_path):
    source = write_pdf(tmp_path / "plain.pdf", pages=2)
    encrypted = write_pdf(tmp_path / "out.pdf", pages=1, user_password=PASSWORD)
    check_fails(source, encrypted, r"원래 2쪽, 만든 PDF 1쪽")


def test_verify_rejects_broken_pdf(plain_pdf, tmp_path):
    broken = tmp_path / "out.pdf"
    broken.write_bytes(b"%PDF-1.7\nbroken")
    check_fails(plain_pdf, broken, "다시 열어 확인하지 못했습니다")
