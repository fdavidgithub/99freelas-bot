import pytest

from bot import approvals
from bot.sources import registry
from bot.telegram_dispatcher import TelegramDispatcher
from tests.fakes import _FonteFake


@pytest.fixture
def flow(monkeypatch):
    source = _FonteFake()
    monkeypatch.setattr(registry, "_BY_NAME", {**registry._BY_NAME, "fake": source})
    monkeypatch.setattr(registry, "ALL_SOURCES", registry.ALL_SOURCES + [source])
    source.run_cycle({})
    return TelegramDispatcher(registry.ALL_SOURCES, {})


@pytest.mark.parametrize("action,decision", [("approve", "approved"), ("reject", "rejected")])
def test_decision_recorded_once(flow, telegram, action, decision):
    telegram.push_callback(f"{action}:fk-1")
    flow.poll()
    flow.poll()
    assert approvals.get_pending("fk-1")["decision"] == decision
    assert len(telegram.of("answerCallbackQuery")) == 1


@pytest.mark.parametrize("callback", ["noop", "approve", "unknown:x", "approve:a:b"])
def test_unknown_callback_is_acknowledged(flow, telegram, callback):
    telegram.push_callback(callback)
    flow.poll()
    assert telegram.of("answerCallbackQuery")
    assert approvals.get_pending("fk-1")["decision"] is None


def test_invalid_edit_keeps_pending_request(flow, telegram):
    telegram.push_callback("editf:v:fk-1")
    flow.poll()
    message_id = approvals.get_pending("fk-1")["pending_edit"]["prompt_message_id"]
    telegram.push_message("  ", reply_to=message_id)
    flow.poll()
    assert approvals.get_pending("fk-1")["pending_edit"] is not None


def test_retry_pending_and_approved(flow, telegram):
    telegram.push_callback("retry:fk-1")
    flow.poll()
    assert "aguardando" in telegram.last("answerCallbackQuery")["text"]
    approvals.record_decision("fk-1", "approved")
    telegram.push_callback("retry:fk-1")
    flow.poll()
    assert "sendo enviado" in telegram.last("answerCallbackQuery")["text"]
