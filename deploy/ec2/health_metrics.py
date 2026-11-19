"""Print a local health sample; --publish explicitly enables CloudWatch writes."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]


def collect(root=ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    disk = shutil.disk_usage(root)
    result = {"DiskUsedPercent": round(100 * (disk.total - disk.free) / disk.total, 2)}
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        values = {line.split(":")[0]: int(line.split()[1]) for line in meminfo.read_text().splitlines()}
        result["MemoryUsedPercent"] = round(100 * (1 - values["MemAvailable"] / values["MemTotal"]), 2)
    successes = []
    for path in (root / "data/runs").glob("*/status.json"):
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
            if status.get("status") == "SUCCEEDED" and status.get("published") is True:
                stamp = datetime.fromisoformat(status["finished_at"].replace("Z", "+00:00"))
                if stamp.tzinfo:
                    successes.append(stamp)
        except (OSError, ValueError, KeyError):
            continue
    result["HoursSincePublication"] = max(0, (now - max(successes)).total_seconds() / 3600) if successes else 9999
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--instance-id", default=os.environ.get("VNJOB_INSTANCE_ID"))
    args = parser.parse_args()
    metrics = collect()
    if args.publish:
        if not args.instance_id:
            parser.error("--instance-id or VNJOB_INSTANCE_ID is required for publication")
        import boto3
        boto3.client("cloudwatch", region_name=os.environ.get("AWS_REGION", "ap-southeast-1")).put_metric_data(
            Namespace="VietnamITJobMarket/Health", MetricData=[
                {"MetricName": name, "Value": value, "Unit": "None",
                 "Dimensions": [{"Name": "InstanceId", "Value": args.instance_id}]}
                for name, value in metrics.items()])
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
