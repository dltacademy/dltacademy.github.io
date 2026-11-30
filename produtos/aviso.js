// ============================================================
// Aviso por e-mail até 31/12 (O Mapa do seu Teto), nas páginas de venda do Mapa.
//
// Liga cada bloco [data-aviso] da página: a pessoa deixa o e-mail, marca a
// caixa de consentimento e o Worker (relatorio.dlt.academy/api/aviso) manda
// no máximo cinco e-mails antes de o preço mudar em 01/01. Sem JavaScript o bloco
// fica escondido: ele não é conteúdo essencial.
//
// Privacidade: o e-mail vai só ao Worker e nunca fica no navegador (nada em
// localStorage, cookie ou URL), nunca vai ao Pixel e é apagado do campo
// depois do envio. O Pixel da Meta recebe apenas o evento Lead, sem nenhum
// dado da pessoa, e só quando o Pixel está ativo (meta-pixel.js) e o Worker
// respondeu ok. Só os utm_* da visita e o caminho da página vão junto.
// ============================================================
(function () {
  "use strict";

  const ENDERECO = "https://relatorio.dlt.academy/api/aviso";
  const PRODUTO = "teto-avancado";
  // 01/01/2027 00:00 em Brasília (UTC-3): após a virada do preço, o bloco fica escondido mesmo se o HTML demorar a mudar.
  const FIM_AVISO_MS = Date.UTC(2027, 0, 1, 3, 0, 0);
  const CHAVES_UTM = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
  // O mesmo formato que o Worker aceita (src/aviso.js): valor curto e sem espaço.
  const UTM_VALIDO = /^[A-Za-z0-9._~+:-]{1,100}$/;
  // Só confere a forma (algo@algo.algo); quem decide é o Worker.
  const EMAIL_SIMPLES = /^[^\s@<>"',;]+@[^\s@<>"',;.]+(\.[^\s@<>"',;.]+)+$/;
  const TEXTO = {
    email: "Confira o e-mail digitado.",
    caixa: "Marque a caixa para receber os avisos por e-mail.",
    erro: "Não consegui registrar agora. Tente de novo em instantes.",
    enviando: "Enviando...",
  };

  /**
   * O que faz: Lê os utm_* da visita (a consulta do endereço) e devolve só os válidos.
   * Por quê: O aviso grava de onde a pessoa veio (o anúncio e o vídeo), para medir o que traz cadastro.
   * Erro e ataque: Qualquer outra chave, valor longo, com espaço ou com caracteres fora do padrão é descartado; consulta ausente ou quebrada devolve {}.
   * Prova: tests/test_aviso_email.py (test_utm_da_visita_e_corpo_do_envio).
   */
  function utmDaVisita(consulta) {
    const saida = {};
    let params;
    try {
      params = new URLSearchParams(consulta || "");
    } catch (erro) {
      return saida;
    }
    CHAVES_UTM.forEach((chave) => {
      const valor = params.get(chave);
      if (valor && UTM_VALIDO.test(valor)) saida[chave] = valor;
    });
    return saida;
  }

  /**
   * O que faz: Confere o que a pessoa preencheu e devolve o corpo do envio, ou o motivo da recusa.
   * Por quê: A caixa de consentimento é obrigatória e o e-mail precisa ter forma de e-mail antes de sair do navegador.
   * Erro e ataque: E-mail vazio, longo (mais de 254) ou fora da forma devolve "email"; caixa desmarcada devolve "caixa". O campo-isca vai junto, como veio: preenchido, o Worker não grava.
   * Prova: tests/test_aviso_email.py (test_utm_da_visita_e_corpo_do_envio).
   */
  function montarCorpo({ email, consentimento, isca, consulta, caminho }) {
    const limpo = String(email || "").trim();
    if (!limpo || limpo.length > 254 || !EMAIL_SIMPLES.test(limpo)) return { motivo: "email" };
    if (consentimento !== true) return { motivo: "caixa" };
    return {
      corpo: {
        email: limpo,
        consentimento: true,
        // Versão do texto da caixa que a pessoa viu (o Worker grava o texto dessa versão).
        consentimento_versao: "aviso-2026-11-30-v2",
        produto: PRODUTO,
        utm: utmDaVisita(consulta),
        pagina: String(caminho || ""),
        website: String(isca || ""),
      },
    };
  }

  /**
   * O que faz: Dispara o evento Lead do Pixel, sem nenhum dado da pessoa, se o Pixel está ativo.
   * Por quê: Dá à Meta um evento a mais para otimizar a campanha sem passar o e-mail para ela.
   * Erro e ataque: Sem window.fbq (Pixel inativo ou bloqueado) não faz nada; erro do Pixel nunca atrapalha o cadastro.
   * Prova: tests/test_aviso_email.py (test_lead_so_com_pixel_ativo_e_resposta_ok_e_sem_dado_pessoal).
   */
  function registrarLead() {
    try {
      if (typeof window.fbq === "function") window.fbq("track", "Lead");
    } catch (erro) {
      // O Pixel é opcional.
    }
  }

  function escrever(bloco, seletor, texto) {
    const el = bloco.querySelector(seletor);
    if (el) el.textContent = texto;
  }

  // Depois do ok de um bloco, todos os da página mostram "Pronto": o mesmo e-mail não precisa ser digitado de novo.
  function mostrarPronto(blocos) {
    blocos.forEach((bloco) => {
      const form = bloco.querySelector("[data-aviso-form]");
      const ok = bloco.querySelector("[data-aviso-ok]");
      if (form) form.hidden = true;
      if (ok) ok.hidden = false;
    });
  }

  /**
   * O que faz: Liga um bloco de aviso: no envio confere os campos, chama o Worker e mostra "Pronto" ou o erro.
   * Por quê: É a captura do aviso; só o Worker responder ok mostra o "Pronto" e dispara o Lead.
   * Erro e ataque: Falha de rede, resposta que não é { ok: true } ou campos inválidos mostram a mensagem e deixam tentar de novo. Um envio em andamento bloqueia o segundo clique. O e-mail some do campo depois do ok.
   * Prova: tests/test_aviso_email.py.
   */
  function ligar(bloco, todos) {
    const form = bloco.querySelector("[data-aviso-form]");
    if (!form) return;
    bloco.hidden = false;
    let enviando = false;
    form.addEventListener("submit", (evento) => {
      evento.preventDefault();
      if (enviando) return;
      const campoEmail = form.querySelector('input[name="email"]');
      const caixa = form.querySelector('input[name="consentimento"]');
      const isca = form.querySelector('input[name="website"]');
      const botao = form.querySelector("button");
      const confere = montarCorpo({
        email: campoEmail && campoEmail.value,
        consentimento: Boolean(caixa && caixa.checked),
        isca: isca && isca.value,
        consulta: window.location.search,
        caminho: window.location.pathname,
      });
      if (!confere.corpo) {
        escrever(bloco, "[data-aviso-msg]", TEXTO[confere.motivo]);
        return;
      }
      enviando = true;
      if (botao) botao.disabled = true;
      escrever(bloco, "[data-aviso-msg]", TEXTO.enviando);
      fetch(ENDERECO, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(confere.corpo),
        credentials: "omit",
        referrerPolicy: "no-referrer",
        cache: "no-store",
      })
        .then((resposta) => (resposta.ok ? resposta.json() : null))
        .then((dados) => {
          if (!dados || dados.ok !== true) throw new Error("resposta");
          if (campoEmail) campoEmail.value = "";
          escrever(bloco, "[data-aviso-msg]", "");
          mostrarPronto(todos);
          registrarLead();
        })
        .catch(() => {
          escrever(bloco, "[data-aviso-msg]", TEXTO.erro);
        })
        .then(() => {
          enviando = false;
          if (botao) botao.disabled = false;
        });
    });
  }

  function iniciar() {
    if (Date.now() >= FIM_AVISO_MS) return;
    const blocos = Array.from(document.querySelectorAll("[data-aviso]"));
    blocos.forEach((bloco) => ligar(bloco, blocos));
  }

  iniciar();
})();
