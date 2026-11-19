"""Local operator recovery using AWS credentials; never exposed as a website action."""
import argparse
import getpass
from passwords import hash_password
from s3_store import BUCKET, S3Store, StorageError, now


def reset_admin_password(store, username, email, password_hash):
    def change(data):
        account = data.get("accounts", {}).get(username)
        if not account or account.get("role") != "ADMIN" or account.get("email") != email:
            raise ValueError("Không tìm thấy ADMIN đúng tên đăng nhập và email.")
        account["password_hash"] = password_hash
        account["password_changed_at"] = now()
        account["session_version"] = int(account.get("session_version", 0)) + 1
        account.pop("security_challenges", None)
    store.update("accounts.json", {"accounts": {}}, change)


def main():
    parser = argparse.ArgumentParser(description="Đặt lại mật khẩu ADMIN bằng quyền AWS trên máy.")
    parser.add_argument("--bucket", default=BUCKET)
    parser.add_argument("--prefix", default="users/")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    store = S3Store(bucket=args.bucket, prefix=args.prefix)
    username = args.username.strip().lower()
    email = args.email.strip()
    account = store.accounts().get(username)
    if not account or account.get("role") != "ADMIN" or account.get("email") != email:
        raise ValueError("Không tìm thấy ADMIN đúng tên đăng nhập và email.")
    print("Đã tìm thấy ADMIN:", username)
    print("Chỉ thay mật khẩu; giữ nguyên user_id, email, quyền và dữ liệu cá nhân.")
    while True:
        password = getpass.getpass("Mật khẩu mới (ít nhất 8 ký tự): ")
        confirmation = getpass.getpass("Nhập lại mật khẩu mới: ")
        if password != confirmation:
            print("Mật khẩu không khớp. Vui lòng nhập lại.")
            continue
        try:
            encoded = hash_password(password)
        except ValueError as error:
            print(error)
            continue
        reset_admin_password(store, username, email, encoded)
        print("Đã đặt lại mật khẩu ADMIN trên S3 thành công.")
        break


if __name__ == "__main__":
    try:
        main()
    except (ValueError, StorageError) as error:
        print("Không thể đặt lại mật khẩu:", error)
    input("Nhấn Enter để đóng cửa sổ...")
