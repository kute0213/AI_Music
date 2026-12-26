"""初始化数据库：建表、迁移、写入种子数据（幂等）。

用法：
    python scripts/init_db.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.logging_conf import init_logging  # noqa: E402
from backend.config.settings import settings  # noqa: E402
from backend.db.migrate import migrate  # noqa: E402
from backend.db.seed import seed_all  # noqa: E402


def main() -> int:
    settings.ensure_dirs()
    init_logging()
    migrate()
    seed_all()
    print(f"数据库已就绪：{settings.db_path}")
    print("本地模式：无需账号，启动后直接访问 http://localhost:8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
