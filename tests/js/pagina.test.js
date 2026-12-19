// Teste da lógica do JavaScript da página, com o Plotly substituído por um espião.
// Rodar: cd tests/js && npm install && PAGINA_HTML=caminho/index.html node pagina.test.js
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');
const html = fs.readFileSync(process.env.PAGINA_HTML, 'utf8');
let falhas = 0;
function ok(cond, msg) { if (!cond) { falhas++; console.log('FALHOU:', msg); } else { console.log('ok:', msg); } }

const chamadas = { react: [], relayout: [] };
const blobs = [];
const dom = new JSDOM(html, {
  runScripts: 'dangerously',
  url: 'https://exemplo.test/',
  beforeParse(window) {
    window.Plotly = {
      react(el, data, layout, cfg) { chamadas.react.push({ chave: null, el, cfg }); },
      relayout(el, ajustes) { chamadas.relayout.push({ el, ajustes }); },
      register() {},
    };
    window.scrollTo = () => {};
    window.URL.createObjectURL = (b) => { blobs.push(b); return 'blob:x'; };
    window.URL.revokeObjectURL = () => {};
    window.HTMLAnchorElement.prototype.click = function () { window.__baixou = this.download; };
  },
});
const { window } = dom;
const doc = window.document;
const visiveis = () => [...doc.querySelectorAll('section.pagina')].filter((s) => !s.hidden).map((s) => s.id);
const chavesDesenhadas = () => [...doc.querySelectorAll('[data-chave]')].map((e) => e.getAttribute('data-chave'));
const ir = (hash) => { window.location.hash = hash; window.dispatchEvent(new window.HashChangeEvent('hashchange')); };

// 1. página inicial
ok(JSON.stringify(visiveis()) === '["visao-geral"]', 'abre na visão geral');
ok(doc.querySelectorAll('a.cartao').length === 9, '9 cartões');
ok(doc.querySelectorAll('.destaques li').length >= 7, 'frases de destaque');
ok(doc.querySelector('nav a[aria-current="page"]').getAttribute('href') === '#visao-geral', 'nav marca a página atual');
ok(doc.title.startsWith('Visão geral'), 'título da aba');
ok(doc.querySelectorAll('a.cartao svg').length >= 8, 'sparklines em SVG');

// 2. página com gráficos
ir('#precos-juros');
ok(JSON.stringify(visiveis()) === '["precos-juros"]', 'navega por hash');
ok(chavesDesenhadas().includes('ipca') && chavesDesenhadas().includes('selic'), 'desenha só os gráficos da página');
ok(!chavesDesenhadas().includes('pib'), 'não desenha gráficos de outras páginas');
const config = chamadas.react[0].cfg;
ok(config.locale === 'pt-BR' && config.displayModeBar === false && config.scrollZoom === false, 'config do Plotly: pt-BR, sem barra, sem zoom');
const blocoIpca = doc.querySelector('.bloco[data-id="ipca"]');
const botoesFaixa = [...blocoIpca.querySelectorAll('.faixas button')];
ok(botoesFaixa.length >= 2 && botoesFaixa[0].textContent === 'Tudo', 'botões de período: ' + botoesFaixa.map((b) => b.textContent).join(', '));
ok(botoesFaixa[0].getAttribute('aria-pressed') === 'true', '"Tudo" começa selecionado');
botoesFaixa[botoesFaixa.length - 1].click();
const ult = chamadas.relayout[chamadas.relayout.length - 1].ajustes;
ok(Array.isArray(ult['xaxis.range']) && Array.isArray(ult['yaxis.range']), 'período recorta x e y com valores calculados em Python');
ok(botoesFaixa[botoesFaixa.length - 1].getAttribute('aria-pressed') === 'true' && botoesFaixa[0].getAttribute('aria-pressed') === 'false', 'aria-pressed atualizado');
botoesFaixa[0].click();
ok(chamadas.relayout[chamadas.relayout.length - 1].ajustes['xaxis.autorange'] === true, '"Tudo" volta ao automático');

// 3. tabela e CSV
const btnTabela = blocoIpca.querySelector('[data-acao="tabela"]');
btnTabela.click();
const tab = blocoIpca.querySelector('.tabela');
ok(!tab.hidden && tab.querySelectorAll('tbody tr').length > 0 && tab.querySelectorAll('tbody tr').length <= 60, 'tabela abre com até 60 linhas');
ok(tab.querySelector('caption').textContent.includes('de 71 registros') || /de \d+ registros/.test(tab.querySelector('caption').textContent), 'legenda informa o total');
ok(/^\d{2}\/\d{4}$/.test(tab.querySelector('tbody td').textContent), 'datas da tabela em mm/aaaa');
ok(/,/.test(tab.querySelectorAll('tbody td')[1].textContent), 'números com vírgula decimal');
btnTabela.click();
ok(tab.hidden && btnTabela.getAttribute('aria-expanded') === 'false', 'tabela fecha');
blocoIpca.querySelector('[data-acao="csv"]').click();
ok(window.__baixou === 'ipca.csv', 'CSV baixa com o nome do bloco');
blobs[0].arrayBuffer().then((buf) => {
  const b = new Uint8Array(buf);
  const t = Buffer.from(buf).toString('utf8');
  ok(b[0] === 0xef && b[1] === 0xbb && b[2] === 0xbf && t.slice(1).startsWith('data,'), 'CSV com BOM (para o Excel) e cabeçalho');

  // 4. expectativa x realizado
  ir('#expectativa-realizado');
  const painel = (id) => doc.querySelector('.painel-ind[data-ind="' + id + '"]');
  ok(!painel('focus_ipca').hidden && painel('focus_pib').hidden, 'IPCA é a aba inicial');
  const ch = chavesDesenhadas();
  ok(ch.includes('focus_ipca_anos') && ch.includes('focus_ipca_erros'), 'desenha anos e erros do IPCA');
  ok(ch.some((c) => /^focus_ipca_traj_\d{4}$/.test(c)), 'desenha a trajetória do primeiro ano da lista');
  ok(!ch.includes('focus_pib_anos'), 'não desenha a aba escondida');
  doc.querySelector('.abas button[data-ind="focus_pib"]').click();
  ok(painel('focus_ipca').hidden && !painel('focus_pib').hidden, 'troca de aba');
  ok(chavesDesenhadas().includes('focus_pib_anos'), 'desenha o PIB ao abrir a aba');
  ok(doc.querySelector('.abas button[data-ind="focus_pib"]').getAttribute('aria-selected') === 'true', 'aria-selected na aba');
  const sel = painel('focus_pib').querySelector('select');
  const anos = [...sel.options].map((o) => o.value);
  ok(anos.length >= 5 && Number(anos[0]) > Number(anos[anos.length - 1]), 'anos em ordem decrescente: ' + anos.join(','));
  sel.value = anos[anos.length - 1];
  sel.dispatchEvent(new window.Event('change', { bubbles: true }));
  ok(chavesDesenhadas().includes('focus_pib_traj_' + anos[anos.length - 1]), 'trocar o ano redesenha a trajetória');

  // 5. hash inválido e demais páginas
  ir('#nao-existe');
  ok(JSON.stringify(visiveis()) === '["visao-geral"]', 'hash inválido volta à visão geral');
  ir('#metodologia');
  ok(doc.querySelectorAll('#metodologia tbody tr').length === 19, 'metodologia lista as 19 séries');
  ok(doc.querySelectorAll('#metodologia li').length >= 7, 'notas de metodologia');
  ir('#credito-empresas');
  ok(chavesDesenhadas().includes('rj_cnpjs') && doc.querySelectorAll('#credito-empresas .nota').length >= 3, 'crédito: gráficos e avisos da Serasa');

  // 6. propriedades do arquivo
  const dados = JSON.parse(doc.getElementById('dados').textContent);
  ok(Object.keys(dados.figuras).length > 40 && dados.faixas.ipca && dados.tabelas.ipca && dados.csv.ipca, 'JSON embutido com figuras, faixas, tabelas e CSV');
  const js = fs.readFileSync(path.join(__dirname, '..', '..', 'src', 'economia_brasil', 'templates', 'app.js'), 'utf8');
  ok(!/innerHTML|outerHTML|insertAdjacentHTML|eval\(|localStorage|sessionStorage/.test(js), 'JS sem innerHTML, eval nem armazenamento do navegador');
  const externos = [...html.matchAll(/(?:src|href)="(https?:\/\/[^"]+)"/g)].map((m) => m[1]);
  ok(externos.every((u) => u.startsWith('https://github.com/Serg0-Proxy/')), 'sem recursos externos: ' + JSON.stringify(externos));
  ok(!/\bcdn\b|googleapis|unpkg|jsdelivr/.test(html), 'sem CDN');
  console.log(falhas ? falhas + ' falha(s)' : 'TODOS OS TESTES PASSARAM');
  process.exit(falhas ? 1 : 0);
});
