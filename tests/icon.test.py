"""ui/icon.py 테스트. 코드로 그린 아이콘이 올바른 PNG·ICO 파일인지 확인한다."""

import struct
import zlib
from collections import Counter

import pytest

from payslip.ui.icon import EXE_ICON_SIZES, icon_ico, icon_png, render_icon
from payslip.ui.theme import ACCENT, INK, PAPER


def _hex(pixel):
    return "#{:02X}{:02X}{:02X}".format(*pixel[:3])


def test_render_icon_is_drawn_with_the_three_theme_colors():
    counts = Counter(_hex(pixel) for row in render_icon(64) for pixel in row if pixel[3] == 255)

    theme_pixels = sum(counts[color] for color in (ACCENT, PAPER, INK))
    assert all(counts[color] > 0 for color in (ACCENT, PAPER, INK))
    # 나머지는 두 색의 경계를 부드럽게 섞은 픽셀이다.
    assert theme_pixels / sum(counts.values()) > 0.85


def test_render_icon_corners_are_transparent_and_center_is_opaque():
    pixels = render_icon(32)

    assert pixels[0][0][3] == 0
    assert pixels[31][31][3] == 0
    assert pixels[16][16][3] == 255


@pytest.mark.parametrize("size", [16, 32, 256])
def test_icon_png_has_png_header_size_and_valid_data(size):
    png = icon_png(size)

    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height, depth, color_type = struct.unpack(">IIBB", png[16:26])
    assert (width, height, depth, color_type) == (size, size, 8, 6)
    idat_length = struct.unpack(">I", png[33:37])[0]
    assert png[37:41] == b"IDAT"
    raw = zlib.decompress(png[41 : 41 + idat_length])
    assert len(raw) == size * (1 + size * 4)


def test_icon_ico_lists_every_size_with_png_images():
    ico = icon_ico()

    reserved, kind, count = struct.unpack("<HHH", ico[:6])
    assert (reserved, kind, count) == (0, 1, len(EXE_ICON_SIZES))
    for index, size in enumerate(EXE_ICON_SIZES):
        entry = ico[6 + 16 * index : 6 + 16 * (index + 1)]
        width, height, _colors, _reserved, _planes, bits, length, offset = struct.unpack(
            "<BBBBHHII", entry
        )
        expected_side = 0 if size == 256 else size
        assert (width, height, bits) == (expected_side, expected_side, 32)
        assert ico[offset : offset + 8] == b"\x89PNG\r\n\x1a\n"
        assert offset + length <= len(ico)
