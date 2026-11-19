"""Prepare data protection; AWS mutations require an explicit --apply invocation."""
import argparse
import json


def plan(bucket, tables):
    return {"bucket": bucket, "versioning": "Enabled", "dynamodb_pitr": list(tables),
            "lifecycle": "Preserve existing rules; no expiration/deletion rules are installed",
            "note": "Versioned objects and PITR incur AWS storage/backup charges."}


def apply(client_s3, client_dynamodb, bucket, tables):
    client_s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    if client_s3.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled":
        raise RuntimeError("S3 versioning verification failed")
    results = {}
    for table in tables:
        client_dynamodb.update_continuous_backups(TableName=table,
            PointInTimeRecoverySpecification={"PointInTimeRecoveryEnabled": True})
        description = client_dynamodb.describe_continuous_backups(TableName=table)
        results[table] = description["ContinuousBackupsDescription"]["PointInTimeRecoveryDescription"]["PointInTimeRecoveryStatus"]
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--table", action="append", default=[])
    parser.add_argument("--region", default="ap-southeast-1")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(plan(args.bucket, args.table), indent=2))
    if args.apply:
        import boto3
        print(json.dumps(apply(boto3.client("s3", region_name=args.region),
                              boto3.client("dynamodb", region_name=args.region), args.bucket, args.table)))


if __name__ == "__main__":
    main()
