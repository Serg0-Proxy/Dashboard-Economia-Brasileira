(function () {
  'use strict';

  var DADOS = JSON.parse(document.getElementById('dados').textContent);
  var CONFIG = { responsive: true, displayModeBar: false, scrollZoom: false, locale: 'pt-BR' };
  var PADRAO = 'visao-geral';
  var paginas = Array.prototype.slice.call(document.querySelectorAll('section.pagina'));
  var links = Array.prototype.slice.call(document.querySelectorAll('nav a'));

  function nomeDaPagina() {
    var nome = window.location.hash.replace('#', '');
    return paginas.some(function (p) { return p.id === nome; }) ? nome : PADRAO;
  }

  function oculto(el) {
    return !!el.closest('[hidden]');
  }

  function desenhar(el, chave) {
    var fig = DADOS.figuras[chave];
    if (!fig || !window.Plotly) { return; }
    window.Plotly.react(el, fig.data, fig.layout, CONFIG);
    el.setAttribute('data-chave', chave);
  }

  function montarFaixas(bloco, chave) {
    var opcoes = DADOS.faixas[chave];
    var caixa = bloco.querySelector('.faixas');
    if (!opcoes || !caixa || caixa.childNodes.length) { return; }
    opcoes.forEach(function (opcao, i) {
      var botao = document.createElement('button');
      botao.type = 'button';
      botao.textContent = opcao.rotulo;
      botao.setAttribute('aria-pressed', i === 0 ? 'true' : 'false');
      botao.addEventListener('click', function () {
        window.Plotly.relayout(bloco.querySelector('.grafico'), opcao.ajustes);
        Array.prototype.forEach.call(caixa.children, function (b) { b.setAttribute('aria-pressed', 'false'); });
        botao.setAttribute('aria-pressed', 'true');
      });
      caixa.appendChild(botao);
    });
    caixa.hidden = false;
  }

  function desenharBloco(bloco) {
    var grafico = bloco.querySelector('.grafico');
    if (!grafico || grafico.getAttribute('data-desenhado')) { return; }
    var chave = bloco.getAttribute('data-fig');
    if (!chave) { return; }
    desenhar(grafico, chave);
    montarFaixas(bloco, chave);
    grafico.setAttribute('data-desenhado', '1');
  }

  function desenharTrajetoria(bloco) {
    var seletor = bloco.querySelector('select');
    var grafico = bloco.querySelector('.grafico');
    var chave = bloco.getAttribute('data-traj') + '_traj_' + seletor.value;
    if (grafico.getAttribute('data-chave') !== chave) { desenhar(grafico, chave); }
  }

  function desenharVisiveis(pagina) {
    Array.prototype.forEach.call(pagina.querySelectorAll('.bloco'), function (bloco) {
      if (oculto(bloco)) { return; }
      if (bloco.hasAttribute('data-traj')) { desenharTrajetoria(bloco); } else { desenharBloco(bloco); }
    });
  }

  function mostrarPagina() {
    var nome = nomeDaPagina();
    paginas.forEach(function (p) { p.hidden = p.id !== nome; });
    links.forEach(function (a) {
      var ativo = a.getAttribute('href') === '#' + nome;
      a.classList.toggle('ativo', ativo);
      if (ativo) { a.setAttribute('aria-current', 'page'); } else { a.removeAttribute('aria-current'); }
    });
    var atual = document.getElementById(nome);
    document.title = atual.getAttribute('data-titulo') + ' · Economia Brasileira';
    desenharVisiveis(atual);
  }

  function alternarTabela(bloco, botao) {
    var area = bloco.querySelector('.tabela');
    var abrir = area.hidden;
    if (abrir && !area.childNodes.length) {
      var dados = DADOS.tabelas[bloco.getAttribute('data-id')];
      var tabela = document.createElement('table');
      var legenda = document.createElement('caption');
      legenda.textContent = 'Últimos ' + dados.linhas.length + ' de ' + dados.total + ' registros. Use "Baixar CSV" para a série completa.';
      tabela.appendChild(legenda);
      var cabeca = document.createElement('thead');
      var linhaCabeca = document.createElement('tr');
      dados.colunas.forEach(function (c) {
        var th = document.createElement('th');
        th.scope = 'col';
        th.textContent = c;
        linhaCabeca.appendChild(th);
      });
      cabeca.appendChild(linhaCabeca);
      tabela.appendChild(cabeca);
      var corpo = document.createElement('tbody');
      dados.linhas.forEach(function (linha) {
        var tr = document.createElement('tr');
        linha.forEach(function (celula) {
          var td = document.createElement('td');
          td.textContent = celula;
          tr.appendChild(td);
        });
        corpo.appendChild(tr);
      });
      tabela.appendChild(corpo);
      area.appendChild(tabela);
    }
    area.hidden = !abrir;
    botao.setAttribute('aria-expanded', abrir ? 'true' : 'false');
    botao.textContent = abrir ? 'Ocultar tabela' : 'Ver tabela';
  }

  function baixarCsv(bloco) {
    var id = bloco.getAttribute('data-id');
    var arquivo = new Blob(['\ufeff' + DADOS.csv[id]], { type: 'text/csv;charset=utf-8' });
    var ancora = document.createElement('a');
    ancora.href = URL.createObjectURL(arquivo);
    ancora.download = id + '.csv';
    document.body.appendChild(ancora);
    ancora.click();
    document.body.removeChild(ancora);
    setTimeout(function () { URL.revokeObjectURL(ancora.href); }, 1000);
  }

  function escolherIndicador(botao) {
    var id = botao.getAttribute('data-ind');
    Array.prototype.forEach.call(document.querySelectorAll('.abas button'), function (b) {
      b.setAttribute('aria-selected', b === botao ? 'true' : 'false');
    });
    Array.prototype.forEach.call(document.querySelectorAll('.painel-ind'), function (p) {
      p.hidden = p.getAttribute('data-ind') !== id;
    });
    desenharVisiveis(document.getElementById('expectativa-realizado'));
  }

  document.addEventListener('click', function (evento) {
    var alvo = evento.target.closest('button');
    if (!alvo) { return; }
    var bloco = alvo.closest('.bloco');
    var acao = alvo.getAttribute('data-acao');
    if (acao === 'tabela' && bloco) { alternarTabela(bloco, alvo); }
    if (acao === 'csv' && bloco) { baixarCsv(bloco); }
    if (alvo.hasAttribute('data-ind')) { escolherIndicador(alvo); }
  });

  document.addEventListener('change', function (evento) {
    var bloco = evento.target.closest('.bloco[data-traj]');
    if (bloco) { desenharTrajetoria(bloco); }
  });

  window.addEventListener('hashchange', function () { mostrarPagina(); window.scrollTo(0, 0); });
  mostrarPagina();
})();
