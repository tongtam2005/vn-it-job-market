"""Report abnormal systemd exits, including timeout/OOM before Python finally runs."""
import json
import os

if __name__ == "__main__":
    result = os.environ.get("SERVICE_RESULT", "unknown")
    if result != "success":
        print(json.dumps({"status": "FAILED", "source": "systemd", "service_result": result}), flush=True)
