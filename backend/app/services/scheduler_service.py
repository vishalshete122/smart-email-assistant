"""Lightweight local background task scheduler with isolated short DB sessions and non-blocking execution."""

import asyncio
import logging
from typing import Optional

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models.user import User
from app.services.followup_service import check_replies_and_update_status

logger = logging.getLogger(__name__)


class LocalBackgroundScheduler:
    """Zero-dependency asyncio scheduler suitable for local dev; offloads DB work off the event loop."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        settings = get_settings()
        if not settings.enable_background_scheduler or settings.app_env == "test":
            return
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(settings.scheduler_interval_minutes * 60))
        logger.info("Local background scheduler started (interval=%sm).", settings.scheduler_interval_minutes)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self, interval_seconds: int) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=max(30, interval_seconds))
            except asyncio.TimeoutError:
                await asyncio.to_thread(self.run_maintenance_cycle)

    @staticmethod
    def run_maintenance_cycle() -> int:
        """Runs safe follow-up reply/bounce detection with short per-user transactions and guaranteed rollback."""
        db = SessionLocal()
        processed = 0
        try:
            user_ids = [row[0] for row in db.query(User.id).filter(User.is_active.is_(True)).all()]
            db.rollback()
            for uid in user_ids:
                user = db.query(User).filter(User.id == uid, User.is_active.is_(True)).first()
                if not user:
                    db.rollback()
                    continue
                try:
                    check_replies_and_update_status(db, user)
                    processed += 1
                except Exception as exc:
                    db.rollback()
                    logger.warning("Background follow-up check skipped for user_id=%s (%s)", uid, type(exc).__name__)
                finally:
                    try:
                        db.rollback()
                    except Exception:
                        pass
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass
            logger.warning("Background maintenance cycle encountered an error: %s", type(exc).__name__)
        finally:
            db.close()
        return processed


scheduler = LocalBackgroundScheduler()
