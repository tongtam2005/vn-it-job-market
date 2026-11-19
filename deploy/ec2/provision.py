"""Provision the user's selected single-instance plan. Creates billable resources.

Run explicitly after reviewing stack.json and current regional prices.
Reuses this project's named stack; never modifies an existing stack automatically.
"""
import hashlib
import json
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[2]
REGION = "ap-southeast-1"
STACK = "vn-it-job-market-ec2"
BUCKET = "vn-it-job-market-data-381924757765-ap-southeast-1-an"


def main():
    if boto3.client("sts").get_caller_identity()["Account"] != "381924757765":
        raise RuntimeError("Unexpected AWS account")
    cf = boto3.client("cloudformation", region_name=REGION)
    try:
        stack = cf.describe_stacks(StackName=STACK)["Stacks"][0]
    except ClientError as error:
        if error.response["Error"]["Code"] != "ValidationError" or "does not exist" not in str(error):
            raise
        stack = None
    if stack:
        print("EXISTING_STACK", stack["StackStatus"])
        return
    ec2 = boto3.client("ec2", region_name=REGION)
    vpcs = ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"]
    if len(vpcs) != 1:
        raise RuntimeError("Expected one existing default VPC; no network will be created")
    vpc = vpcs[0]["VpcId"]
    subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["Subnets"]
    public = []
    for subnet in subnets:
        tables = ec2.describe_route_tables(Filters=[{"Name": "association.subnet-id", "Values": [subnet["SubnetId"]]}])["RouteTables"]
        if not tables:
            tables = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}, {"Name": "association.main", "Values": ["true"]}])["RouteTables"]
        if any(r.get("DestinationCidrBlock") == "0.0.0.0/0" and r.get("GatewayId", "").startswith("igw-") and r.get("State") == "active"
               for table in tables for r in table["Routes"]):
            public.append(subnet)
    if not public:
        raise RuntimeError("No existing subnet with active Internet Gateway route")
    subnet = sorted(public, key=lambda x: x["AvailabilityZone"])[0]["SubnetId"]
    images = ec2.describe_images(Owners=["099720109477"], Filters=[
        {"Name": "name", "Values": ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]},
        {"Name": "state", "Values": ["available"]}])["Images"]
    image = max(images, key=lambda x: x["CreationDate"])["ImageId"]
    release = ROOT / "data/releases/ec2-source.tar.gz"
    digest = hashlib.sha256(release.read_bytes()).hexdigest()
    key = f"deploy/ec2/{digest}/source.tar.gz"
    s3 = boto3.client("s3", region_name=REGION)
    try:
        s3.put_object(Bucket=BUCKET, Key=key, Body=release.read_bytes(), ServerSideEncryption="AES256", IfNoneMatch="*")
    except ClientError as error:
        if error.response["Error"]["Code"] != "PreconditionFailed":
            raise
    parameters = {"ImageId": image, "VpcId": vpc, "SubnetId": subnet, "ReleaseKey": key}
    response = cf.create_stack(StackName=STACK, TemplateBody=(ROOT / "deploy/ec2/stack.json").read_text(encoding="utf-8"),
        Parameters=[{"ParameterKey": k, "ParameterValue": v} for k, v in parameters.items()],
        Capabilities=["CAPABILITY_IAM"], Tags=[{"Key": "Project", "Value": "vn-it-job-market"}],
        OnFailure="ROLLBACK")
    state = {"stack_name": STACK, "stack_id": response["StackId"], "region": REGION,
             "release_key": key, "parameters": parameters, "plan": "t3.small-30GiB-standard-credits-no-ingress"}
    path = ROOT / "data/control/ec2_deployment.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print("CREATE_STARTED", STACK, "t3.small", "30GiB", "no ingress")


if __name__ == "__main__":
    main()
