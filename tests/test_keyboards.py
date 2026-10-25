from app.keyboards import (
    BTN_OPEN_APP,
    mini_app_launch_keyboard,
)


def test_mini_app_uses_inline_web_app_button_that_receives_telegram_init_data():
    markup = mini_app_launch_keyboard("https://example.com/app")

    assert len(markup.inline_keyboard) == 1
    button = markup.inline_keyboard[0][0]
    assert button.text == BTN_OPEN_APP
    assert button.web_app.url == "https://example.com/app"
