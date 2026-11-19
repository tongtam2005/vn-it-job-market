"""Export deployable source, tests and EC2 guide; exclude all runtime data/secrets."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("dashboard", "collectors", "processors", "config", "sql", "deploy/ec2", "tests")


if __name__ == "__main__":
    files = {ROOT / name for name in ("README.md", "requirements.txt", ".gitignore", ".streamlit/secrets.toml.example", ".streamlit/config.toml",
        "AUTHENTICATION.md", "docs/EC2_DEPLOYMENT.md", "docs/EC2_PUBLIC_ACCESS.md", "docs/SOFT_DELETE_PHASE3.md", "utils/export_ec2_source.py")}
    for folder in FOLDERS:
        files.update(p for p in (ROOT / folder).rglob("*") if p.is_file()
                     and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".bak"))
    output = ROOT / "data/releases/ec2_deployment_source.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(files):
            archive.write(file, arcname=file.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert not any(name == ".streamlit/secrets.toml" or name.startswith(("data/", ".aws/", ".venv/")) for name in archive.namelist())
    print(output, len(files), "source/test/documentation files")
