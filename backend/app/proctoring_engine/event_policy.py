from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional


class EventPolicy:
    def __init__(self, warning_threshold: int = 3, cooldown_seconds: int = 15) -> None:
        self.warning_threshold = warning_threshold
        self.cooldown_seconds = cooldown_seconds
        self._last_event: dict[tuple[int, str], datetime] = {}

    def should_count(self, attempt_id: int, event_type: str, now: datetime) -> bool:
        key = (attempt_id, event_type)
        previous = self._last_event.get(key)
        if previous is not None:
            elapsed = (now - previous).total_seconds()
            if elapsed < self.cooldown_seconds:
                return False
        self._last_event[key] = now
        return True
