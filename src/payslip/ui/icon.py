"""프로그램 아이콘. 그림 파일을 저장소에 두지 않고 코드로 그린다.

남색 바탕에 종이 한 장, 글줄 두 개, 자물쇠를 그린다. (암호가 걸린 명세서)
색은 화면과 같은 세 가지(theme.PALETTE)만 쓴다.
- 창 아이콘: 프로그램을 켤 때 작은 크기(32·64px)로 그려 창 제목 줄과 작업 표시줄에 쓴다.
- 실행 파일 아이콘: scripts/make_build_assets.py가 여러 크기를 그려 .ico로 묶는다.
표준 라이브러리만 쓴다. (PNG·ICO 형식을 직접 쓴다)
"""

import struct
import zlib
from collections.abc import Iterable

from payslip.ui.theme import ACCENT, INK, PAPER

WINDOW_ICON_SIZES = (32, 64)
EXE_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)

# 한 픽셀을 이 수 × 이 수로 나눠 칠해 보고 평균을 낸다. (가장자리를 부드럽게)
_SUBSAMPLES = 4

Rgba = tuple[int, int, int, int]


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


_BACKGROUND = _rgb(ACCENT)
_PAGE = _rgb(PAPER)
_TEXT = _rgb(INK)
_LOCK = _rgb(ACCENT)


def _inside_rounded_square(x: float, y: float, radius: float) -> bool:
    nearest_x = min(max(x, radius), 1 - radius)
    nearest_y = min(max(y, radius), 1 - radius)
    return (x - nearest_x) ** 2 + (y - nearest_y) ** 2 <= radius**2


def _color_at(x: float, y: float) -> tuple[int, int, int] | None:
    """(x, y)는 0~1 사이 좌표(왼쪽 위가 0, 0). 그 점의 색, 그림 밖이면 None."""
    if not _inside_rounded_square(x, y, 0.18):
        return None
    on_page = 0.24 <= x <= 0.76 and 0.12 <= y <= 0.88
    folded_corner = (x - 0.62) > (y - 0.12)  # 오른쪽 위 귀퉁이를 접은 모양으로 잘라 낸다
    if not on_page or folded_corner:
        return _BACKGROUND
    if 0.32 <= x <= 0.58 and 0.27 <= y <= 0.33:
        return _TEXT
    if 0.32 <= x <= 0.68 and 0.39 <= y <= 0.45:
        return _TEXT
    if 0.37 <= x <= 0.63 and 0.62 <= y <= 0.80:
        return _LOCK
    distance = ((x - 0.5) ** 2 + (y - 0.62) ** 2) ** 0.5
    if y <= 0.62 and 0.055 <= distance <= 0.095:  # 자물쇠 고리
        return _LOCK
    return _PAGE


def render_icon(size: int) -> list[list[Rgba]]:
    """size × size 픽셀의 아이콘. 줄(위→아래)마다 (R, G, B, A) 목록."""
    rows: list[list[Rgba]] = []
    samples = _SUBSAMPLES * _SUBSAMPLES
    for row in range(size):
        pixels: list[Rgba] = []
        for column in range(size):
            red = green = blue = covered = 0
            for sub_y in range(_SUBSAMPLES):
                for sub_x in range(_SUBSAMPLES):
                    color = _color_at(
                        (column + (sub_x + 0.5) / _SUBSAMPLES) / size,
                        (row + (sub_y + 0.5) / _SUBSAMPLES) / size,
                    )
                    if color is None:
                        continue
                    red += color[0]
                    green += color[1]
                    blue += color[2]
                    covered += 1
            if covered:
                pixels.append(
                    (
                        round(red / covered),
                        round(green / covered),
                        round(blue / covered),
                        round(255 * covered / samples),
                    )
                )
            else:
                pixels.append((0, 0, 0, 0))
        rows.append(pixels)
    return rows


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def icon_png(size: int) -> bytes:
    """size × size 아이콘을 PNG 파일 내용으로 돌려준다."""
    raw = b"".join(
        b"\x00" + bytes(channel for pixel in row for channel in pixel) for row in render_icon(size)
    )
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8비트 RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )


def icon_ico(sizes: Iterable[int] = EXE_ICON_SIZES) -> bytes:
    """여러 크기의 PNG를 담은 Windows 아이콘(.ico) 파일 내용."""
    images = [(size, icon_png(size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries = b""
    for size, png in images:
        side = 0 if size >= 256 else size  # .ico에서 0은 256을 뜻한다
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return header + entries + b"".join(png for _size, png in images)
