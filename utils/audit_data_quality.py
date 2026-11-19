"""Read clean data, report normalization drift, export a manual evaluation worksheet."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(ROOT / "processors")]
from data_quality_checks import quality_summary
from clean_itviec import normalize_level


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=ROOT / "data/clean/itviec/current_jobs_clean.json")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/quality_review")
    args = parser.parse_args()
    raw = args.input.read_bytes()
    source = json.loads(raw.decode("utf-8-sig"))
    jobs = source["jobs"] if isinstance(source, dict) else source
    report = quality_summary(jobs)
    changes = []
    for job in jobs:
        predicted = normalize_level(job.get("title", ""), job.get("level_raw"))
        if predicted != job.get("level"):
            changes.append(dict(job_id=job.get("job_id"), title=job.get("title"), stored=job.get("level"), predicted=predicted))
    report.update(input=str(args.input), sha256=hashlib.sha256(raw).hexdigest(),
                  checked_at=datetime.now(timezone.utc).isoformat(),
                  normalization_drift=changes,
                  limitation="Unknown level is not proof of a classifier error; clean data may not retain level_raw. Predictions are not manually verified labels.")
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    worksheet = args.output / "level_review.csv"
    # Never overwrite human labels on repeat execution.
    if not worksheet.exists():
        groups = {}
        for job in jobs:
            groups.setdefault(job.get("level", ""), []).append(job)
        with worksheet.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["job_id", "title", "stored_level", "predicted_level", "reviewed_level", "evidence", "reviewer"])
            for group in sorted(groups):
                for job in sorted(groups[group], key=lambda row: str(row.get("job_id")))[:5]:
                    writer.writerow([job.get("job_id"), job.get("title"), job.get("level"),
                                     normalize_level(job.get("title", ""), job.get("level_raw")), "", "", ""])
    print(json.dumps({key: value for key, value in report.items() if key != "normalization_drift"}, ensure_ascii=False))
    print("Normalization drift candidates:", len(changes), "(not applied)")


if __name__ == "__main__":
    main()
