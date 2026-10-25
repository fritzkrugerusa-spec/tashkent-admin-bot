from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_user_facing_server_identity_is_canonical_92():
    source_files = (
        PROJECT_ROOT / "app" / "handlers" / "reports.py",
        PROJECT_ROOT / "app" / "handlers" / "staff.py",
        PROJECT_ROOT / "app" / "miniapp" / "api.py",
        PROJECT_ROOT / "app" / "miniapp" / "web.py",
        PROJECT_ROOT / "app" / "miniapp" / "static" / "index.html",
        PROJECT_ROOT / "app" / "miniapp" / "static" / "app.js",
        PROJECT_ROOT / "app" / "miniapp" / "static" / "app-v2.js",
    )

    for path in source_files:
        contents = path.read_text(encoding="utf-8")
        assert "сервере 62" not in contents.casefold(), path
        assert "сервер №62" not in contents.casefold(), path

