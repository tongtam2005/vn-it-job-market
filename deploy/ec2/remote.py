"""Run a reviewed shell script on this project's instance via SSM.

Outputs only the SSM command ID. Inspect results separately to avoid blocking.
"""
import argparse
import json
from pathlib import Path
import boto3

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("script", type=Path)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    state = json.loads((ROOT / "data/control/ec2_deployment.json").read_text())
    script = args.script.resolve()
    script.relative_to(ROOT)
    if script.suffix != ".sh":
        raise ValueError("Expected a workspace shell script")
    response = boto3.client("ssm", region_name=state["region"]).send_command(
        InstanceIds=[state["InstanceId"]], DocumentName="AWS-RunShellScript",
        Parameters={"commands": [script.read_text(encoding="utf-8-sig")], "executionTimeout": [str(args.timeout)]},
        Comment="Vietnam IT Job Market deployment verification")
    command = response["Command"]["CommandId"]
    state["last_command_id"] = command
    state.setdefault("commands", {})[script.name] = command
    (ROOT / "data/control/ec2_deployment.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print("SSM_COMMAND", command)


if __name__ == "__main__":
    main()
