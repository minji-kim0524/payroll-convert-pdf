"""core/encrypt.py 테스트."""

import pytest
from make_fixtures import write_blank_pdf
from pypdf import PasswordType, PdfReader

from payslip.core.encrypt import encrypt_pdf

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
