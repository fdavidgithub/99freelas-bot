"""Sugestão de valor/prazo pela IA no modo manual (proposal.sugerir_valor, 2026-12-05)."""
from bot import ai_writer
from bot import proposal as proposal_mod
from bot.sources.freelas99 import views
from tests.conftest import project_99

CONFIG = {"proposal": {"valor_modo": "manual", "texto_modo": "fixo", "texto": "Olá! Posso ajudar com {titulo}."}}
DESC = "Preciso de uma landing page simples para minha loja."


def test_sugestao_aparece_mas_nao_vira_oferta(monkeypatch):
    monkeypatch.setattr(ai_writer, "suggest_price_and_deadline", lambda *a, **k: (487.0, 5))
    p = proposal_mod.build_proposal(project_99(), CONFIG, full_description=DESC)
    assert p["oferta"] is None and p["prazo_dias"] is None  # continua esperando o reply
    assert (p["sugestao_oferta"], p["sugestao_prazo"]) == (480.0, 5)
    texto = views.approval_text(project_99(), p)
    assert "Sugestão da IA:</b> R$ 480,00 em 5 dias" in texto
    assert "<code>480 5</code>" in texto


def test_sugestao_respeita_media_e_minimo(monkeypatch):
    monkeypatch.setattr(ai_writer, "suggest_price_and_deadline", lambda *a, **k: (900.0, 10))
    p = proposal_mod.build_proposal(project_99(), CONFIG, lowest_bid=640.0, full_description=DESC, media_prazo=10)
    assert p["sugestao_oferta"] == 600.0 and p["sugestao_prazo"] == 8
    monkeypatch.setattr(ai_writer, "suggest_price_and_deadline", lambda *a, **k: (40.0, 2))
    p = proposal_mod.build_proposal(project_99(), CONFIG, full_description=DESC)
    assert p["sugestao_oferta"] == proposal_mod.OFERTA_MINIMA


def test_ia_falhou_sem_sugestao(monkeypatch):
    monkeypatch.setattr(ai_writer, "suggest_price_and_deadline", lambda *a, **k: None)
    p = proposal_mod.build_proposal(project_99(), CONFIG, full_description=DESC)
    assert "sugestao_oferta" not in p
    assert "<code>1200 10</code>" in views.approval_text(project_99(), p)


def test_desligada_nao_chama_ia(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ai_writer, "suggest_price_and_deadline", lambda *a, **k: chamadas.append(1))
    cfg = {"proposal": dict(CONFIG["proposal"], sugerir_valor=False)}
    proposal_mod.build_proposal(project_99(), cfg, full_description=DESC)
    assert chamadas == []
