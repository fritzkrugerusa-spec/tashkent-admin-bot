from app.keyboards import (
    BTN_OPEN_APP,
    BTN_OPEN_OWNER,
    mini_app_launch_keyboard,
)


def test_mini_app_uses_inline_web_app_button_that_receives_telegram_init_data():
    markup = mini_app_launch_keyboard("https://example.com/app")

    assert len(markup.inline_keyboard) == 1
    button = markup.inline_keyboard[0][0]
    assert button.text == BTN_OPEN_APP
    assert button.web_app.url == "https://example.com/app"


def test_owner_receives_separate_protected_dashboard_button():
    markup = mini_app_launch_keyboard(
        "https://example.com/app",
        owner_url="https://example.com/owner",
    )

    assert len(markup.inline_keyboard) == 2
    owner_button = markup.inline_keyboard[1][0]
    assert owner_button.text == BTN_OPEN_OWNER
    assert owner_button.web_app.url == "https://example.com/owner"
