"""Read deployment/pipeline status without printing account data or credentials."""
import json
from pathlib import Path
import time
import sys
import boto3

ROOT = Path(__file__).resolve().parents[2]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    state = json.loads((ROOT / "data/control/ec2_deployment.json").read_text())
    client = boto3.client("ssm", region_name=state["region"])
    activation = state.get("activation_command_id")
    if activation:
        result = client.get_command_invocation(CommandId=activation, InstanceId=state["InstanceId"])
        print("ACTIVATION", result["Status"])
        state["activation_status"] = result["Status"]
        (ROOT / "data/control/ec2_deployment.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
        if result["Status"] not in ("Pending", "InProgress", "Delayed"):
            print(result.get("StandardOutputContent", "")[-2200:])
            print(result.get("StandardErrorContent", "")[-1200:])
    command = """cd /opt/vn-it-job-market
python3 - <<'PY'
import json,math,subprocess
from pathlib import Path
raw=Path('data/raw/itviec')
discovery=sorted(raw.glob('itviec_urls_*.json'),key=lambda p:p.stat().st_mtime)
batches=list((raw/'batches').glob('itviec_batch_*.json'))
result={}
if discovery:
 urls=json.loads(discovery[-1].read_text()).get('job_urls',[])
 result.update(discovered=len(urls),total_batches=math.ceil(len(urls)/25),completed_batches=sum(json.loads(p.read_text()).get('batch_complete') is True for p in batches))
for name in ['vnjob-dashboard','vnjob-pipeline','vnjob-pipeline.timer','vnjob-projection.timer','amazon-cloudwatch-agent']:
 result[name]=subprocess.run(['systemctl','is-active',name],capture_output=True,text=True).stdout.strip()
statuses=sorted(Path('data/runs').glob('*/status.json'),key=lambda p:p.stat().st_mtime)
if statuses:result['latest_run']=json.loads(statuses[-1].read_text())
print(json.dumps(result))
PY
"""
    command_id = client.send_command(InstanceIds=[state["InstanceId"]], DocumentName="AWS-RunShellScript",
        Parameters={"commands": [command]})["Command"]["CommandId"]
    for _ in range(10):
        time.sleep(2)
        response = client.get_command_invocation(CommandId=command_id, InstanceId=state["InstanceId"])
        if response["Status"] not in ("Pending", "InProgress", "Delayed"):
            print(response.get("StandardOutputContent", "").strip())
            print(response.get("StandardErrorContent", "").strip())
            return
    print("STATUS_COMMAND_PENDING", command_id)


if __name__ == "__main__":
    main()
