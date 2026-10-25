from app.bot import build_health_url, parse_keep_alive_interval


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
