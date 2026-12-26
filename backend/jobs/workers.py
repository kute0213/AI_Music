"""后台工作线程：渲染任务与过期清理。"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from backend.audio import encoder
from backend.audio.renderer import render_score
from backend.config.settings import settings
from backend.db.repositories import render_repo
from backend.jobs import queue
from backend.utils.files import remove_quietly, safe_path

logger = logging.getLogger(__name__)

_worker: "RenderWorker | None" = None
_cleaner: "CleanupWorker | None" = None


class RenderWorker(threading.Thread):
    """串行消费 pending 渲染任务。"""

    def __init__(self) -> None:
        super().__init__(name="render-worker", daemon=True)
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()
        queue.notify()

    def run(self) -> None:
        reset = render_repo.reset_stale()
        if reset:
            logger.warning("发现 %s 个残留 running 任务，已重置为 pending", reset)
        logger.info("RenderWorker 已启动")
        while not self._stop_event.is_set():
            job = render_repo.next_pending()
            if not job:
                queue.wait(1.0)
                continue
            try:
                self._process(job)
            except Exception:  # 兜底，避免线程退出
                logger.exception("渲染任务异常: %s", job.get("id"))
                render_repo.mark_failed(job["id"], "渲染线程内部错误")

    def _process(self, job: dict) -> None:
        job_id = job["id"]
        render_repo.mark_running(job_id)
        logger.info("开始渲染 %s (kind=%s, format=%s)", job_id, job["kind"], job["format"])
        started = time.time()
        last_progress = {"value": -10}

        def progress(value: int) -> None:
            if value - last_progress["value"] >= 5 or value >= 100:
                last_progress["value"] = value
                render_repo.set_progress(job_id, min(95, value))

        try:
            payload = json.loads(job["score_json"])
            with_metronome = bool(payload.get("settings", {}).get("metronome"))
            audio, score = render_score(
                payload,
                sample_rate=int(job["sample_rate"]),
                with_metronome=with_metronome,
                progress_cb=progress,
            )
            fmt = job["format"]
            file_name = f"{job_id}.{fmt}"
            target = settings.renders_dir / file_name
            size = encoder.encode(audio, int(job["sample_rate"]), target, fmt)
            duration = len(audio) / float(job["sample_rate"])
            render_repo.mark_done(job_id, file_name, size, round(duration, 2))
            logger.info("渲染完成 %s，耗时 %.2fs，大小 %s", job_id, time.time() - started, size)
        except Exception as exc:  # noqa: BLE001 - 需要把失败原因落库
            logger.exception("渲染失败 %s", job_id)
            attempts = int(job.get("attempts") or 0) + 1
            if attempts < 2:
                render_repo.requeue(job_id)
            else:
                render_repo.mark_failed(job_id, str(exc) or "渲染失败")


class CleanupWorker(threading.Thread):
    """定时清理 24 小时前的试听任务与临时文件。"""

    def __init__(self, interval_seconds: int = 1800) -> None:
        super().__init__(name="cleanup-worker", daemon=True)
        self.interval = interval_seconds
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        logger.info("CleanupWorker 已启动")
        while not self._stop_event.is_set():
            try:
                self.cleanup_once()
            except Exception:
                logger.exception("清理任务失败")
            self._stop_event.wait(self.interval)

    def cleanup_once(self) -> None:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows, _total = render_repo.list_jobs(kind="preview", page=1, size=100)
        for row in rows:
            if (row.get("created_at") or "") > cutoff:
                continue
            if row.get("file_name"):
                remove_quietly(safe_path("renders", row["file_name"]))
            render_repo.delete(row["id"])

        for path in settings.tmp_dir.glob("preview_*.wav"):
            try:
                if time.time() - path.stat().st_mtime > 24 * 3600:
                    remove_quietly(path)
            except OSError:
                continue


def start_worker() -> RenderWorker:
    global _worker, _cleaner
    if _worker is None or not _worker.is_alive():
        _worker = RenderWorker()
        _worker.start()
    if _cleaner is None or not _cleaner.is_alive():
        _cleaner = CleanupWorker()
        _cleaner.start()
    return _worker


def stop_worker() -> None:
    global _worker, _cleaner
    if _worker:
        _worker.stop()
    if _cleaner:
        _cleaner.stop()
