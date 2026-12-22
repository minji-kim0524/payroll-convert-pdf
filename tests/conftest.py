"""모든 테스트에 공통으로 쓰는 준비."""

import pytest
from tk_helpers import make_hidden_root

from payslip import config
from payslip.ui import app as app_module


@pytest.fixture(autouse=True)
def font_cache_in_tmp(tmp_path_factory, monkeypatch):
    """테스트가 사용자 폴더(~/Library/Caches)에 글꼴 캐시 폴더를 만들지 않게 한다."""
    cache_dir = tmp_path_factory.mktemp("font-cache") / "fontconfig"
    monkeypatch.setattr(config, "MACOS_FONT_CACHE_DIR", str(cache_dir))
    return cache_dir


@pytest.fixture(autouse=True)
def attention_calls(monkeypatch) -> list:
    """테스트가 소리를 내거나 작업 표시줄을 깜박이지 않게 한다. 알림을 부른 창을 돌려준다."""
    calls: list = []
    monkeypatch.setattr(app_module, "call_attention", calls.append)
    return calls


@pytest.fixture
def root():
    """숨긴 Tk 창. 창이 따로 필요한 테스트 파일은 같은 이름의 픽스처로 덮어쓴다."""
    window = make_hidden_root()
    yield window
    window.destroy()
