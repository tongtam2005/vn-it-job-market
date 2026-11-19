"""Build a reviewable CloudFormation template locally; never call AWS."""
import json
from pathlib import Path


def template():
    ref = lambda name: {"Ref": name}
    resources = {
        "Notifications": {"Type": "AWS::SNS::Topic", "Properties": {"Subscription": [
            {"Protocol": "email", "Endpoint": ref("NotificationEmail")}]}},
        "MetricsPermission": {"Type": "AWS::IAM::Policy", "Properties": {
            "PolicyName": "VNJobHealthMetrics", "Roles": [ref("RuntimeRoleName")],
            "PolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow",
                "Action": "cloudwatch:PutMetricData", "Resource": "*",
                "Condition": {"StringEquals": {"cloudwatch:namespace": "VietnamITJobMarket/Health"}}}]}}},
        "Budget": {"Type": "AWS::Budgets::Budget", "Properties": {
            "Budget": {"BudgetName": "vnjob-monthly-account-budget", "BudgetType": "COST", "TimeUnit": "MONTHLY",
                       "BudgetLimit": {"Amount": ref("MonthlyBudgetUSD"), "Unit": "USD"}},
            "NotificationsWithSubscribers": [{"Notification": {"NotificationType": kind,
                "ComparisonOperator": "GREATER_THAN", "Threshold": threshold, "ThresholdType": "PERCENTAGE"},
                "Subscribers": [{"SubscriptionType": "EMAIL", "Address": ref("NotificationEmail")}]}
                for kind, threshold in (("ACTUAL", 80), ("ACTUAL", 100), ("FORECASTED", 100))]}},
    }
    for name, namespace, metric, threshold, missing in (
        ("Disk", "VietnamITJobMarket/Health", "DiskUsedPercent", 80, "breaching"),
        ("Memory", "VietnamITJobMarket/Health", "MemoryUsedPercent", 85, "breaching"),
        ("StaleData", "VietnamITJobMarket/Health", "HoursSincePublication", 30, "breaching"),
        ("CPU", "AWS/EC2", "CPUUtilization", 85, "notBreaching"),
        ("InstanceStatus", "AWS/EC2", "StatusCheckFailed", 0, "notBreaching"),
        ("Pipeline", "VietnamITJobMarket", "PipelineFailure", 0, "notBreaching"),
    ):
        props = {"Namespace": namespace, "MetricName": metric, "Statistic": "Maximum", "Period": 300,
                 "EvaluationPeriods": 2, "Threshold": threshold, "ComparisonOperator": "GreaterThanThreshold",
                 "TreatMissingData": missing, "AlarmActions": [ref("Notifications")], "OKActions": [ref("Notifications")]}
        if name == "Pipeline":
            props.update(Statistic="Sum", EvaluationPeriods=1)
        else:
            props["Dimensions"] = [{"Name": "InstanceId", "Value": ref("InstanceId")}]
        resources[name + "Alarm"] = {"Type": "AWS::CloudWatch::Alarm", "Properties": props}
    return {"AWSTemplateFormatVersion": "2010-09-09", "Description": "Optional VNJob notifications, health alarms and account-wide budget",
            "Parameters": {"InstanceId": {"Type": "AWS::EC2::Instance::Id"},
                "RuntimeRoleName": {"Type": "String"}, "NotificationEmail": {"Type": "String", "AllowedPattern": "[^@ ]+@[^@ ]+\\.[^@ ]+"},
                "MonthlyBudgetUSD": {"Type": "Number", "Default": 40, "MinValue": 1}}, "Resources": resources}


if __name__ == "__main__":
    target = Path(__file__).with_name("alerts.template.json")
    target.write_text(json.dumps(template(), indent=2), encoding="utf-8")
    print(target)
