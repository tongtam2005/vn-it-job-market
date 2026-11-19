$ErrorActionPreference = 'Stop'
Write-Host 'Gia han phien AWS cho ung dung. Hay hoan tat dang nhap tren trinh duyet.'
& 'C:\Users\ASUS\AppData\Local\Programs\Amazon\AWSCLIV2\aws.exe' login --profile default --region ap-southeast-1
if ($LASTEXITCODE -eq 0) {
    Write-Host 'Da dang nhap AWS. Quay lai ung dung va bam Ket noi lai AWS.'
} else {
    Write-Host 'Dang nhap AWS chua hoan tat. Vui long thu lai.'
}
Read-Host 'Nhan Enter de dong cua so'
