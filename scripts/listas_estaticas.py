#!/usr/bin/env python3
"""Escreve no HTML os cartões dos catálogos (ferramentas, guias, blog).

Por quê: sem isto, /blog/, /guias/ e /ferramentas/ chegam ao buscador sem
nenhum link para as peças, porque js/catalog.js monta a lista só no navegador.
Artigo sem link interno no HTML é descoberto tarde e pesa menos na busca, e o
conteúdo essencial deve funcionar sem JavaScript (AGENTS.md).

Fonte única: o array CONTENT de js/content-registry.js. Os cartões saem com a
mesma marcação, ordem e textos que js/catalog.js produz; o script do catálogo
reaproveita os cartões que encontra e só liga os filtros.

Uso:
  python3 scripts/listas_estaticas.py             reescreve as páginas
  python3 scripts/listas_estaticas.py --conferir  só confere (sai 1 se divergir)
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "js" / "content-registry.js"
PAGINAS = ["ferramentas/index.html", "guias/index.html", "blog/index.html"]

# Mesmos rótulos e ações de js/catalog.js (TYPE_META).
TYPE_META = {
    "tool": {"label": "Simulador", "cta": "Abrir ferramenta"},
    "protocolo": {"label": "Protocolo", "cta": "Começar protocolo"},
    "guide": {"label": "Guia", "cta": "Ler o guia"},
    "article": {"label": "Artigo", "cta": "Ler artigo"},
}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

MOUNT = re.compile(
    r'(<div class="catalog-grid" data-catalog-types="([^"]*)">)(.*?)(</div>)', re.S
)


def ler_registro() -> list[dict]:
    texto = REGISTRY.read_text(encoding="utf-8")
    inicio = texto.index("const CONTENT = [") + len("const CONTENT = ")
    fim = texto.rindex("];") + 1
    return json.loads(texto[inicio:fim])


def meta(tipo: str) -> dict:
    return TYPE_META.get(tipo, TYPE_META["guide"])


def monograma(e: dict) -> str:
    if e.get("mark"):
        return e["mark"][:2].upper()
    return "".join(p[0] for p in e["title"].split()[:2]).upper()


def data_pt(iso: str) -> str:
    try:
        ano, mes, dia = (int(x) for x in str(iso or "").split("-"))
        return f"{dia} de {MESES[mes - 1]} de {ano}"
    except (ValueError, IndexError):
        return ""


def esforco(e: dict) -> str:
    texto = e.get("effort") or e.get("readingTime") or ""
    if e["type"] != "article":
        return texto
    data = data_pt(e.get("publishedAt"))
    return f"{data} · {texto}" if data and texto else data or texto


def rotulo(e: dict) -> str:
    label = meta(e["type"])["label"]
    tag = e.get("tag")
    if not tag:
        return label
    return tag if tag.lower().startswith(label.lower()) else f"{label} · {tag}"


def cartao(e: dict) -> str:
    q = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    tom = "is-green" if e.get("tone") == "green" else "is-blue"
    return (
        f'<a class="catalog-card" href="{q(e["url"])}" data-type="{q(e["type"])}"'
        f' data-situations="{q(" ".join(e.get("sit") or []))}">'
        f'<span class="catalog-card-top"><span class="catalog-mark tnum {tom}" aria-hidden="true">{q(monograma(e))}</span>'
        f'<span class="catalog-kind">{q(rotulo(e))}</span></span>'
        f'<h3 class="catalog-card-title">{q(e["title"])}</h3>'
        f'<p class="catalog-card-desc">{q(e["description"])}</p>'
        f'<span class="catalog-card-foot"><span class="catalog-effort">{q(esforco(e))}</span>'
        f'<span class="catalog-cta">{q(meta(e["type"])["cta"])} <span aria-hidden="true">→</span></span></span>'
        "</a>"
    )


def entradas(conteudo: list[dict], tipos: list[str]) -> list[dict]:
    lista = [e for e in conteudo if e["type"] in tipos]
    if tipos == ["article"]:
        # Mais recente primeiro; empate mantém a ordem do registro (como no JS).
        lista = sorted(lista, key=lambda e: str(e.get("publishedAt") or ""), reverse=True)
    return lista


def renderizar(pagina: str, conteudo: list[dict]) -> str:
    texto = (ROOT / pagina).read_text(encoding="utf-8")

    def troca(m: re.Match) -> str:
        abre, tipos = m.group(1), m.group(2).split()
        # Indentação do <div> de montagem, para os cartões ficarem um nível abaixo.
        linha = texto[: m.start()].rsplit("\n", 1)[-1]
        recuo = linha[: len(linha) - len(linha.lstrip())]
        corpo = "".join(f"\n{recuo}  {cartao(e)}" for e in entradas(conteudo, tipos))
        return f"{abre}{corpo}\n{recuo}{m.group(4)}"

    novo, n = MOUNT.subn(troca, texto, count=1)
    if n != 1:
        raise SystemExit(f"{pagina}: catálogo (data-catalog-types) não encontrado")
    return novo


def main() -> int:
    conferir = "--conferir" in sys.argv[1:]
    conteudo = ler_registro()
    divergentes = []
    for pagina in PAGINAS:
        atual = (ROOT / pagina).read_text(encoding="utf-8")
        novo = renderizar(pagina, conteudo)
        if novo != atual:
            divergentes.append(pagina)
            if not conferir:
                (ROOT / pagina).write_text(novo, encoding="utf-8")
    if conferir and divergentes:
        print("Catálogo no HTML diferente do registry: " + ", ".join(divergentes))
        print("Rode: python3 scripts/listas_estaticas.py")
        return 1
    print(("Conferido" if conferir else "Atualizado") + f": {len(PAGINAS)} páginas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
