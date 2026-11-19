"""Initialize private user storage without overwriting accounts or other pipeline data."""
import json
import boto3
from botocore.exceptions import ClientError
from s3_store import BUCKET


def initialize():
    client = boto3.client("s3", region_name="ap-southeast-1")
    block = client.get_public_access_block(Bucket=BUCKET)["PublicAccessBlockConfiguration"]
    if not all(block.get(key) for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")):
        raise RuntimeError("Cần bật đầy đủ S3 Block Public Access trước khi tạo kho tài khoản.")
    try:
        policy = client.get_bucket_policy_status(Bucket=BUCKET)["PolicyStatus"]
        if policy.get("IsPublic"):
            raise RuntimeError("Bucket policy đang public; dừng khởi tạo.")
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchBucketPolicy":
            raise
    try:
        client.put_object(Bucket=BUCKET, Key="users/accounts.json",
            Body=b'{"accounts": {}}', ContentType="application/json",
            ServerSideEncryption="AES256", IfNoneMatch="*")
        print("CREATED users/accounts.json (empty registry; ready for initial ADMIN)")
    except ClientError as error:
        if error.response["Error"]["Code"] != "PreconditionFailed":
            raise
        print("EXISTING users/accounts.json preserved")
    metadata = client.head_object(Bucket=BUCKET, Key="users/accounts.json")
    print("ENCRYPTION", metadata.get("ServerSideEncryption"))
    print("USER_OBJECTS", json.dumps([item["Key"] for item in
          client.list_objects_v2(Bucket=BUCKET, Prefix="users/", MaxKeys=20).get("Contents", [])]))


if __name__ == "__main__":
    initialize()
