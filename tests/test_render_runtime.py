from pathlib import Path
import tomllib

from app.bot import build_health_url, parse_keep_alive_interval, resolve_bind_host


ROOT = Path(__file__).resolve().parents[1]


def test_build_health_url_from_render_external_url():
    assert build_health_url("https://admin-bot.onrender.com/") == (
        "https://admin-bot.onrender.com/health"
    )


def test_build_health_url_rejects_non_https_and_credentials():
    assert build_health_url("http://admin-bot.onrender.com") is None
    assert build_health_url("https://user:password@example.com") is None
    assert build_health_url("") is None


def test_keep_alive_interval_is_validated_and_limited():
    assert parse_keep_alive_interval("600") == 600
    assert parse_keep_alive_interval("invalid") == 600
    assert parse_keep_alive_interval("5") == 60
    assert parse_keep_alive_interval("99999") == 3600


def test_render_binds_publicly_even_without_blueprint_host_variable():
    assert resolve_bind_host(None, is_render=True) == "0.0.0.0"
    assert resolve_bind_host("", is_render=True) == "0.0.0.0"
    assert resolve_bind_host(None, is_render=False) == "127.0.0.1"
    assert resolve_bind_host("127.0.0.2", is_render=True) == "127.0.0.2"


def test_distribution_build_only_discovers_application_package():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    discovery = config["tool"]["setuptools"]["packages"]["find"]

    assert discovery["include"] == ["app*"]
    assert "migrations*" in discovery["exclude"]
    assert config["build-system"]["build-backend"] == "setuptools.build_meta"


def test_render_runtime_is_reproducibly_pinned():
    python_version = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")

    assert python_version == "3.12.14"
    assert "buildCommand: python -m pip install --requirement requirements.lock" in blueprint
    assert "- key: PYTHON_VERSION\n        value: 3.12.14" in blueprint
