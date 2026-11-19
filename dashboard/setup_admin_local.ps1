$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'E:\vn-it-job-market'
Write-Host 'Tao ADMIN tren S3 that. Mat khau khong hien thi khi nhap.'
Write-Host 'Username: tongtambanphong'
Write-Host 'Email: tongtambanphong@gmail.com'
& '.\.venv\Scripts\python.exe' 'dashboard\bootstrap_admin.py' --username tongtambanphong --email tongtambanphong@gmail.com
if ($LASTEXITCODE -ne 0) { Read-Host 'Co loi. Nhan Enter de dong' }
