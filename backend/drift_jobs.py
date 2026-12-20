"""Evaluate newly approved datasets and persist the private report and alert atomically."""
from datetime import datetime, timezone
import logging

from cloud import store
from drift import upload_monitor

VERSION = "nitrate-v5:2023:1"
log = logging.getLogger("aquasentinel.drift")
_last_check = None
_failed = False


def sweep():
    global _last_check, _failed
    try:
        pending = store("drift_pending", version=VERSION)
        processed = 0
        for item in pending:
            rows = store("read", id=item["id"])
            if not rows:
                raise RuntimeError("Approved dataset has no observations")
            report = upload_monitor(rows, recent_window=True)
            high = [
                name for name, value in report["features"].items()
                if value["status"] == "high" and report["window_year"] > report["reference_year"]
            ]
            report["high"] = high
            saved = store("drift_record", id=item["id"], version=VERSION,
                          reviewed_at=item["reviewed_at"], report=report)
            processed += int(saved["recorded"])
        _last_check = datetime.now(timezone.utc).isoformat()
        _failed = False
        return processed
    except Exception:
        _failed = True
        log.warning("Automatic drift check failed. The worker will retry.")
        return 0


def heartbeat():
    status = "error" if _failed else "ok" if _last_check else "waiting"
    return dict(status=status, last_checked_at=_last_check)
