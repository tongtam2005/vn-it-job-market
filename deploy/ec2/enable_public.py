"""Open only HTTP/HTTPS on this deployment's security group, tracked by CF."""
import json
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[2]


if __name__ == "__main__":
    path = ROOT / "data/control/ec2_deployment.json"
    state = json.loads(path.read_text())
    ec2 = boto3.client("ec2", region_name=state["region"])
    instance = ec2.describe_instances(InstanceIds=[state["InstanceId"]])["Reservations"][0]["Instances"][0]
    if instance["State"]["Name"] != "running":
        raise RuntimeError("Instance must be running")
    ip = instance["PublicIpAddress"]
    template = {"AWSTemplateFormatVersion": "2010-09-09", "Description": "Public web ingress for Vietnam IT Job Market",
        "Parameters": {"GroupId": {"Type": "AWS::EC2::SecurityGroup::Id"}}, "Resources": {}}
    for port in (80, 443):
        template["Resources"][f"Web{port}"] = {"Type": "AWS::EC2::SecurityGroupIngress", "Properties": {
            "GroupId": {"Ref": "GroupId"}, "IpProtocol": "tcp", "FromPort": port, "ToPort": port,
            "CidrIp": "0.0.0.0/0", "Description": "Public web: ACME/redirect" if port == 80 else "Public HTTPS dashboard"}}
    (ROOT / "deploy/ec2/public-stack.json").write_text(json.dumps(template, indent=2), encoding="utf-8")
    cf = boto3.client("cloudformation", region_name=state["region"])
    name = state["stack_name"] + "-public"
    try:
        existing = cf.describe_stacks(StackName=name)["Stacks"][0]
        print("EXISTING_PUBLIC_STACK", existing["StackStatus"])
    except ClientError as error:
        if error.response["Error"]["Code"] != "ValidationError" or "does not exist" not in str(error):
            raise
        cf.create_stack(StackName=name, TemplateBody=json.dumps(template),
            Parameters=[{"ParameterKey": "GroupId", "ParameterValue": state["SecurityGroupId"]}],
            Tags=[{"Key": "Project", "Value": "vn-it-job-market"}], OnFailure="ROLLBACK")
        print("PUBLIC_WEB_RULES_CREATING")
    state.update(public_ip=ip, public_stack_name=name)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print("PUBLIC_IP", ip)
