"""本地运行身份：自部署单用户，无账号系统。"""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from backend.core.errors import ApiError
from backend.core.request_context import set_current_user

LOCAL_USERNAME = "local"


def local_user() -> dict[str, Any]:
    """读取（或惰性创建）本地用户，作为所有数据的归属主体。"""
    from backend.db.repositories import user_repo

    user = user_repo.get_by_username(LOCAL_USERNAME)
    if user is None:
        user_id = user_repo.create(
            username=LOCAL_USERNAME,
            display_name="本地用户",
            email="3846415473@qq.com",
        )
        user = user_repo.get_by_id(user_id)
    if not user:
        raise ApiError(50000, "本地用户初始化失败")
    return user


def require_auth(fn: Callable) -> Callable:
    """兼容旧装饰器：直接注入本地用户。"""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        set_current_user(local_user())
        return fn(*args, **kwargs)

    return wrapper


require_admin = require_auth
