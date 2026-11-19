"""One-time initial ADMIN creation. No plaintext password is saved."""
import argparse
import getpass
from passwords import hash_password
from s3_store import BUCKET, S3Store

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", default=BUCKET)
    parser.add_argument("--prefix", default="users/")
    parser.add_argument("--username")
    parser.add_argument("--email")
    args = parser.parse_args()
    username = (args.username or input("Tên ADMIN (chữ thường): ")).strip().lower()
    email = (args.email or input("Email: ")).strip()
    password = getpass.getpass("Mật khẩu (ít nhất 8 ký tự): ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        raise SystemExit("Mật khẩu không khớp.")
    S3Store(bucket=args.bucket, prefix=args.prefix).create_account(
        username, hash_password(password), email, role="ADMIN", bootstrap=True)
    print("Đã tạo ADMIN trên S3:", username)
    input("Nhấn Enter để đóng cửa sổ...")


