"""
Triagem por autonomia (pedido do usuário, 2026-12-06): as conexões são poucas, então só vale
gastar nas que um agente de IA de código entrega sozinho. A IA estima `autonomia` (0-100) na
MESMA chamada da triagem (ai_writer.classify_project); abaixo de `triagem_autonomia.minimo` a
varredura ignora o projeto. Link colado não passa pela triagem.
"""
import pytest

from bot import ai_writer, connections, scraper, storage, submitter
from bot import site_selectors as sel
from tests.conftest import project_99
from tests.test_anuncio_freelancer import PID, FakePage
from tests.test_approval_rendering import proposal_99

PROPOSTA_CFG = {"ia_provider": "gemini", "ia_model": "x"}
ATIVA = {"proposal": PROPOSTA_CFG, "triagem_autonomia": {"ativo": True, "minimo": 60}}
DESC = "Preciso de uma landing page simples para divulgar meu curso."


@pytest.fixture
def ia(monkeypatch):
    estado = {"resposta": None, "chamadas": 0}

    def classifica(project, full_description, config):
        estado["chamadas"] += 1
        return estado["resposta"]

    monkeypatch.setattr(ai_writer, "classify_project", classifica)
    return estado


# --- parse da resposta da IA ----------------------------------------------------------------


@pytest.mark.parametrize("raw, esperado", [
    ('{"tipo": "pedido", "programacao": true, "autonomia": 85, "motivo_autonomia": "landing estática"}',
     {"anuncio": False, "programacao": True, "autonomia": 85, "motivo_autonomia": "landing estática"}),
    ('```json\n{"tipo": "pedido", "programacao": true, "autonomia": 40.0, "motivo_autonomia": "app em loja"}\n```',
     {"anuncio": False, "programacao": True, "autonomia": 40, "motivo_autonomia": "app em loja"}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": 0}',
     {"anuncio": False, "programacao": True, "autonomia": 0, "motivo_autonomia": ""}),
    # ausente / inválida: o resto da triagem vale, só não há autonomia
    ('{"tipo": "pedido", "programacao": true}', {"anuncio": False, "programacao": True}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": 150}', {"anuncio": False, "programacao": True}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": -1}', {"anuncio": False, "programacao": True}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": "alta"}', {"anuncio": False, "programacao": True}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": true}', {"anuncio": False, "programacao": True}),
    ('{"tipo": "pedido", "programacao": true, "autonomia": null}', {"anuncio": False, "programacao": True}),
])
def test_classify_project_le_autonomia(monkeypatch, raw, esperado):
    monkeypatch.setitem(ai_writer._PROVIDERS, "gemini", (lambda *a, **k: raw, "x"))
    assert ai_writer.classify_project(project_99(), "desc", {"proposal": PROPOSTA_CFG}) == esperado


# --- barrar abaixo do mínimo -----------------------------------------------------------------


def test_abaixo_do_minimo_barra(ia):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 35, "motivo_autonomia": "app em loja"}
    motivo = submitter._triagem(project_99(), DESC, ATIVA)
    assert motivo.startswith(submitter.BAIXA_AUTONOMIA) and "35%" in motivo and "app em loja" in motivo


def test_no_minimo_ou_acima_passa_e_guarda(ia):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 60, "motivo_autonomia": "script simples"}
    projeto = project_99()
    assert submitter._triagem(projeto, DESC, ATIVA) is None
    assert projeto["autonomia"] == 60 and projeto["motivo_autonomia"] == "script simples"


def test_minimo_padrao_e_60(ia):
    config = {"proposal": PROPOSTA_CFG, "triagem_autonomia": {"ativo": True}}
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 59}
    assert submitter._triagem(project_99(), DESC, config).startswith(submitter.BAIXA_AUTONOMIA)
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 60}
    assert submitter._triagem(project_99(), DESC, config) is None


def test_roda_a_ia_mesmo_sem_usar_ia_nos_outros(ia):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 10}
    assert submitter._triagem(project_99(), DESC, ATIVA) is not None and ia["chamadas"] == 1


def test_uma_chamada_so(ia):
    config = {**ATIVA, "anuncios_de_freelancer": {"usar_ia": True}, "fora_da_area": {"usar_ia": True}}
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 90}
    assert submitter._triagem(project_99(), DESC, config) is None and ia["chamadas"] == 1


@pytest.mark.parametrize("resposta", [
    None,  # IA fora do ar
    {"anuncio": False, "programacao": True},  # sem autonomia
])
def test_falha_ou_sem_autonomia_segue(ia, resposta):
    ia["resposta"] = resposta
    projeto = project_99()
    assert submitter._triagem(projeto, DESC, ATIVA) is None
    assert "autonomia" not in projeto


@pytest.mark.parametrize("config", [
    {"proposal": PROPOSTA_CFG, "triagem_autonomia": {"ativo": False, "minimo": 60}},
    {"proposal": PROPOSTA_CFG},
])
def test_desligada_nao_barra_nem_chama_ia(ia, config):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 5}
    assert submitter._triagem(project_99(), DESC, config) is None
    assert ia["chamadas"] == 0


def test_ativo_false_com_outra_ia_ligada_ignora_autonomia(ia):
    config = {"proposal": PROPOSTA_CFG, "fora_da_area": {"usar_ia": True}, "triagem_autonomia": {"ativo": False}}
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 5, "motivo_autonomia": "x"}
    projeto = project_99()
    assert submitter._triagem(projeto, DESC, config) is None
    assert "autonomia" not in projeto


# --- varredura x link colado -----------------------------------------------------------------


def test_prepare_proposal_da_varredura_barra(ia):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 20, "motivo_autonomia": "plataforma grande"}
    proposal, motivo = submitter.prepare_proposal(FakePage(DESC), project_99(), ATIVA, check_exclude=True)
    assert proposal is None and motivo.startswith(submitter.BAIXA_AUTONOMIA)


def test_link_colado_nao_passa_pela_triagem(ia):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 20}
    try:
        _, motivo = submitter.prepare_proposal(FakePage(DESC), project_99(), ATIVA, check_exclude=False)
    except pytest.fail.Exception:  # chegou no clique de "Enviar proposta" = passou direto pela triagem
        motivo = ""
    assert ia["chamadas"] == 0 and not motivo.startswith(submitter.BAIXA_AUTONOMIA)


def test_varredura_registra_como_ignorado(api, telegram, monkeypatch):
    monkeypatch.setattr(connections, "refresh", lambda page: None)
    monkeypatch.setattr(scraper, "fetch_open_projects", lambda page: [project_99()])
    api.patch_submitter("prepare_proposal", lambda *a, **k: (None, f"{submitter.BAIXA_AUTONOMIA}: 20%"))
    api.run_cycle({"proposal": PROPOSTA_CFG})
    assert storage.get_application(PID)["status"] == "skipped_duplicate"
    assert not any("aprovar" in p["text"] for p in telegram.of("sendMessage"))


# --- mensagem de aprovação -------------------------------------------------------------------


def test_linha_na_mensagem_de_aprovacao(api):
    text, _ = api.render_approval(
        project_99(), proposal_99(autonomia=85, motivo_autonomia="landing <estática> & clara")
    )
    assert "🤖 <b>Entrega autônoma:</b> 85% — landing &lt;estática&gt; &amp; clara" in text


def test_sem_autonomia_a_mensagem_fica_igual(api):
    text, _ = api.render_approval(project_99(), proposal_99())
    assert "Entrega autônoma" not in text


# --- botão de propor ANTES da IA (projeto 803231, 2026-12-06) --------------------------------


@pytest.mark.parametrize("marcador, trecho", [
    (sel.PROPOSAL_PREMIUM_REQUIRED_MARKER, "Premium"),
    (sel.PROJECT_CLOSED_MARKER, "fechado"),
    (None, "não encontrado"),
])
def test_sem_botao_nao_chama_a_ia(ia, marcador, trecho):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 90}
    presentes = (marcador,) if marcador else ()
    proposal, motivo = submitter.prepare_proposal(FakePage(DESC, presentes), project_99(), ATIVA, check_exclude=True)
    assert proposal is None and trecho in motivo
    assert ia["chamadas"] == 0


def test_fechado_tem_prioridade_sobre_premium(ia):
    page = FakePage(DESC, (sel.PROJECT_CLOSED_MARKER, sel.PROPOSAL_PREMIUM_REQUIRED_MARKER))
    _, motivo = submitter.prepare_proposal(page, project_99(), ATIVA, check_exclude=True)
    assert "fechado" in motivo and ia["chamadas"] == 0


def test_com_botao_chama_a_ia_uma_vez_e_loga(ia, caplog):
    ia["resposta"] = {"anuncio": False, "programacao": True, "autonomia": 20, "motivo_autonomia": "plataforma grande"}
    with caplog.at_level("INFO"):
        _, motivo = submitter.prepare_proposal(FakePage(DESC), project_99(), ATIVA, check_exclude=True)
    assert motivo.startswith(submitter.BAIXA_AUTONOMIA) and ia["chamadas"] == 1
    assert any("autonomia 20% — plataforma grande" in r.getMessage() for r in caplog.records)


def test_pre_check_do_botao_usa_a_mesma_espera_do_clique(ia):
    esperas = []

    class Page(FakePage):
        def wait_for_selector(self, selector, **k):
            esperas.append(k.get("timeout"))
            return super().wait_for_selector(selector, **k)

    submitter.prepare_proposal(Page(DESC, ()), project_99(), ATIVA, check_exclude=True)
    assert esperas == [submitter.PROPOSAL_BUTTON_TIMEOUT_MS] == [8000]


def test_sem_botao_salva_html_e_guarda_so_os_20_mais_recentes(ia, tmp_path):
    class Page(FakePage):
        def content(self):
            return "<html>sem botão</html>"

    for _ in range(23):
        submitter.prepare_proposal(Page(DESC, ()), project_99(), ATIVA, check_exclude=True)
    arquivos = list((tmp_path / "freelas99_debug").glob("*.html"))
    assert 1 <= len(arquivos) <= submitter.DEBUG_MAX_ARQUIVOS


# --- recusa da IA por filtro de conteúdo (2026-12-07, projeto 803098: driver/cheat) -----------


def test_recusa_da_ia_barra_na_triagem(ia):
    ia["resposta"] = {"recusado_pela_ia": True}
    assert submitter._triagem(project_99(), DESC, ATIVA) == submitter.RECUSADO_PELA_IA


def test_recusa_da_ia_na_varredura_nao_gera_texto(ia, monkeypatch):
    ia["resposta"] = {"recusado_pela_ia": True}

    def nao_deve(*a, **k):
        raise AssertionError("não deveria gerar texto de projeto recusado")

    monkeypatch.setattr(ai_writer, "generate_proposal_text", nao_deve)
    proposal, motivo = submitter.prepare_proposal(FakePage(DESC), project_99(), ATIVA, check_exclude=True)
    assert proposal is None and motivo == submitter.RECUSADO_PELA_IA


def test_ia_vazia_por_outro_motivo_segue_normal(ia):
    ia["resposta"] = None  # classify_project devolve None em vazio comum
    assert submitter._triagem(project_99(), DESC, ATIVA) is None


def test_link_colado_nao_barra_por_recusa(ia):
    ia["resposta"] = {"recusado_pela_ia": True}
    try:
        _, motivo = submitter.prepare_proposal(FakePage(DESC), project_99(), ATIVA, check_exclude=False)
    except pytest.fail.Exception:
        motivo = ""
    assert ia["chamadas"] == 0 and motivo != submitter.RECUSADO_PELA_IA
