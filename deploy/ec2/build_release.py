"""Build a source-only release. Never transfer local credentials or runtime data."""
from pathlib import Path
import io
import tarfile

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("dashboard", "collectors", "processors", "config", "sql", "deploy")


def build():
    output = ROOT / "data/releases/ec2-source.tar.gz"
    output.parent.mkdir(parents=True, exist_ok=True)
    files = [ROOT / "README.md", ROOT / "requirements.txt", ROOT / "requirements.lock.txt", ROOT / ".streamlit/secrets.toml.example", ROOT / ".streamlit/config.toml",
             ROOT / ".gitignore", ROOT / "AUTHENTICATION.md", ROOT / "docs/EC2_DEPLOYMENT.md",
             ROOT / "docs/EC2_PUBLIC_ACCESS.md",
             ROOT / "docs/SOFT_DELETE_PHASE3.md", ROOT / "docs/OPERATIONS_RUNBOOK.md",
             ROOT / "docs/CRITERIA_COMPLETION.md", ROOT / "docs/UNUSED_CODE_CLEANUP.md"]
    for folder in FOLDERS:
        files.extend(path for path in (ROOT / folder).rglob("*") if path.is_file()
                     and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".bak"))
    with tarfile.open(output, "w:gz") as archive:
        for path in sorted(files):
            relative = path.relative_to(ROOT).as_posix()
            info = archive.gettarinfo(str(path), arcname=relative)
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mode = 0o755 if path.suffix == ".sh" else 0o644
            content = path.read_bytes()
            if path.suffix in (".sh", ".service", ".timer"):
                content = content.replace(b"\r\n", b"\n")
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    print(output)


if __name__ == "__main__":
    build()
