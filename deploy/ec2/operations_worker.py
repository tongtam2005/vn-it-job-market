"""Root worker: fixed systemctl commands only; no arguments supplied by the UI."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import uuid
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
COMMANDS = {"retry_pipeline": ["/usr/bin/systemctl", "start", "--no-block", "vnjob-pipeline.service"],
            "restart_dashboard": ["/usr/bin/systemctl", "restart", "vnjob-dashboard.service"]}


def authorized(request, accounts, now=None):
    now = now or datetime.now(timezone.utc)
    age = (now - datetime.fromisoformat(request["created_at"])).total_seconds()
    account = accounts.get(request["actor"], {})
    return (0 <= age <= 900 and request.get("action") in COMMANDS
            and account.get("enabled", True) is True and account.get("role") == "ADMIN")


def retry_allowed(statuses, now):
    day = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
    today = [r for r in statuses if r.get("day") == day and r.get("status") != "SKIPPED"]
    if not today or len(today) >= 3 or any(r.get("status") == "SUCCEEDED" for r in today):
        return False
    latest = max(today, key=lambda r: r.get("started_at", ""))
    if latest.get("status") != "FAILED" or not (latest.get("retryable") or latest.get("error_type") in ("TimeoutExpired", "ConnectionError", "EndpointConnectionError")):
        return False
    return (now - datetime.fromisoformat(latest["finished_at"])).total_seconds() >= 1800


def main():
    import fcntl
    folder = ROOT / "data/control/operations"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        now = datetime.now(timezone.utc)
        pending, claimed = folder / "pending.json", folder / "processing.json"
        if claimed.exists():
            # Crash after dispatch is ambiguous: never replay a restart automatically.
            request = json.loads(claimed.read_text())
            request.update(status="UNKNOWN_AFTER_INTERRUPTION", finished_at=now.isoformat())
            (folder / ("result-" + uuid.uuid4().hex + ".json")).write_text(json.dumps(request), encoding="utf-8")
            claimed.unlink()
        if pending.exists():
            pending.replace(claimed)
            request = {}
            try:
                request = json.loads(claimed.read_text(encoding="utf-8"))
                import boto3
                response = boto3.client("s3").get_object(Bucket=os.environ["PIPELINE_BUCKET"],
                    Key=os.environ.get("OPERATIONS_ACCOUNTS_KEY", "users/accounts.json"))
                body = response["Body"]
                try:
                    accounts = json.loads(body.read())["accounts"]
                finally:
                    body.close()
                if not authorized(request, accounts, now):
                    raise PermissionError("Expired or unauthorized operation")
                subprocess.run(COMMANDS[request["action"]], check=True, timeout=60)
                request["status"] = "DISPATCHED"  # Pipeline success is read from its run status, not this command.
            except Exception as error:
                request.update(status="FAILED", error_type=type(error).__name__)
            request["finished_at"] = now.isoformat()
            (folder / ("result-" + uuid.uuid4().hex + ".json")).write_text(json.dumps(request), encoding="utf-8")
            claimed.unlink()
        if os.environ.get("PIPELINE_AUTO_RETRY", "false").lower() == "true":
            statuses = [json.loads(p.read_text()) for p in (ROOT / "data/runs").glob("*/status.json")]
            if retry_allowed(statuses, now):
                subprocess.run(COMMANDS["retry_pipeline"], check=True, timeout=30)


if __name__ == "__main__":
    main()
