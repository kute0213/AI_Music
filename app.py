"""MonoStudio 唯一启动入口：前端页面 + REST API + 静态资源。"""

from __future__ import annotations

import logging

from backend import create_app
from backend.config.settings import APP_NAME, APP_VERSION, settings

app = create_app()

if __name__ == "__main__":
    logging.getLogger(__name__).info(
        "启动 %s v%s：http://%s:%s", APP_NAME, APP_VERSION, settings.host, settings.port
    )
    app.run(
        host=settings.host,
        port=settings.port,
        debug=settings.debug,
        threaded=True,
        use_reloader=False,
    )
