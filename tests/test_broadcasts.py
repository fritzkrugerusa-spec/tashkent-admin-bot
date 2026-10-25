import pytest
from aiogram.exceptions import TelegramRetryAfter
from types import SimpleNamespace

from app.handlers.broadcasts import (
    acknowledge_broadcast,
    recipient_message,
    select_broadcast_recipients,
    send_with_retry,
)
from app.models import Administrator


def make_admin(telegram_id, nickname, active=True):
    return Administrator(2, telegram_id, nickname, "Администратор", "3", "01.01.2026", 0, {}, is_active=active)


def test_broadcast_recipients_are_active_valid_and_unique():
    recipients = select_broadcast_recipients([
        make_admin(101, "First"),
        make_admin(101, "Duplicate"),
        make_admin(None, "No_Id"),
        make_admin(-1, "Invalid"),
        make_admin(202, "Inactive", active=False),
        make_admin(303, "Leader"),
    ])

    assert recipients == [(101, "First"), (303, "Leader")]


def test_broadcast_message_escapes_user_text_and_sender():
    text = recipient_message("Сбор <срочно>", "Leader<&")

    assert "Сбор &lt;срочно&gt;" in text
    assert "Leader&lt;&amp;" in text
    assert "Я ознакомился" not in text


@pytest.mark.asyncio
async def test_broadcast_retries_once_after_retry_after(monkeypatch):
    retry_error = TelegramRetryAfter.__new__(TelegramRetryAfter)
    retry_error.retry_after = 0

    class FakeBot:
        calls = 0

        async def send_message(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise retry_error

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr("app.handlers.broadcasts.asyncio.sleep", no_sleep)
    bot = FakeBot()

    success, error = await send_with_retry(bot, 101, "message", None)

    assert success is True
    assert error is None
    assert bot.calls == 2


@pytest.mark.asyncio
async def test_acknowledged_broadcast_message_is_deleted():
    class FakeDatabase:
        async def acknowledge_broadcast(self, broadcast_id, telegram_user_id):
            assert broadcast_id == 17
            assert telegram_user_id == 101
            return True

    class FakeMessage:
        deleted = False

        async def delete(self):
            self.deleted = True

    class FakeCallback:
        data = "broadcast:ack:17"
        from_user = SimpleNamespace(id=101)
        message = FakeMessage()
        answers = []

        async def answer(self, text, **kwargs):
            self.answers.append((text, kwargs))

    callback = FakeCallback()

    await acknowledge_broadcast(callback, FakeDatabase())

    assert callback.message.deleted is True
    assert callback.answers == [("✅ Ознакомление подтверждено", {})]


@pytest.mark.asyncio
async def test_unregistered_acknowledgement_keeps_broadcast_message():
    class FakeDatabase:
        async def acknowledge_broadcast(self, _broadcast_id, _telegram_user_id):
            return False

    class FakeMessage:
        deleted = False

        async def delete(self):
            self.deleted = True

    class FakeCallback:
        data = "broadcast:ack:17"
        from_user = SimpleNamespace(id=101)
        message = FakeMessage()

        async def answer(self, _text, **_kwargs):
            return None

    callback = FakeCallback()

    await acknowledge_broadcast(callback, FakeDatabase())

    assert callback.message.deleted is False
