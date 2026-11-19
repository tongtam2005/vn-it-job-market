# Opens a private SSM tunnel only. Does not expose EC2 ports to the Internet.
$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$taskState = Get-Content -LiteralPath (Join-Path $taskRoot 'data\control\ec2_deployment.json') -Raw | ConvertFrom-Json
$taskPluginDir = Join-Path $taskRoot 'data\tools\session-manager\portable\bin'
$taskPlugin = Join-Path $taskPluginDir 'session-manager-plugin.exe'
$taskAws = Join-Path $env:LOCALAPPDATA 'Programs\Amazon\AWSCLIV2\aws.exe'
if (!(Test-Path -LiteralPath $taskPlugin)) { throw 'Download the official Session Manager package into data/tools/session-manager/portable first.' }
if (!(Test-Path -LiteralPath $taskAws)) { throw 'AWS CLI v2 is required.' }
if ((Get-AuthenticodeSignature -LiteralPath $taskPlugin).Status -ne 'Valid') { throw 'Invalid Session Manager executable signature.' }
if (Get-NetTCPConnection -LocalPort 18501 -State Listen -ErrorAction SilentlyContinue) { throw 'Local port 18501 is already in use; inspect the existing tunnel first.' }
$env:PATH = "$taskPluginDir;$env:PATH"
$taskParameters = Join-Path $taskRoot 'data\control\ec2_tunnel_parameters.json'
[System.IO.File]::WriteAllText($taskParameters, '{"portNumber":["8501"],"localPortNumber":["18501"]}', (New-Object System.Text.UTF8Encoding($false)))
$taskProcess = Start-Process -FilePath $taskAws -ArgumentList @('ssm','start-session','--target',$taskState.InstanceId,'--document-name','AWS-StartPortForwardingSession','--parameters',"file://$taskParameters",'--region',$taskState.region,'--profile','default') -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskRoot 'data\control\ec2_tunnel.log') -RedirectStandardError (Join-Path $taskRoot 'data\control\ec2_tunnel_error.log')
Write-Output "Tunnel process: $($taskProcess.Id). Private URL: http://127.0.0.1:18501"
