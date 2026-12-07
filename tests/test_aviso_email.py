"""Aviso por e-mail até 31/12 nas páginas do Mapa do seu Teto: o bloco no HTML, o JS de captura
(produtos/aviso.js), a CSP que libera o fetch ao Worker e a seção da Privacidade.

Os testes conferem estrutura, privacidade e erro já ocorrido (e-mail que vai ao Pixel, caixa
marcada de fábrica, host liberado em página que não precisa). Não fixam a prosa além do que a
especificação do aviso fechou.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from security_check import PAGINAS_COM_AVISO, SALES_PAGE_CSP, SALES_PAGE_CSP_COM_AVISO, check_html  # noqa: E402

PAGINAS = ("mapa-do-seu-teto", "mapa-do-seu-teto-video", "mapa-do-seu-teto-vsl", "mapa-do-seu-teto-historia")
WORKER = "https://relatorio.dlt.academy"


def pagina(slug: str) -> str:
    return (RAIZ / "produtos" / slug / "index.html").read_text(encoding="utf-8")


def blocos(html: str) -> list[str]:
    return re.findall(r'<section class="sp-aviso".*?</section>', html, re.S)


class BlocoNaPaginaTests(unittest.TestCase):
    def test_bloco_na_pagina_depois_da_oferta_e_antes_do_rodape(self) -> None:
        # A híbrida (vídeo + detalhes) tem um só bloco, logo depois das objeções; a -vsl e a de texto
        # mantêm dois (um depois da oferta, outro como último conteúdo antes de fechar o main).
        esperado = {"mapa-do-seu-teto": 2, "mapa-do-seu-teto-video": 1, "mapa-do-seu-teto-vsl": 2, "mapa-do-seu-teto-historia": 2}
        for slug in PAGINAS:
            with self.subTest(pagina=slug):
                html = pagina(slug)
                achados = blocos(html)
                self.assertEqual(esperado[slug], len(achados))
                primeiro = html.index('<section class="sp-aviso"')
                segundo = html.rindex('<section class="sp-aviso"')
                oferta = html.index("data-oferta")
                self.assertLess(oferta, primeiro, "o bloco vem depois da oferta, nunca acima do vídeo")
                self.assertLess(html.index("<h1"), primeiro)
                self.assertLess(segundo, html.index("</main>"))
                self.assertLess(html.index("</main>"), html.index("<footer>"))
                if esperado[slug] == 2:
                    # O segundo é o último conteúdo da página, logo antes de fechar o main.
                    self.assertRegex(html[segundo:], r"(?s)^<section class=\"sp-aviso\".*?</section>\s*</main>")
                else:
                    self.assertEqual(primeiro, segundo)

    def test_campos_consentimento_e_isca(self) -> None:
        for slug in PAGINAS:
            for n, bloco in enumerate(blocos(pagina(slug)), 1):
                with self.subTest(pagina=slug, bloco=n):
                    self.assertIn("Prefere decidir com calma?", bloco)
                    self.assertIn("Quero o aviso", bloco)
                    # Só o e-mail: nada de nome, CPF nem telefone.
                    nomes = re.findall(r'<input[^>]*\bname="([^"]+)"', bloco)
                    self.assertEqual(["email", "website", "consentimento"], nomes)
                    # A caixa vem desmarcada e é obrigatória.
                    caixa = re.search(r'<input type="checkbox"[^>]*>', bloco).group(0)
                    self.assertNotIn("checked", caixa)
                    self.assertIn("required", caixa)
                    self.assertIn("Aceito receber esses e-mails da DLT Academy sobre o Mapa do seu Teto (no máximo cinco, até 31/12), como descrito na", bloco)
                    self.assertIn('href="/privacidade/"', bloco)
                    # O campo-isca está escondido de quem lê a tela e de leitor de tela.
                    self.assertRegex(bloco, r'class="sp-aviso-isca" aria-hidden="true"')
                    self.assertIn('tabindex="-1"', bloco)
                    self.assertIn("O primeiro e-mail já está a caminho (olhe também o spam e as promoções).", bloco)
                    # Sem JavaScript o bloco fica escondido: o aviso não é conteúdo essencial.
                    self.assertRegex(bloco, r"data-aviso hidden>")

    def test_sem_travessao_nem_exclamacao_no_bloco(self) -> None:
        for slug in PAGINAS:
            for bloco in blocos(pagina(slug)):
                with self.subTest(pagina=slug):
                    texto = re.sub(r"<[^>]+>", " ", bloco)
                    self.assertNotIn("—", texto)
                    self.assertNotIn("!", texto)

    def test_ids_unicos_e_script_carregado(self) -> None:
        for slug in PAGINAS:
            with self.subTest(pagina=slug):
                html = pagina(slug)
                ids = re.findall(r'\bid="([^"]+)"', html)
                self.assertEqual(len(ids), len(set(ids)), "ids repetidos")
                self.assertIn('<script src="/produtos/aviso.js?v=20261130b" defer></script>', html)
                self.assertLess(html.index("/produtos/aviso.js"), html.index("</body>"))

    def test_csp_libera_o_worker_so_nas_tres_paginas_do_mapa(self) -> None:
        for slug in PAGINAS:
            with self.subTest(pagina=slug):
                csp = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', pagina(slug)).group(1)
                self.assertIn("connect-src 'self' " + WORKER + " https://www.facebook.com https://connect.facebook.net;", csp)
                self.assertNotIn("unsafe-inline", csp)
        # As outras páginas de oferta continuam sem o host do Worker.
        for outra in (RAIZ / "produtos").glob("*/index.html"):
            if outra.parent.name in PAGINAS:
                continue
            with self.subTest(pagina=outra.parent.name):
                self.assertNotIn(WORKER, outra.read_text(encoding="utf-8").split("</head>")[0])

    def test_checker_aceita_o_host_do_worker_so_nas_paginas_do_mapa(self) -> None:
        self.assertEqual({"mapa-do-seu-teto", "mapa-do-seu-teto-video", "mapa-do-seu-teto-vsl", "mapa-do-seu-teto-historia"}, set(PAGINAS_COM_AVISO))
        csp = "; ".join(f"{k} {v}" for k, v in SALES_PAGE_CSP_COM_AVISO.items())
        cabeca = f'<meta http-equiv="Content-Security-Policy" content="{csp}"><meta name="referrer" content="no-referrer">'
        html = f"<!doctype html><html><head>{cabeca}</head><body><p>x</p></body></html>"
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            for slug in ("mapa-do-seu-teto", "decisao-fria"):
                pasta = raiz / "produtos" / slug
                pasta.mkdir(parents=True)
                (pasta / "index.html").write_text(html, encoding="utf-8")
            self.assertEqual([], check_html(raiz / "produtos" / "mapa-do-seu-teto" / "index.html", root=raiz))
            erros = check_html(raiz / "produtos" / "decisao-fria" / "index.html", root=raiz)
            self.assertTrue(erros and "CSP incompleta" in erros[0], erros)
        # E a política sem o host continua valendo para as demais ofertas.
        self.assertNotIn(WORKER, SALES_PAGE_CSP["connect-src"])


class PrivacidadeTests(unittest.TestCase):
    def test_secao_do_aviso_cobre_o_que_a_especificacao_pede(self) -> None:
        html = (RAIZ / "privacidade" / "index.html").read_text(encoding="utf-8")
        achado = re.search(r'<section class="page-section" aria-labelledby="aviso-por-email">(.*?)</section>', html, re.S)
        self.assertTrue(achado, "seção do aviso por e-mail")
        secao = achado.group(1)
        self.assertEqual(1, html.count('id="aviso-por-email"'))
        for trecho in ("Aviso por e-mail (O Mapa do seu Teto)", "no máximo cinco e-mails", "31/12/2026", "consentimento (LGPD, art. 7º, I)",
                       "só o e-mail, a data e a hora do aceite e a origem da visita", "15/01/2027", "fora do Brasil (LGPD, art. 33)",
                       "contato@dlt.academy", "sem o seu e-mail"):
            with self.subTest(trecho=trecho):
                self.assertIn(trecho, secao)
        self.assertNotIn("—", secao)
        self.assertNotIn("!", secao)


JS = RAIZ / "produtos" / "aviso.js"

# Roda aviso.js com um DOM mínimo e um fetch simulado. `cenario` descreve o Pixel, a resposta do
# Worker e o que a pessoa preencheu; o resultado volta em JSON.
RODAR = r"""
const fs = require("node:fs");
const codigo = fs.readFileSync(%(js)s, "utf8");
const cenario = %(cenario)s;

function elemento(extra = {}) {
  const ouvintes = {};
  return Object.assign({
    value: "", checked: false, hidden: false, disabled: false, textContent: "",
    addEventListener(ev, fn) { (ouvintes[ev] ||= []).push(fn); },
    dispatch(ev, obj = {}) { return Promise.all((ouvintes[ev] || []).map((fn) => fn(obj))); },
  }, extra);
}
function bloco() {
  const email = elemento({ value: cenario.email });
  const caixa = elemento({ checked: cenario.caixa });
  const isca = elemento({ value: cenario.isca || "" });
  const botao = elemento();
  const msg = elemento();
  const ok = elemento({ hidden: true });
  const form = elemento({
    querySelector(sel) {
      return ({ 'input[name="email"]': email, 'input[name="consentimento"]': caixa, 'input[name="website"]': isca, button: botao })[sel] || null;
    },
  });
  const el = elemento({
    hidden: true,
    querySelector(sel) {
      return ({ "[data-aviso-form]": form, "[data-aviso-msg]": msg, "[data-aviso-ok]": ok })[sel] || null;
    },
  });
  return { el, form, email, caixa, botao, msg, ok };
}
const blocos = [bloco(), bloco()];
const chamadas = [];
const pixel = [];
global.window = { location: { search: cenario.consulta || "", pathname: "/produtos/mapa-do-seu-teto-video/" } };
if (typeof cenario.agoraMs === "number") Date.now = () => cenario.agoraMs;
if (cenario.pixel) window.fbq = (...a) => pixel.push(a);
global.document = { querySelectorAll: (sel) => (sel === "[data-aviso]" ? blocos.map((b) => b.el) : []) };
global.fetch = (url, init) => {
  chamadas.push({ url, init });
  if (cenario.rede === "cai") return Promise.reject(new Error("rede"));
  return Promise.resolve({ ok: cenario.status === 200, status: cenario.status, json: () => Promise.resolve(cenario.resposta) });
};
const inicial = blocos.map((b) => b.el.hidden);
eval(codigo);
(async () => {
  const antes = blocos.map((b) => b.el.hidden);
  let prevenido = 0;
  const envio = blocos[0].form.dispatch("submit", { preventDefault() { prevenido += 1; } });
  // Segundo clique enquanto o primeiro envio corre: não pode duplicar.
  const segundo = blocos[0].form.dispatch("submit", { preventDefault() { prevenido += 1; } });
  await Promise.all([envio, segundo]);
  await new Promise((r) => setTimeout(r, 20));
  console.log(JSON.stringify({
    inicial,
    antes,
    prevenido,
    chamadas: chamadas.map((c) => ({ url: c.url, init: { ...c.init, body: c.init.body ? JSON.parse(c.init.body) : null } })),
    pixel,
    msg: blocos[0].msg.textContent,
    formEscondido: blocos.map((b) => b.form.hidden),
    okVisivel: blocos.map((b) => !b.ok.hidden),
    emailNoCampo: blocos[0].email.value,
    botaoDesativado: blocos[0].botao.disabled,
  }));
})();
"""


def rodar(**cenario: object) -> dict:
    base = {"email": "pessoa@exemplo.com", "caixa": True, "pixel": True, "status": 200, "resposta": {"ok": True}, "consulta": ""}
    base.update(cenario)
    script = RODAR % {"js": json.dumps(str(JS)), "cenario": json.dumps(base)}
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)


class CapturaTests(unittest.TestCase):
    def test_o_bloco_aparece_com_javascript_e_envia_so_o_necessario(self) -> None:
        r = rodar(consulta="?utm_source=meta&utm_medium=cpc&utm_campaign=teto&utm_content=v1&utm_term=t&fbclid=XYZ&email=a@b.com")
        self.assertEqual([True, True], r["inicial"], "sem JavaScript o bloco fica escondido")
        self.assertEqual([False, False], r["antes"], "com JavaScript ele aparece")
        self.assertEqual(1, len(r["chamadas"]), "um envio só, mesmo com dois cliques")
        c = r["chamadas"][0]
        self.assertEqual(WORKER + "/api/aviso", c["url"])
        self.assertEqual("POST", c["init"]["method"])
        self.assertEqual("omit", c["init"]["credentials"])
        self.assertEqual("no-referrer", c["init"]["referrerPolicy"])
        self.assertEqual(
            {
                "email": "pessoa@exemplo.com",
                "consentimento": True,
                "consentimento_versao": "aviso-2026-11-30-v2",
                "produto": "teto-avancado",
                "utm": {"utm_source": "meta", "utm_medium": "cpc", "utm_campaign": "teto", "utm_content": "v1", "utm_term": "t"},
                "pagina": "/produtos/mapa-do-seu-teto-video/",
                "website": "",
            },
            c["init"]["body"],
        )

    def test_utm_da_visita_e_corpo_do_envio(self) -> None:
        r = rodar(consulta="?utm_source=a%20b&utm_medium=" + "x" * 101 + "&utm_campaign=<script>&utm_content=ok-1_2")
        self.assertEqual({"utm_content": "ok-1_2"}, r["chamadas"][0]["init"]["body"]["utm"])
        r = rodar(consulta="")
        self.assertEqual({}, r["chamadas"][0]["init"]["body"]["utm"])
        # O campo-isca preenchido segue como veio: o Worker é quem não grava.
        r = rodar(isca="http://robo.exemplo")
        self.assertEqual("http://robo.exemplo", r["chamadas"][0]["init"]["body"]["website"])

    def test_sem_caixa_ou_com_email_ruim_nada_e_enviado(self) -> None:
        r = rodar(caixa=False)
        self.assertEqual([], r["chamadas"])
        self.assertEqual("Marque a caixa para receber os avisos por e-mail.", r["msg"])
        self.assertEqual([], r["pixel"])
        for email in ("", "sem-arroba", "a@b", "a b@exemplo.com", "x" * 250 + "@exemplo.com", "a@exemplo.com,b@exemplo.com"):
            with self.subTest(email=email[:20]):
                r = rodar(email=email)
                self.assertEqual([], r["chamadas"])
                self.assertEqual("Confira o e-mail digitado.", r["msg"])
                self.assertEqual([], r["pixel"])

    def test_lead_so_com_pixel_ativo_e_resposta_ok_e_sem_dado_pessoal(self) -> None:
        r = rodar()
        self.assertEqual([["track", "Lead"]], r["pixel"], "só o evento, sem parâmetro algum")
        self.assertNotIn("pessoa", json.dumps(r["pixel"]))
        # Pixel inativo (sem window.fbq): o cadastro funciona e nada é disparado.
        r = rodar(pixel=False)
        self.assertEqual([], r["pixel"])
        self.assertEqual([True, True], r["formEscondido"])
        self.assertEqual([True, True], r["okVisivel"], "todos os blocos da página mostram o Pronto")
        # Worker não respondeu ok: nem Pronto nem Lead.
        for falha in ({"status": 500, "resposta": None}, {"status": 200, "resposta": {"ok": False}}, {"status": 200, "resposta": {}}, {"status": 403, "resposta": {"erro": "origem"}}, {"rede": "cai"}):
            with self.subTest(falha=falha):
                r = rodar(**falha)
                self.assertEqual([], r["pixel"])
                self.assertEqual([False, False], r["formEscondido"])
                self.assertEqual([False, False], r["okVisivel"])
                self.assertEqual("Não consegui registrar agora. Tente de novo em instantes.", r["msg"])
                self.assertFalse(r["botaoDesativado"], "pode tentar de novo")
                self.assertEqual("pessoa@exemplo.com", r["emailNoCampo"], "o que a pessoa digitou não se perde na falha")

    def test_o_email_some_do_campo_depois_do_ok(self) -> None:
        r = rodar()
        self.assertEqual("", r["emailNoCampo"])

    def test_bloco_fica_escondido_a_partir_de_01_01_2027_brasilia(self) -> None:
        # 2027-01-01T00:00:00-03:00 == 2027-01-01T03:00:00Z
        virada_ms = 1798772400000
        antes_virada = rodar(agoraMs=virada_ms - 1000)
        self.assertEqual([False, False], antes_virada["antes"])
        na_virada = rodar(agoraMs=virada_ms)
        self.assertEqual([True, True], na_virada["antes"], "depois da virada o aviso nao aparece nem com JS")
        self.assertEqual([], na_virada["chamadas"])

    def test_nada_fica_no_navegador_nem_na_url(self) -> None:
        # Só o código: os comentários podem citar o que o arquivo não faz.
        linhas = JS.read_text(encoding="utf-8").splitlines()
        codigo = "\n".join(l for l in linhas if not l.strip().startswith(("//", "/*", "*")))
        for proibido in ("localStorage", "sessionStorage", "document.cookie", "indexedDB", "history.", "location.href", "location.hash", "sendBeacon"):
            with self.subTest(proibido=proibido):
                self.assertNotIn(proibido, codigo)
        # O Pixel só recebe o nome do evento.
        self.assertEqual(1, len(re.findall(r"fbq\(", codigo)))
        self.assertIn('window.fbq("track", "Lead")', codigo)
        self.assertNotIn("—", codigo)


if __name__ == "__main__":
    unittest.main()
