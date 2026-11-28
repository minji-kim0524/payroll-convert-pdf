"""모든 테스트에 공통으로 쓰는 준비."""

import pytest

from payslip import config


@pytest.fixture(autouse=True)
def font_cache_in_tmp(tmp_path_factory, monkeypatch):
    """테스트가 사용자 폴더(~/Library/Caches)에 글꼴 캐시 폴더를 만들지 않게 한다."""
    cache_dir = tmp_path_factory.mktemp("font-cache") / "fontconfig"
    monkeypatch.setattr(config, "MACOS_FONT_CACHE_DIR", str(cache_dir))
    return cache_dir
