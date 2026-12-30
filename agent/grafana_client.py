"""
Sends each safety check to Grafana as an annotation, tagged with its status and stunt type.

Needs GRAFANA_URL and GRAFANA_API_KEY (a service account token with annotations:write). Without them
checks still run and are recorded; they are just not sent.
"""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from typing import Optional

import requests

logger = logging.getLogger("cineops.grafana")

_stats = {"total_pushed": 0, "failed_pushes": 0, "approved_count": 0, "blocked_count": 0, "last_pushed_at": None}
_recent: deque[dict] = deque(maxlen=10)


def _settings() -> tuple[str, str]:
    return os.getenv("GRAFANA_URL", "").rstrip("/"), os.getenv("GRAFANA_API_KEY", "")


def get_grafana_telemetry_stats() -> dict:
    """Counts since this server started."""
    url, key = _settings()
    return {"grafana_url": url or None, "is_configured": bool(url and key), **_stats, "recent_events": list(_recent)}


def push_compliance_event(scene_number: str, status: str, reason: Optional[str] = None,
                          stunt_type: Optional[str] = None) -> dict:
    url, key = _settings()
    text = f"{scene_number}: {status.upper()}" + (f" - {reason}" if reason else "")
    _stats[f"{status}_count"] += 1
    event = {"scene_number": scene_number, "status": status, "stunt_type": stunt_type,
             "timestamp": int(time.time() * 1000), "text": text, "pushed": False}
    _recent.append(event)
    if not (url and key):
        return {"pushed": False, "reason": "not_configured"}
    try:
        response = requests.post(
            f"{url}/api/annotations", timeout=5, headers={"Authorization": f"Bearer {key}"},
            json={"time": event["timestamp"], "tags": ["cineops-guard", status, *filter(None, [stunt_type])],
                  "text": text},
        )
        response.raise_for_status()
    except requests.RequestException:
        logger.exception("Grafana annotation failed")
        _stats["failed_pushes"] += 1
        return {"pushed": False, "reason": "delivery_failed"}
    _stats["total_pushed"] += 1
    _stats["last_pushed_at"] = event["timestamp"]
    event["pushed"] = True
    return {"pushed": True}
