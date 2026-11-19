"""Read-only account integrity audit without revealing hashes or credentials."""
import base64
from collections import Counter
from s3_store import S3Store


def hash_valid(encoded):
    try:
        algorithm, rounds, salt, digest = encoded.split("$")
        return (algorithm == "pbkdf2_sha256" and 600000 <= int(rounds) <= 2000000
                and len(base64.b64decode(salt, validate=True)) >= 16
                and len(base64.b64decode(digest, validate=True)) == 32)
    except (ValueError, TypeError, AttributeError):
        return False


if __name__ == "__main__":
    accounts = S3Store().accounts()
    counts = Counter(str(account.get("email", "")).strip().lower() for account in accounts.values())
    print("ACCOUNT_COUNT", len(accounts))
    print("DUPLICATE_EMAIL_GROUPS", sum(count > 1 for count in counts.values()))
    for index, (key, account) in enumerate(accounts.items(), 1):
        email = str(account.get("email", ""))
        print("ACCOUNT", index, "ROLE", account.get("role"), "ENABLED", account.get("enabled", True),
              "ID_PRESENT", bool(account.get("user_id")), "HASH_VALID", hash_valid(account.get("password_hash")),
              "EMAIL_PRESENT", bool(email), "EMAIL_IS_KEY", key == email.strip().lower())
