"""把内置模板复制为本地示例曲目（幂等）。

用法：
    python scripts/seed_demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.logging_conf import init_logging  # noqa: E402
from backend.config.settings import settings  # noqa: E402
from backend.core.security import local_user  # noqa: E402
from backend.db.migrate import migrate  # noqa: E402
from backend.db.repositories import project_repo  # noqa: E402
from backend.db.seed import seed_all  # noqa: E402
from backend.services import project_service  # noqa: E402


def main() -> int:
    settings.ensure_dirs()
    init_logging()
    migrate()
    seed_all()

    user = local_user()
    existing = {row["title"] for row in project_repo.list_by_user(user["id"], size=200)[0]}
    created = 0
    for template in project_repo.list_templates():
        title = f"示例·{template['title']}"
        if title in existing:
            continue
        project_service.create(user, title, template_id=template["id"])
        created += 1
        print(f"已生成示例曲目：{title}")
    print(f"完成：新建 {created} 首")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
