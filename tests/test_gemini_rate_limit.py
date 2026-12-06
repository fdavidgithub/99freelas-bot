"""Limite de requisições por minuto do Gemini (ai_writer._gemini_*)."""
import pytest

from bot import ai_writer


class Relogio:
    def __init__(self):
        self.t = 1000.0
        self.dormidas = []

    def agora(self):
        return self.t

    def dormir(self, s):
        self.dormidas.append(s)
        self.t += s


@pytest.fixture(autouse=True)
def _limpa(monkeypatch):
    monkeypatch.setattr(ai_writer, "_gemini_chamadas", [])
    monkeypatch.setenv("GEMINI_RPM", "3")


def test_ate_o_limite_nao_espera():
    r = Relogio()
    for _ in range(3):
        ai_writer._gemini_aguardar_vaga(r.agora, r.dormir)
    assert r.dormidas == []


def test_passou_do_limite_espera_a_janela_abrir():
    r = Relogio()
    for _ in range(3):
        ai_writer._gemini_aguardar_vaga(r.agora, r.dormir)
        r.t += 10  # chamadas em t=1000, 1010, 1020
    ai_writer._gemini_aguardar_vaga(r.agora, r.dormir)  # t=1030
    # a 1ª sai da janela em t=1060 -> espera ~30s
    assert len(r.dormidas) == 1 and 30 <= r.dormidas[0] <= 31


def test_janela_ja_passou_nao_espera():
    r = Relogio()
    for _ in range(3):
        ai_writer._gemini_aguardar_vaga(r.agora, r.dormir)
    r.t += 61
    ai_writer._gemini_aguardar_vaga(r.agora, r.dormir)
    assert r.dormidas == []


@pytest.mark.parametrize(
    "erro, esperado",
    [
        ("429 RESOURCE_EXHAUSTED {'retryDelay': '37s'}", 38),
        ("429 Please retry in 12.5s.", 13.5),
        ("429 RESOURCE_EXHAUSTED sem tempo", 60),
        ("429 RESOURCE_EXHAUSTED {'retryDelay': '600s'}", 65),  # nunca mais que ~1 janela
        ("429 quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier", None),
    ],
)
def test_espera_depois_de_429(erro, esperado):
    assert ai_writer._gemini_espera_429(Exception(erro)) == esperado


def test_cota_diaria_usa_o_retry_delay_do_erro(monkeypatch):
    monkeypatch.setattr(ai_writer.time, "monotonic", lambda: 0.0)
    ai_writer._gemini_marcar_cota_diaria(Exception("PerDay ... 'retryDelay': '26971s'"))
    assert ai_writer._gemini_cota_diaria_ate == 26971 + 60
    ai_writer._gemini_marcar_cota_diaria(Exception("PerDay sem tempo"))
    assert ai_writer._gemini_cota_diaria_ate == 3600
    monkeypatch.setattr(ai_writer, "_gemini_cota_diaria_ate", 0.0)
