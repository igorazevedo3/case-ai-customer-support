# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""As duas páginas: a apresentação do case e a demo. HTML simples, sem etapa de build."""

import json
from functools import lru_cache
from html import escape
from pathlib import Path

from stable.api import marca
from stable.api.textos_case import TEXTOS

PASTA = Path(__file__).parent
GRAVACAO = json.loads((PASTA / "gravacao.json").read_text(encoding="utf-8"))

# A chave fica na memória da página: só roda script nosso, e só fala com este servidor.
CABECALHOS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Content-Type-Options": "nosniff",
}


def _pagina(idioma: str, titulo: str, descricao: str, estilo: str, corpo: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{idioma}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titulo}</title>
<meta name="description" content="{escape(descricao)}">
<link rel="icon" href="{marca.LOGO}">
<link rel="stylesheet" href="{escape(marca.FONTES)}">
<link rel="stylesheet" href="/static/base.css">
<link rel="stylesheet" href="/static/{estilo}">
</head>
<body>
{corpo}
</body>
</html>"""


def _topo(destino: str, direita: str) -> str:
    return f"""<header class="topo">
  <a class="marca" href="{destino}"><img src="{marca.LOGO}" alt="{marca.EMPRESA}" width="36" height="36"><span>{marca.NOME}</span></a>
  <div>{direita}</div>
</header>"""


def _par(titulo: str, texto: str, nivel: int = 2) -> str:
    return f"<h{nivel}>{titulo}</h{nivel}><p>{texto}</p>"


def _item(endereco: str, texto: str) -> str:
    return f'<li><a href="{endereco}">{texto}</a></li>'


@lru_cache
def case(idioma: str) -> str:
    t = TEXTOS[idioma]
    fala = next(x for x in GRAVACAO["turnos"] if "proposta" in x)
    prova = "".join(
        f'<dt>{rotulo}</dt><dd lang="pt-BR">{escape(texto)}</dd>'
        for rotulo, texto in (
            (t["cliente"], fala["cliente"]),
            (t["pediu"], fala["proposta"]["motivo"]),
            (t["decidiu"], fala["decisao"]["motivo"]),
        )
    )
    numeros = "".join(f"<div><dt>{texto}</dt><dd>{valor}</dd></div>" for valor, texto in t["numeros"])
    menu = "".join(f'<a href="#{i}">{n}</a>' for i, n in zip(("resultado", "avaliar", "usar"), t["menu"]))
    outro = "en" if idioma == "pt" else "pt"
    formas = "".join(
        f'<li>{_par(titulo, texto, 3)}<a href="{destino}">{acao}</a></li>'
        for (titulo, texto, acao), destino in (
            (t["gratis"], "/demo"),
            (t["chave"], "/demo?chave=1"),
            (t["maquina"], marca.arquivo(t["guia"])),
        )
    )
    corpo = f"""<a class="pular" href="#conteudo">{t["pular"]}</a>
{_topo(f"/{idioma}", f'<nav aria-label="{t["secoes"]}">{menu}</nav><a class="idioma" href="/{outro}" hreflang="{outro}" aria-label="{t["outro"]}">{outro.upper()}</a>')}
<main id="conteudo">
<section class="faixa escura"><div class="heroi">
  <div>
    <p class="etiqueta">{t["tipo"]}</p>
    <h1>{t["titulo"]} <span>{t["destaque"]}</span></h1>
    <p class="chamada">{t["chamada"]}</p>
    <div class="acoes"><a class="botao" href="/demo?exemplo=reclamacao">{t["ver"]}</a><a class="botao vazado" href="/demo?chave=1">{t["conversar"]}</a></div>
    <p class="apoio">{t["apoio"]}</p>
  </div>
  <div class="prova"><h2>{t["prova"]}</h2><dl>{prova}</dl><p class="apoio">{t["fonte"]}</p></div>
</div></section>
<section class="faixa"><div class="par"><div>{_par(*t["problema"])}</div><div>{_par(*t["solucao"])}</div></div></section>
<section class="faixa clara" id="resultado"><div>
  <h2>{t["resultado"]}</h2>
  <dl class="numeros">{numeros}</dl>
  <div class="ressalva">{_par(*t["leitura"], 3)}<a href="{marca.arquivo("stable/README.md")}">{t["metodo"]}</a></div>
</div></section>
<section class="faixa" id="avaliar"><div>
  <h2>{t["avaliar"]}</h2>
  <div class="par cartoes">
    <div>{_par(*t["valor"], 3)}<ol>{"".join(f"<li>{p}</li>" for p in t["passos"])}</ol>
      <ul>{_item("/demo?exemplo=politica", t["politica"])}</ul>
      <a class="botao" href="/demo">{t["abrir"]}</a></div>
    <div>{_par(*t["engenharia"], 3)}<ul>{_item("/demo?exemplo=reclamacao&amp;tecnico=1", t["tecnico"])}{"".join(_item(marca.arquivo(c), n) for c, n in t["arquivos"])}</ul>
      <a class="botao contorno" href="{marca.REPOSITORIO}">{t["repositorio"]}</a></div>
  </div>
</div></section>
<section class="faixa clara" id="usar"><div><h2>{t["usar"]}</h2><ul class="formas">{formas}</ul></div></section>
</main>
<footer class="faixa escura"><div class="rodape">
  <div><p class="assinatura">{marca.ASSINATURA}</p><p>{t["papel"]}</p><p>{t["licenca"]}</p></div>
  <nav aria-label="{marca.EMPRESA}"><a href="{marca.SITE}">{t["site"]}</a><a href="{marca.LINKEDIN}">LinkedIn</a><a href="{marca.REPOSITORIO}">GitHub</a></nav>
</div></footer>"""
    lingua = "pt-BR" if idioma == "pt" else "en"
    return _pagina(lingua, f"{marca.NOME} · {marca.EMPRESA}", t["descricao"], "case.css", corpo)


@lru_cache
def demo() -> str:
    # `<` escapado: nada dentro do JSON consegue fechar a tag do script.
    gravacao = json.dumps(GRAVACAO, ensure_ascii=False).replace("<", "\\u003c")
    corpo = f"""<a class="pular" href="#conversa">Ir para a conversa</a>
{_topo("/pt", '<a href="/pt">Sobre o case</a><label class="tecnico"><input type="checkbox" id="tecnico"> Modo técnico</label>')}
<main>
  <h1>Suporte da Lojinha Pixel</h1>
  <p class="chamada">Uma IA atende o cliente, e você é o atendente que aprova. Escolha uma situação gravada ou converse ao vivo.</p>
  <div class="situacoes" role="group" aria-label="Situações gravadas">
    <button type="button" data-exemplo="pedido"><b>Onde está o meu pedido?</b><span>A IA consulta o pedido</span></button>
    <button type="button" data-exemplo="politica"><b>Como funciona o reembolso?</b><span>A IA responde com a fonte</span></button>
    <button type="button" data-exemplo="reclamacao"><b>Meu pedido atrasou</b><span>A IA pede a sua aprovação</span></button>
  </div>
  <div id="conversa" role="log" aria-label="Conversa" tabindex="-1"></div>
  <section class="ao-vivo" aria-labelledby="titulo-ao-vivo">
    <h2 id="titulo-ao-vivo">Converse ao vivo</h2>
    <details id="propria">
      <summary>Usar a minha chave da OpenAI</summary>
      <label for="chave">Chave da OpenAI</label>
      <input id="chave" type="password" placeholder="sk-…" autocomplete="off" spellcheck="false" data-1p-ignore data-lpignore="true" aria-describedby="aviso-chave">
      <p id="aviso-chave" class="nota">A chave some ao recarregar a página e não é gravada. Uma mensagem típica custa menos de US$ 0,001, na sua conta. <a href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer">Crie uma chave</a> só para o teste, com validade e limite de gasto, e revogue no fim.</p>
    </details>
    <form id="form">
      <label for="mensagem">Mensagem do cliente</label>
      <textarea id="mensagem" rows="2" maxlength="4000" placeholder="Pergunte sobre um pedido (1001 a 1005), troca, reembolso, pagamento ou garantia" aria-describedby="aviso-mensagem"></textarea>
      <div class="acoes"><button class="botao" id="enviar">Enviar</button><button type="button" class="simples" id="nova" hidden>Nova conversa</button></div>
      <p id="aviso-mensagem" class="nota">A mensagem vai para a OpenAI. Não escreva dados pessoais. A conversa é apagada depois de 24 horas. Outros visitantes não a veem, mas quem hospeda a demo tem acesso ao banco.</p>
    </form>
  </section>
</main>
<footer><p>{marca.ASSINATURA}. Loja, pedidos e políticas são fictícios.</p></footer>
<script type="application/json" id="gravacao">{gravacao}</script>
<script src="/static/demo.js"></script>"""
    titulo = f"Demo · {marca.NOME} · {marca.EMPRESA}"
    return _pagina("pt-BR", titulo, TEXTOS["pt"]["descricao"], "demo.css", corpo)
