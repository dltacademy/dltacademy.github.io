/* Lógica da página /comecar/ (calculadora Pico x Média + aviso de navegador interno + repasse de UTMs). */
(function () {
  'use strict';

  var fmt = new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: 'BRL',
    maximumFractionDigits: 0
  });

  function lerNumero(el) {
    if (!el) return NaN;
    var bruto = String(el.value || '').replace(/\s+/g, '').replace(',', '.');
    if (!bruto) return NaN;
    var n = Number(bruto);
    return Number.isFinite(n) && n >= 0 ? n : NaN;
  }

  function iniciarCalculadora() {
    var form = document.querySelector('[data-cm-calc]');
    if (!form) return;

    var inPico = form.querySelector('[data-cm-pico]');
    var inMedia = form.querySelector('[data-cm-media]');
    var saida = document.querySelector('[data-cm-saida]');
    var base = document.querySelector('[data-cm-base]');
    var elMes = document.querySelector('[data-cm-gap-mes]');
    var elAno = document.querySelector('[data-cm-gap-ano]');
    var elBarra = document.querySelector('[data-cm-barra]');
    var elMsg = document.querySelector('[data-cm-msg]');

    function atualizar() {
      var pico = lerNumero(inPico);
      var media = lerNumero(inMedia);

      if (!Number.isFinite(pico) || !Number.isFinite(media) || pico <= 0) {
        if (saida) saida.hidden = true;
        if (base) base.hidden = false;
        return;
      }

      if (saida) saida.hidden = false;
      if (base) base.hidden = true;

      var gapMes = Math.max(0, pico - media);
      var gapAno = gapMes * 12;
      var razao = Math.max(0, Math.min(100, Math.round((media / pico) * 100)));

      if (elMes) elMes.textContent = fmt.format(gapMes) + '/mês';
      if (elAno) elAno.textContent = fmt.format(gapAno) + '/ano';
      if (elBarra) elBarra.style.width = razao + '%';

      if (!elMsg) return;
      if (gapMes === 0) {
        elMsg.textContent = 'Sua média já acompanha o seu melhor mês. Se mesmo assim o patrimônio não fica, o teto costuma estar no acúmulo (Curva 2), não na entrada.';
      } else if (razao <= 65) {
        elMsg.textContent = 'Você já provou que consegue gerar ' + fmt.format(pico) + ' num mês, mas a média fica em ' + razao + '% disso. Em 12 meses, são ' + fmt.format(gapAno) + ' que ficaram pelo caminho.';
      } else {
        elMsg.textContent = 'Existe um espaço real de ' + fmt.format(gapMes) + ' por mês entre o que você já fez no pico e a faixa onde o ritmo se estabiliza.';
      }
    }

    if (inPico) inPico.addEventListener('input', atualizar);
    if (inMedia) inMedia.addEventListener('input', atualizar);
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      atualizar();
    });
  }

  function detectarNavegadorInterno() {
    var aviso = document.querySelector('[data-cm-app-aviso]');
    if (!aviso) return;
    var ua = navigator.userAgent || '';
    var interno = /Instagram|FBAN|FBAV|TikTok|BytedanceWebview|Musical_ly|Line\//i.test(ua);
    if (interno) {
      aviso.hidden = false;
    }
  }

  function repassarUtms() {
    var params = new URLSearchParams(window.location.search);
    var chaves = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];
    var temUtm = false;
    var extras = new URLSearchParams();

    chaves.forEach(function (k) {
      var v = params.get(k);
      if (v) {
        extras.set(k, v);
        temUtm = true;
      }
    });

    if (!temUtm) {
      extras.set('utm_source', 'bio');
      extras.set('utm_medium', 'organico');
      extras.set('utm_campaign', 'ponte-comecar');
    }

    var links = document.querySelectorAll('[data-cm-link]');
    links.forEach(function (a) {
      var href = a.getAttribute('href');
      if (!href) return;
      try {
        var url = new URL(href, window.location.origin);
        extras.forEach(function (val, key) {
          if (!url.searchParams.has(key)) {
            url.searchParams.set(key, val);
          }
        });
        a.setAttribute('href', url.pathname + url.search + url.hash);
      } catch (_) {
        /* mantém href original */
      }
    });
  }

  iniciarCalculadora();
  detectarNavegadorInterno();
  repassarUtms();
})();
