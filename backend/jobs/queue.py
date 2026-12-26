"""渲染任务队列：进程内唤醒信号。"""

from __future__ import annotations

import threading

_wake = threading.Event()


def notify() -> None:
    """有新任务入队，唤醒工作线程。"""
    _wake.set()


def wait(timeout: float = 1.0) -> None:
    _wake.wait(timeout)
    _wake.clear()
