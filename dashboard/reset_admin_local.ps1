$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'E:\vn-it-job-market'
Write-Host 'Dat lai mat khau ADMIN tren S3. Mat khau khong hien thi khi nhap.'
& '.\.venv\Scripts\python.exe' 'dashboard\reset_admin_password.py' --username tongtambanphong --email tongtambanphong@gmail.com
