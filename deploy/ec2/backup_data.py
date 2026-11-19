"""Checksum backups and restore rehearsal into a NEW directory only.

Local backup requires the pipeline lock on Linux. --s3-bucket explicitly adds
private users/* and canonical Parquet snapshots. No AWS writes or restore to live
keys are implemented here; an operator reviews the restored staging directory.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PREFIXES = ("raw", "current", "clean", "history", "analytics", "control/market_history")


def checksum(value):
    return hashlib.sha256(value).hexdigest()


def create(root, archive, client=None, bucket=None):
    root, archive = Path(root).resolve(), Path(archive)
    manifest = {}
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as output:
        def add(name, value):
            manifest[name] = {"sha256": checksum(value), "size": len(value)}
            output.writestr(name, value)
        for prefix in PREFIXES:
            for path in sorted((root / "data" / prefix).rglob("*")):
                if path.is_file():
                    if path.is_symlink() or not path.resolve().is_relative_to(root / "data"):
                        raise ValueError("Backup source escapes data directory")
                    add(path.relative_to(root).as_posix(), path.read_bytes())
        if client is not None:
            keys = ["analytics/itviec/current_jobs.parquet"]
            keys.extend(obj["Key"] for page in client.get_paginator("list_objects_v2").paginate(
                Bucket=bucket, Prefix="users/") for obj in page.get("Contents", []))
            for key in keys:
                response = client.get_object(Bucket=bucket, Key=key)
                body = response["Body"]
                try:
                    value = body.read()
                finally:
                    body.close()
                add("s3/" + key, value)
        output.writestr("manifest.json", json.dumps(manifest, indent=2))
    return len(manifest)


def restore(archive, destination):
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError("Restore destination must not exist")
    with zipfile.ZipFile(archive) as source:
        manifest = json.loads(source.read("manifest.json"))
        if len(source.namelist()) != len(set(source.namelist())) or set(source.namelist()) != set(manifest) | {"manifest.json"}:
            raise ValueError("Unexpected archive entries")
        for name, info in manifest.items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                raise ValueError("Unsafe archive path")
            value = source.read(name)
            if len(value) != info["size"] or checksum(value) != info["sha256"]:
                raise ValueError("Backup checksum mismatch")
        destination.mkdir(parents=True, mode=0o700)
        for name in manifest:
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read(name))
    return len(manifest)


@contextmanager
def pipeline_lock(root):
    import fcntl
    path = Path(root) / "data/control/pipeline.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("backup", "verify-restore"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--s3-bucket")
    args = parser.parse_args()
    if args.action == "verify-restore":
        if args.destination is None:
            parser.error("--destination is required")
        print("Verified restored files:", restore(args.archive, args.destination))
    else:
        client = None
        if args.s3_bucket:
            import boto3
            client = boto3.client("s3")
        with pipeline_lock(ROOT):
            print("Backed up files:", create(ROOT, args.archive, client, args.s3_bucket))


if __name__ == "__main__":
    main()
