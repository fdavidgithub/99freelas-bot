"""Retry de getUpdates em queda de conexão; métodos de escrita nunca são repetidos."""
import logging

import requests

from bot import telegram_api


def _falhando(telegram, falhas):
    original = telegram.post
    estado = {"n": 0}

    def post(url, **kw):
        estado["n"] += 1
        if estado["n"] <= falhas:
            raise requests.exceptions.ConnectionError("Connection reset by peer")
        return original(url, **kw)

    return post, estado


def test_getupdates_recupera_na_segunda_tentativa(monkeypatch, telegram, caplog):
    post, estado = _falhando(telegram, 1)
    monkeypatch.setattr(requests, "post", post)
    pausas = []
    monkeypatch.setattr(telegram_api.time, "sleep", pausas.append)
    with caplog.at_level(logging.DEBUG):
        assert telegram_api.call("getUpdates", {"timeout": 0}) == []
    assert estado["n"] == 2 and pausas == [1]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_getupdates_falha_em_todas_as_tentativas(monkeypatch, telegram, caplog):
    post, estado = _falhando(telegram, 99)
    monkeypatch.setattr(requests, "post", post)
    pausas = []
    monkeypatch.setattr(telegram_api.time, "sleep", pausas.append)
    with caplog.at_level(logging.DEBUG):
        assert telegram_api.call("getUpdates", {"timeout": 0}) is None
    assert estado["n"] == 3 and pausas == [1, 2]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_sendmessage_nao_repete(monkeypatch, telegram):
    post, estado = _falhando(telegram, 99)
    monkeypatch.setattr(requests, "post", post)

    def sem_sleep(_):
        raise AssertionError("sendMessage não deve dormir/retentar")

    monkeypatch.setattr(telegram_api.time, "sleep", sem_sleep)
    assert telegram_api.call("sendMessage", {"text": "x"}) is None
    assert estado["n"] == 1
