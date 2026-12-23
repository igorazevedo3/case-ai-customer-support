# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""As páginas: números que saem dos arquivos do repositório e links que existem."""

import re
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beta.evals.dataset import EXAMPLES
from stable import config
from stable.api import main, marca, paginas
from stable.api.textos_case import TEXTOS

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture
def visita(monkeypatch):
    monkeypatch.setattr(config, "BACKEND", "memory")
    monkeypatch.delenv("OPENAI_API_KEY")  # as páginas não podem depender de chave
    with TestClient(main.app, follow_redirects=False) as cliente:
        yield cliente


def notas() -> dict[str, list[str]]:
    """Linhas da tabela "Evals: Beta x Estável": métrica -> [Beta, Estável v1, Estável]."""
    linhas = re.findall(r"^\| (\w+) \| (\d+%) \| (\d+%) \| (\d+%) \|$", (RAIZ / "stable/README.md").read_text(), re.M)
    return {nome: valores for nome, *valores in linhas}


@pytest.mark.parametrize(("aceita", "destino"), [("pt-BR,pt;q=0.9", "/pt"), ("en-US", "/en"), ("", "/en")])
def test_endereco_principal_leva_a_pagina_do_case(visita, aceita, destino):
    res = visita.get("/", headers={"Accept-Language": aceita})
    assert res.status_code == 307 and res.headers["location"] == destino


@pytest.mark.parametrize("idioma", list(TEXTOS))
def test_pagina_do_case(visita, idioma):
    res = visita.get(f"/{idioma}")
    t, tela = TEXTOS[idioma], unescape(res.text)
    assert res.status_code == 200 and "script-src 'self'" in res.headers["content-security-policy"]
    for esperado in (t["destaque"], t["resultado"], t["avaliar"], t["usar"], marca.ASSINATURA, marca.SITE):
        assert esperado in tela
    turno = paginas.GRAVACAO["turnos"][-1]
    for real in (turno["cliente"], turno["proposta"]["motivo"], turno["decisao"]["motivo"]):
        assert real in tela


@pytest.mark.parametrize("idioma", list(TEXTOS))
def test_numeros_saem_da_tabela_de_evals(idioma):
    t, n = TEXTOS[idioma], notas()
    beta, primeira, atual = n["correctness"]
    apoio_beta, _, apoio = n["groundedness"]
    assert [v for v, _ in t["numeros"]][:3] == [atual, apoio, primeira]
    assert beta in t["numeros"][0][1] and apoio_beta in t["numeros"][1][1]
    assert beta in t["resultado"] and atual in t["resultado"]
    leitura = t["leitura"][1]
    assert n["tools_corretas"][0] in leitura and n["tools_corretas"][2] in leitura
    casos = len(EXAMPLES)
    erradas = round(casos * (1 - int(atual[:-1]) / 100))
    assert str(casos) in leitura and re.search(rf"\b{erradas} (ainda|still)", leitura)
    menor, maior = re.search(r"\*\*US\$ ([\d.]+)–([\d.]+)\*\*", (RAIZ / "README.md").read_text()).groups()
    decimal = (lambda x: x.replace(".", ",")) if idioma == "pt" else str
    assert t["numeros"][3][0].endswith(decimal(maior)) and decimal(menor) in t["numeros"][3][1]


def test_readmes_publicam_as_mesmas_notas():
    linhas = {"intent_correto": 0, "tools_corretas": 1, "correctness": 2, "groundedness": 3}
    for arquivo in ("README.md", "README.pt.md"):
        tabela = re.findall(r"\| (\d+%) \| (\d+%) \|$", (RAIZ / arquivo).read_text(), re.M)
        for metrica, i in linhas.items():
            beta, _, atual = notas()[metrica]
            assert tabela[i] == (beta, atual), (arquivo, metrica)


def test_os_dois_idiomas_tem_os_mesmos_textos():
    pt, en = TEXTOS["pt"], TEXTOS["en"]
    assert list(pt) == list(en) and all(pt.values()) and all(en.values())
    assert all(len(pt[k]) == len(en[k]) for k in pt if isinstance(pt[k], tuple))


def test_demo_mostra_a_gravacao_sem_chave(visita):
    tela = visita.get("/demo").text
    assert (RAIZ / paginas.GRAVACAO["origem"]).exists()
    ids = [t["id"] for t in paginas.GRAVACAO["turnos"]]
    assert re.findall(r'data-exemplo="(\w+)"', tela) == ids
    for turno in paginas.GRAVACAO["turnos"]:
        assert turno["cliente"] in tela
    assert "localStorage" not in tela and "<script>" not in tela
    # A chave digitada só é lida para montar o cabeçalho.
    script = visita.get("/static/demo.js").text
    assert re.findall(r"chave\.value.*", script) == ['chave.value.trim() },']


def _ancora(titulo: str) -> str:
    """Como o GitHub transforma um título em endereço."""
    return re.sub(r"[^\w\- ]", "", titulo.lower()).strip().replace(" ", "-")


def _confere(arquivo: str, base: Path = RAIZ) -> None:
    caminho, _, secao = arquivo.partition("#")
    destino = base / caminho
    assert destino.exists(), arquivo
    if secao:
        titulos = re.findall(r"^#+ (.+)$", destino.read_text(), re.M)
        assert secao in map(_ancora, titulos), arquivo


@pytest.mark.parametrize("idioma", list(TEXTOS))
def test_links_da_pagina_existem(visita, idioma):
    enderecos = re.findall(r'href="([^"]+)"', visita.get(f"/{idioma}").text)
    do_repo = [e.removeprefix(marca.arquivo("")) for e in enderecos if e.startswith(marca.arquivo(""))]
    assert len(do_repo) >= 5
    for arquivo in do_repo:
        _confere(arquivo)
    for e in enderecos:
        if e.startswith("/"):
            assert visita.get(e).status_code == 200, e


@pytest.mark.parametrize("arquivo", ["README.md", "README.pt.md", "docs/decisoes.md", "docs/plano.md", "stable/README.md"])
def test_links_dos_documentos_existem(arquivo):
    origem = RAIZ / arquivo
    for link in re.findall(r"\]\(([^)\s]+)\)", origem.read_text()):
        if not link.startswith("http"):
            _confere(link if not link.startswith("#") else origem.name + link, origem.parent)
