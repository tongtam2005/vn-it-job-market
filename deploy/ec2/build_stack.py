"""Generate reviewable CloudFormation JSON; this script never calls AWS."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUCKET = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
BUCKET_ARN = f"arn:aws:s3:::{BUCKET}"


def build():
    statements = []
    for index, name in enumerate(("user_data_iam_policy.json", "moderation_iam_policy.json", "moderation_dynamodb_iam_policy.json")):
        for statement in json.loads((ROOT / "config" / name).read_text(encoding="utf-8-sig"))["Statement"]:
            statement["Sid"] = f"Existing{index}" + statement.get("Sid", "")
            statements.append(statement)
    statements.extend([
        {"Sid": "BucketRegion", "Effect": "Allow", "Action": "s3:GetBucketLocation", "Resource": BUCKET_ARN},
        {"Sid": "ListPipelinePrefixes", "Effect": "Allow", "Action": "s3:ListBucket", "Resource": BUCKET_ARN,
         "Condition": {"StringLike": {"s3:prefix": ["analytics/itviec/", "analytics/itviec/*", "clean/itviec/*",
                         "control/athena-results/*", "pipeline-runs/*", "deploy/ec2/*"]}}},
        {"Sid": "ReadPipelineAndRelease", "Effect": "Allow", "Action": "s3:GetObject",
         "Resource": [BUCKET_ARN + "/" + suffix for suffix in ("analytics/itviec/*", "clean/itviec/*", "control/athena-results/*", "deploy/ec2/*")]},
        {"Sid": "PublishPipeline", "Effect": "Allow", "Action": "s3:PutObject",
         "Resource": [BUCKET_ARN + "/" + suffix for suffix in ("analytics/itviec/current_jobs.parquet", "pipeline-runs/*", "control/athena-results/*")]},
        {"Sid": "RunReadOnlyAthenaQueries", "Effect": "Allow",
         "Action": ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults", "athena:StopQueryExecution", "athena:GetWorkGroup"],
         "Resource": "arn:aws:athena:ap-southeast-1:381924757765:workgroup/primary"},
        {"Sid": "ReadCatalog", "Effect": "Allow", "Action": ["glue:GetDatabase", "glue:GetTable", "glue:GetPartitions"],
         "Resource": ["arn:aws:glue:ap-southeast-1:381924757765:" + suffix for suffix in
                      ("catalog", "database/vn_it_job_market", "table/vn_it_job_market/*")]},
    ])
    ref = lambda name: {"Ref": name}
    stack = {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Single EC2 preparation: t3.small Ubuntu, no inbound ports, existing data services unchanged",
        "Parameters": {
            "ImageId": {"Type": "AWS::EC2::Image::Id"},
            "VpcId": {"Type": "AWS::EC2::VPC::Id"},
            "SubnetId": {"Type": "AWS::EC2::Subnet::Id"},
            "ReleaseKey": {"Type": "String", "AllowedPattern": "deploy/ec2/[a-zA-Z0-9/_.-]+[.]tar[.]gz"},
        },
        "Resources": {
            "Role": {"Type": "AWS::IAM::Role", "Properties": {
                "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": "sts:AssumeRole"}]},
                "ManagedPolicyArns": ["arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"],
                "Policies": [{"PolicyName": "ExistingProjectRuntime", "PolicyDocument": {"Version": "2012-10-17", "Statement": statements}}],
            }},
            "Profile": {"Type": "AWS::IAM::InstanceProfile", "Properties": {"Roles": [ref("Role")]}},
            "SecurityGroup": {"Type": "AWS::EC2::SecurityGroup", "Properties": {
                "GroupDescription": "SSM management only; HTTPS inbound added after domain decision",
                "VpcId": ref("VpcId"), "SecurityGroupIngress": [],
                "SecurityGroupEgress": [{"IpProtocol": "-1", "CidrIp": "0.0.0.0/0"}],
            }},
            "Instance": {"Type": "AWS::EC2::Instance", "Properties": {
                "ImageId": ref("ImageId"), "InstanceType": "t3.small",
                "IamInstanceProfile": ref("Profile"),
                "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled"},
                "CreditSpecification": {"CPUCredits": "standard"},
                "NetworkInterfaces": [{"DeviceIndex": "0", "AssociatePublicIpAddress": True,
                                       "SubnetId": ref("SubnetId"), "GroupSet": [ref("SecurityGroup")]}],
                "BlockDeviceMappings": [{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 30, "VolumeType": "gp3", "Encrypted": True, "DeleteOnTermination": True}}],
                "Tags": [{"Key": "Name", "Value": "vn-it-job-market"}, {"Key": "Project", "Value": "vn-it-job-market"}],
                "UserData": {"Fn::Base64": {"Fn::Sub": """#!/bin/bash
set -euo pipefail
exec > >(tee /var/log/vnjob-bootstrap.log) 2>&1
export DEBIAN_FRONTEND=noninteractive
sed -i 's|http://ap-southeast-1.ec2.archive.ubuntu.com/ubuntu|https://archive.ubuntu.com/ubuntu|g; s|http://security.ubuntu.com/ubuntu|https://security.ubuntu.com/ubuntu|g' /etc/apt/sources.list.d/ubuntu.sources
apt-get -o Acquire::Retries=3 update
apt-get install -y python3-boto3
mkdir -p /opt/vn-it-job-market
python3 - <<'PY'
import boto3
boto3.client('s3', region_name='ap-southeast-1').download_file('""" + BUCKET + """', '${ReleaseKey}', '/tmp/vnjob-source.tar.gz')
PY
tar -xzf /tmp/vnjob-source.tar.gz -C /opt/vn-it-job-market
bash /opt/vn-it-job-market/deploy/ec2/install.sh
"""}},
            }},
        },
        "Outputs": {"InstanceId": {"Value": ref("Instance")}, "SecurityGroupId": {"Value": ref("SecurityGroup")}},
    }
    target = ROOT / "deploy/ec2/stack.json"
    target.write_text(json.dumps(stack, indent=2) + "\n", encoding="utf-8")
    print(target)


if __name__ == "__main__":
    build()
