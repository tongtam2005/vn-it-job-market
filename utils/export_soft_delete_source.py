"""Export current Phase 3 source without credentials, backups or runtime control data."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "README.md", ".gitignore", "requirements.txt", ".streamlit/config.toml",
    "dashboard/app.py", "dashboard/auth.py", "dashboard/market_dashboard.py",
    "dashboard/job_data.py", "dashboard/job_actions.py", "dashboard/job_components.py",
    "dashboard/personal_pages.py", "dashboard/moderation_store.py",
    "dashboard/job_admin_service.py", "dashboard/job_management.py",
    "dashboard/moderation_watch.py", "dashboard/admin_monitoring.py",
    "tests/test_moderation.py", "tests/ui_moderation_smoke.py",
    "utils/export_soft_delete_source.py",
    "dashboard/moderation_config.py", "dashboard/s3_moderation_store.py",
    "dashboard/athena_admin.py", "dashboard/deploy_moderation_phase2.py",
    "dashboard/verify_moderation_athena.py", "tests/test_s3_moderation.py", "tests/test_job_actions.py",
    "sql/create_itviec_moderation_table.sql", "sql/create_itviec_deleted_jobs_view.sql",
    "sql/create_itviec_active_jobs_view.sql", "sql/create_itviec_active_skills_view.sql",
    "config/moderation_iam_policy.json", ".streamlit/secrets.toml.example",
    "dashboard/dynamo_codec.py", "dashboard/dynamo_moderation_store.py",
    "dashboard/moderation_projection.py", "dashboard/deploy_moderation_phase3.py",
    "dashboard/verify_dynamo_transactions.py", "tests/fake_dynamo.py",
    "tests/test_dynamo_moderation.py", "tests/test_dynamo_migration.py",
    "sql/create_itviec_moderation_v3_table.sql", "sql/create_itviec_deleted_jobs_v3_view.sql",
    "sql/create_itviec_active_jobs_v3_view.sql", "sql/create_itviec_active_skills_v3_view.sql",
    "sql/alias_itviec_deleted_jobs_v3.sql", "sql/alias_itviec_active_jobs_v3.sql",
    "sql/alias_itviec_active_job_skills_v3.sql", "config/moderation_dynamodb_iam_policy.json",
]

if __name__ == "__main__":
    # Include the current source/test dependency closure, not only the old
    # Phase 3 file list. Runtime data and credentials remain outside this export.
    FILES = sorted(set(FILES) | {path.relative_to(ROOT).as_posix()
        for folder in ("dashboard", "tests", "collectors", "processors", "config", "sql", "deploy/ec2")
        for path in (ROOT / folder).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
        and path.suffix not in (".pyc", ".pyo", ".bak")})
    output_dir = ROOT / "data" / "releases"
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "SOFT_DELETE_PHASE3_FULL_CODE.md"
    sections = ["# Full code — Soft delete Phase 3\n\nCurrent full source/config files for Phase 3 in the existing project.\n"]
    for name in FILES:
        path = ROOT / name
        language = {".py": "python", ".sql": "sql", ".json": "json"}.get(path.suffix, "text")
        sections.append(f"\n## {name}\n\n````{language}\n{path.read_text(encoding='utf-8-sig').rstrip()}\n````\n")
    target.write_text("".join(sections), encoding="utf-8")
    archive = output_dir / "soft_delete_phase3_source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES + ["docs/SOFT_DELETE.md", "docs/SOFT_DELETE_PHASE2.md", "docs/SOFT_DELETE_PHASE3.md", "AUTHENTICATION.md"]:
            bundle.write(ROOT / name, arcname=name)
    print("Exported", len(FILES), "source/config files; credentials and runtime control data excluded.")
