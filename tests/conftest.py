"""测试夹具：独立临时数据目录，禁用后台线程与真实 AI。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="monostudio-test-"))
os.environ["DATA_DIR"] = str(_TMP)
os.environ["DB_PATH"] = str(_TMP / "app.db")
os.environ["APP_SECRET"] = "test-secret-key"
os.environ["MONOSTUDIO_NO_WORKER"] = "1"
os.environ["AI_PROVIDER"] = "none"

import pytest  # noqa: E402

from backend import create_app  # noqa: E402


@pytest.fixture(scope="session")
def app():
    application = create_app(start_workers=False)
    application.config.update(TESTING=True)
    return application


@pytest.fixture(scope="session")
def client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def user_headers():
    """自部署版本无鉴权，保留空头部以兼容调用签名。"""
    return {}


@pytest.fixture(scope="session")
def admin_headers():
    return {}
