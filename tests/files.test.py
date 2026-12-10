"""core/files.py 테스트."""

import pytest

from payslip.core.files import replace_atomically


def test_replace_atomically_writes_new_file(tmp_path):
    destination = tmp_path / "결과.txt"

    replace_atomically(destination, lambda output: output.write("새 내용".encode()))

    assert destination.read_text(encoding="utf-8") == "새 내용"
    assert [path.name for path in tmp_path.iterdir()] == ["결과.txt"]


def test_replace_atomically_failure_keeps_old_file_and_leaves_no_temp(tmp_path):
    destination = tmp_path / "결과.txt"
    destination.write_text("예전 내용", encoding="utf-8")

    def broken_write(output):
        output.write(b"half")
        raise OSError("디스크가 가득 참")

    with pytest.raises(OSError, match="가득"):
        replace_atomically(destination, broken_write)

    assert destination.read_text(encoding="utf-8") == "예전 내용"
    assert [path.name for path in tmp_path.iterdir()] == ["결과.txt"]


def test_replace_atomically_missing_folder_raises_os_error(tmp_path):
    with pytest.raises(OSError):
        replace_atomically(tmp_path / "없는 폴더" / "결과.txt", lambda output: None)
