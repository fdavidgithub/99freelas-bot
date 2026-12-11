"""Paginação da listagem (scraper.fetch_open_projects) com Page falsa, sem Playwright nem rede."""
import pytest

from bot import scraper, storage
from bot import site_selectors as sel


class FakeEl:
    def __init__(self, text="", attrs=None, children=None):
        self.text, self.attrs, self.children = text, attrs or {}, children or {}

    def inner_text(self):
        return self.text

    def get_attribute(self, name):
        return self.attrs.get(name)

    def query_selector(self, selector):
        return self.children.get(selector)


def card(pid):
    link = FakeEl(f"Projeto {pid}", {"href": f"/project/x-{pid}"})
    return FakeEl(attrs={sel.PROJECT_CARD_ID_ATTR: pid}, children={
        sel.PROJECT_CARD_TITLE: link,
        sel.PROJECT_CARD_LINK: link,
        sel.PROJECT_CARD_INFO: FakeEl("Web | Pleno"),
        sel.PROJECT_CARD_DESCRIPTION: FakeEl("desc"),
    })


class FakePage:
    def __init__(self, paginas):
        self.paginas = paginas  # lista de listas de ids
        self.urls = []
        self.atual = []

    def goto(self, url, wait_until=None):
        self.urls.append(url)
        n = int(url.split("page=")[1]) if "page=" in url else 1
        self.atual = self.paginas[n - 1] if n <= len(self.paginas) else []

    def query_selector_all(self, selector):
        assert selector == sel.PROJECT_CARD
        return [card(i) for i in self.atual]


@pytest.fixture(autouse=True)
def sem_pausa(monkeypatch):
    pausas = []
    monkeypatch.setattr(scraper.time, "sleep", pausas.append)
    return pausas


def ids(projetos):
    return [p["id"] for p in projetos]


def test_le_ate_o_limite_de_paginas(sem_pausa):
    page = FakePage([["1", "2"], ["3", "4"], ["5"], ["6"]])
    assert ids(scraper.fetch_open_projects(page)) == ["1", "2", "3", "4", "5"]
    assert len(page.urls) == sel.LISTING_MAX_PAGES == 3
    assert page.urls[0] == sel.PROJECTS_LIST_URL
    assert page.urls[1].endswith("&page=2") and page.urls[2].endswith("&page=3")
    assert len(sem_pausa) == 2 and all(1 <= s <= 3 for s in sem_pausa)


def test_max_pages_explicito():
    page = FakePage([["1"], ["2"], ["3"]])
    assert ids(scraper.fetch_open_projects(page, max_pages=1)) == ["1"]
    assert len(page.urls) == 1


def test_para_em_pagina_sem_cards():
    page = FakePage([["1", "2"], []])
    assert ids(scraper.fetch_open_projects(page)) == ["1", "2"]
    assert len(page.urls) == 2


def test_para_quando_pagina_toda_ja_avaliada():
    storage.register_application("3", "t", status="failed")
    storage.register_application("4", "t", status="failed")
    page = FakePage([["1", "2"], ["3", "4"], ["5"]])
    # a página 2 é lida (e devolvida), mas a 3 não é aberta
    assert ids(scraper.fetch_open_projects(page)) == ["1", "2", "3", "4"]
    assert len(page.urls) == 2


def test_pagina_parcialmente_avaliada_continua():
    storage.register_application("1", "t", status="failed")
    page = FakePage([["1", "2"], ["3"], ["4"]])
    assert ids(scraper.fetch_open_projects(page)) == ["1", "2", "3", "4"]
    assert len(page.urls) == 3


def test_primeira_pagina_toda_avaliada_nao_abre_a_segunda():
    storage.register_application("1", "t", status="sent")
    page = FakePage([["1"], ["2"]])
    assert ids(scraper.fetch_open_projects(page)) == ["1"]
    assert len(page.urls) == 1


def test_deduplica_ids_entre_paginas():
    # projeto novo publicado entre as leituras desloca a listagem: o último da 1 repete na 2
    page = FakePage([["1", "2"], ["2", "3"], ["3", "4"]])
    assert ids(scraper.fetch_open_projects(page)) == ["1", "2", "3", "4"]


def test_falha_na_pagina_2_mantem_o_que_ja_leu():
    class Quebra(FakePage):
        def goto(self, url, wait_until=None):
            if "page=2" in url:
                raise RuntimeError("timeout")
            super().goto(url, wait_until)

    page = Quebra([["1"], ["2"]])
    assert ids(scraper.fetch_open_projects(page)) == ["1"]


def test_falha_na_pagina_1_propaga():
    class Quebra(FakePage):
        def goto(self, url, wait_until=None):
            raise RuntimeError("timeout")

    with pytest.raises(RuntimeError):
        scraper.fetch_open_projects(Quebra([["1"]]))


def test_url_inclui_banco_de_dados_e_desktop():
    assert "banco-de-dados" in sel.PROJECTS_LIST_URL
    assert "desenvolvimento-desktop" in sel.PROJECTS_LIST_URL
    assert "criacao-e-integracao-com-ia" in sel.PROJECTS_LIST_URL


def test_retry_no_button_na_pagina_2_continua_lendo():
    # caso real 802688: página 1 toda avaliada (status final), o retry_no_button está na 2
    storage.register_application("1", "t", status="sent")
    storage.register_application("2", "t", status="failed")
    storage.register_application("3", "t", status=storage.RETRY_NO_BUTTON, extra={"tentativas": 1})
    page = FakePage([["1", "2"], ["3"], ["4"]])
    assert "3" in ids(scraper.fetch_open_projects(page))
    assert len(page.urls) >= 2


def test_retry_no_button_fora_da_listagem_le_ate_o_limite():
    # projeto em espera que não aparece nas páginas: segue lendo, mas só até max_pages
    storage.register_application("1", "t", status="sent")
    storage.register_application("9", "t", status=storage.RETRY_NO_BUTTON)
    page = FakePage([["1"], ["1b"], ["1c"], ["1d"]])
    scraper.fetch_open_projects(page)
    assert len(page.urls) == sel.LISTING_MAX_PAGES
