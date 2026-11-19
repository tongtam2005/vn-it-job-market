"""Read-only live deployment checks. Never print password hashes or credentials."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
from s3_store import S3Store

if __name__ == "__main__":
    accounts = S3Store().accounts()
    print("S3_ACCOUNT_COUNT", len(accounts))
    print("ADMIN_READY", any(account.get("role") == "ADMIN" for account in accounts.values()))
    test = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60)
    test.run(timeout=60)
    print("APP_EXCEPTION_COUNT", len(test.exception))
    for error in test.exception:
        print("APP_EXCEPTION", error.message)
    print("APP_ERROR_COUNT", len(test.error))
    for error in test.error:
        print("APP_ERROR", error.value)
    print("PUBLIC_DASHBOARD_METRICS", len(test.metric))
    print("PUBLIC_DASHBOARD_TABLES", len(test.dataframe))
    if test.exception or test.error or not test.metric:
        raise SystemExit(1)
    test.button(key="auth_open_login").click().run(timeout=60)
    assert any(button.key == "auth_show_signup" for button in test.button), "Registration entry missing"
    print("REGISTRATION_FORM_AVAILABLE")
    print("LIVE_PUBLIC_DASHBOARD_OK")

