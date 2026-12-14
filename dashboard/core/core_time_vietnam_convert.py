"""Interpret collection timestamps as UTC and display them in Vietnam time."""
import pandas as pd

VIETNAM_TZ = "Asia/Ho_Chi_Minh"


def vietnam_timestamps(values):
    # Athena TIMESTAMP omits the zone; the underlying Parquet is UTC.
    return pd.to_datetime(values, utc=True, errors="coerce", format="mixed").dt.tz_convert(VIETNAM_TZ)


def latest_observation(jobs):
    if "last_seen" not in jobs:
        return pd.NaT
    return vietnam_timestamps(jobs["last_seen"]).max()
