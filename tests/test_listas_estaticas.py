"""Os catálogos (ferramentas, guias, blog) chegam ao buscador já com os links.

Os cartões são escritos no HTML por scripts/listas_estaticas.py a partir do
registry. Se alguém muda o registry e esquece de rodar o script, a lista do
HTML fica velha: este teste reprova e diz o comando.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import listas_estaticas as listas  # noqa: E402


class ListasEstaticasTests(unittest.TestCase):
    def test_html_igual_ao_registry(self) -> None:
        resultado = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "listas_estaticas.py"), "--conferir"],
            capture_output=True, text=True,
        )
        self.assertEqual(0, resultado.returncode, resultado.stdout + resultado.stderr)

    def test_cada_peca_do_catalogo_tem_link_no_html(self) -> None:
        conteudo = listas.ler_registro()
        for pagina in listas.PAGINAS:
            texto = (ROOT / pagina).read_text(encoding="utf-8")
            tipos = listas.MOUNT.search(texto).group(2).split()
            for entrada in listas.entradas(conteudo, tipos):
                with self.subTest(pagina=pagina, peca=entrada["id"]):
                    self.assertIn(f'href="{entrada["url"]}"', texto)

    def test_texto_com_caractere_especial_sai_escapado(self) -> None:
        html = listas.cartao({
            "type": "guide", "url": "/x/", "title": 'A & "B" <c>',
            "description": "d", "tag": "Guia de teste",
        })
        self.assertIn("A &amp; &quot;B&quot; &lt;c&gt;", html)
        self.assertIn('<span class="catalog-kind">Guia de teste</span>', html)

    def test_artigos_do_mais_recente_para_o_mais_antigo(self) -> None:
        conteudo = [
            {"id": "a", "type": "article", "publishedAt": "2026-01-01"},
            {"id": "b", "type": "article", "publishedAt": "2026-03-01"},
            {"id": "c", "type": "article", "publishedAt": "2026-01-01"},
        ]
        self.assertEqual(["b", "a", "c"], [e["id"] for e in listas.entradas(conteudo, ["article"])])


if __name__ == "__main__":
    unittest.main()
