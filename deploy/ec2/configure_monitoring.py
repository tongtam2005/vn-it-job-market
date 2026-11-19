"""Add scoped CloudWatch log delivery for the project's existing EC2 role."""
import json
from pathlib import Path
import boto3

ROOT = Path(__file__).resolve().parents[2]
GROUP = "/vn-it-job-market/ec2"


def main():
    state = json.loads((ROOT / "data/control/ec2_deployment.json").read_text())
    region = state["region"]
    logs = boto3.client("logs", region_name=region)
    try:
        logs.create_log_group(logGroupName=GROUP, tags={"Project": "vn-it-job-market"})
    except logs.exceptions.ResourceAlreadyExistsException:
        arn = f"arn:aws:logs:{region}:381924757765:log-group:{GROUP}"
        if logs.list_tags_for_resource(resourceArn=arn).get("tags", {}).get("Project") != "vn-it-job-market":
            raise RuntimeError("Refusing to change an unrelated log group")
    logs.put_retention_policy(logGroupName=GROUP, retentionInDays=14)
    cf = boto3.client("cloudformation", region_name=region)
    role = cf.describe_stack_resource(StackName=state["stack_name"], LogicalResourceId="Role")["StackResourceDetail"]["PhysicalResourceId"]
    arn = f"arn:aws:logs:{region}:381924757765:log-group:{GROUP}"
    policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
        "Action": ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
        "Resource": [arn, arn + ":*"]}]}
    boto3.client("iam").put_role_policy(RoleName=role, PolicyName="EC2CloudWatchLogs", PolicyDocument=json.dumps(policy))
    logs.put_metric_filter(logGroupName=GROUP, filterName="PipelineFailure",
        filterPattern='"FAILED"', metricTransformations=[{"metricName": "PipelineFailure",
        "metricNamespace": "VietnamITJobMarket", "metricValue": "1", "defaultValue": 0.0}])
    boto3.client("cloudwatch", region_name=region).put_metric_alarm(
        AlarmName="vn-it-job-market-pipeline-failed", Namespace="VietnamITJobMarket",
        MetricName="PipelineFailure", Statistic="Sum", Period=300, EvaluationPeriods=1,
        Threshold=1, ComparisonOperator="GreaterThanOrEqualToThreshold", TreatMissingData="notBreaching",
        AlarmDescription="Console alarm only; notification destination has not been configured.")
    state["cloudwatch_log_group"] = GROUP
    state["monitoring_inline_policy"] = "EC2CloudWatchLogs"
    state["pipeline_failure_alarm"] = "vn-it-job-market-pipeline-failed"
    (ROOT / "data/control/ec2_deployment.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print("MONITORING_IAM_READY", GROUP, "retention 14 days")


if __name__ == "__main__":
    main()
