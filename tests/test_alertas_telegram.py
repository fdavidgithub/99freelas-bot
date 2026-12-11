"""ALERTAS_TELEGRAM=false silencia erros encaminhados e status do bot; propostas seguem chegando."""
import logging

import pytest

from bot import notifier


def _erro():
    notifier.TelegramErrorHandler().emit(logging.LogRecord("bot.x", logging.ERROR, "", 0, "deu ruim", None, None))


def test_default_continua_enviando_alertas(telegram, monkeypatch):
    monkeypatch.delenv("ALERTAS_TELEGRAM", raising=False)
    _erro()
    notifier.notify_bot_status("started")
    assert len(telegram.of("sendMessage")) == 2


@pytest.mark.parametrize("valor", ["false", "0", "off", "FALSE"])
def test_desligado_nao_envia_erro_nem_status(telegram, monkeypatch, valor):
    monkeypatch.setenv("ALERTAS_TELEGRAM", valor)
    _erro()
    for evento in ("started", "stopped", "stopped_error", "cycle_error", "cycle_recovered",
                   "source_disabled", "source_started", "auth_failed", "reloaded"):
        notifier.notify_bot_status(evento, "detalhe")
    assert telegram.of("sendMessage") == []


def test_desligado_mantem_pedido_de_aprovacao(telegram, monkeypatch):
    monkeypatch.setenv("ALERTAS_TELEGRAM", "false")
    notifier.send_approval_message("proposta", {"inline_keyboard": []})
    assert telegram.methods()


def test_lido_a_cada_envio(telegram, monkeypatch):
    monkeypatch.setenv("ALERTAS_TELEGRAM", "false")
    _erro()
    monkeypatch.setenv("ALERTAS_TELEGRAM", "true")
    notifier.notify_bot_status("started")
    assert len(telegram.of("sendMessage")) == 1
