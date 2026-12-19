# Dashboard da Economia Brasileira

Projeto de análise de dados que reúne em um só painel os principais indicadores da economia brasileira (inflação, juros, PIB, emprego, câmbio, contas públicas e crédito) e compara o que o mercado esperava, segundo o Boletim Focus, com o que de fato aconteceu. Os dados vêm de fontes oficiais, o pipeline e os cálculos são feitos em Python e SQL, e o resultado é um dashboard em HTML publicado no GitHub Pages.

Projeto em desenvolvimento. A etapa 0 (catálogo de séries) está pronta e a etapa 1 (coleta) também: o Banco Central (SGS e Boletim Focus), o PIB do IBGE e a balança comercial do MDIC são coletados por API. A etapa 2 (armazenamento) também: a importação dos dados da Serasa, a validação dos CSVs e o banco SQLite estão prontos e foram testados com os dados reais. A etapa 3 (métricas) também: a comparação entre o Focus e o realizado, a conferência do IPCA e os resumos estão prontos. A etapa 4 (gráficos) também. A etapa 5 (dashboard) também: a página com as sete seções é gerada em um único arquivo HTML. A etapa 6 (atualização automática e publicação) está em andamento: os fluxos do GitHub Actions estão escritos, falta ativar o GitHub Pages e rodar o primeiro deploy. O andamento completo está em [Como funciona](#como-funciona).

## Dados

Todas as séries são descritas em um único arquivo, `data/catalogo_series.csv`, com uma série por linha. É a tabela de metadados do projeto: diz de onde cada indicador vem, como é coletado e com que frequência.

| Coluna | Descrição |
|--------|-----------|
| `id` | identificador da série, em minúsculas (usado em todo o projeto) |
| `nome`, `unidade` | nome e unidade de medida |
| `grupo` | grupo temático do indicador (os seis grupos abaixo) |
| `fonte`, `sistema`, `codigo` | instituição, sistema de acesso (`sgs`, `sidra`, `olinda`, `comexstat` ou `serasa`) e código da série |
| `frequencia` | `diaria`, `semanal`, `mensal` ou `trimestral` (frequência dos dados na fonte) |
| `inicio` | primeiro mês com dado (`AAAA-MM`), quando conhecido |
| `coleta` | `api` ou `semimanual` (sem API, com a fonte citada em `url_fonte`) |
| `status` | `confirmado` (código conferido na fonte oficial) ou `a_confirmar` |

Indicadores previstos, por grupo:

- Preços e juros: IPCA (mensal e em 12 meses) e meta da Selic
- Atividade e emprego: PIB trimestral e taxa de desocupação (PNAD Contínua)
- Expectativas do mercado: Boletim Focus para IPCA, PIB, câmbio e Selic
- Setor externo: dólar (PTAX) e saldo da balança comercial
- Contas públicas: dívida bruta e dívida líquida, em % do PIB
- Crédito e empresas: inadimplência da carteira de crédito (total, pessoas físicas e jurídicas), CNPJs negativados e pedidos de recuperação judicial

As séries cobrem desde 2000 onde houver dado. Algumas começam depois: a PNAD Contínua tem início em 2012, a inadimplência da carteira de crédito do Banco Central, em março de 2011, e as da Serasa Experian, em janeiro de 2024 (a exportação pública da Serasa cobre cerca de dois anos). Os dados da Serasa (CNPJs negativados e recuperação judicial) não têm API: são divulgados mensalmente, com defasagem de 6 semanas (CNPJs) a 4 meses (recuperação judicial), e são revisados depois da divulgação. Entram por planilha exportada do site, importada com `economia importar-serasa`.

## Estrutura do projeto

```
Dashboard-Economia-Brasileira/
├── data/
│   ├── catalogo_series.csv    # uma série por linha
│   ├── series/                # um CSV por série (criado por `economia coletar`)
│   ├── manual/                # CSVs da Serasa (criados por `economia importar-serasa`)
│   └── coleta_log.csv         # registro de cada coleta (criado por `economia coletar`)
├── src/economia_brasil/
│   ├── config.py              # caminhos e valores aceitos no catálogo
│   ├── catalogo.py            # leitura e validação do catálogo
│   ├── cli.py                 # comandos do terminal
│   ├── importar.py            # importação das planilhas da Serasa
│   ├── armazenamento.py       # leitura e validação dos CSVs
│   ├── banco.py               # banco SQLite recriado a partir dos CSVs
│   ├── metrics.py             # métricas e conferências
│   ├── dados.py               # tabelas do pandas lidas do banco
│   ├── charts.py              # gráficos Plotly no estilo editorial
│   ├── cartoes.py             # cartões e frases de destaque da visão geral
│   ├── tabelas.py             # tabelas e CSVs de cada bloco
│   ├── formato.py             # números e datas em português
│   ├── conteudo.py            # textos das páginas
│   ├── build.py               # monta o arquivo HTML
│   ├── templates/             # modelo da página, CSS, JavaScript e fontes
│   ├── sql/                   # esquema e consultas em SQL
│   └── coleta/
│       ├── http.py            # requisição com tentativas
│       ├── sgs.py             # cliente do SGS (Banco Central)
│       ├── olinda.py          # cliente do Boletim Focus (Banco Central)
│       ├── sidra.py           # cliente do SIDRA (IBGE)
│       ├── comexstat.py       # cliente do Comex Stat (MDIC)
│       └── executar.py        # coleta, gravação dos CSVs e log
├── tests/                     # testes com pytest (sem rede); tests/js testa o JavaScript em jsdom
├── site/                      # dashboard gerado por `economia build` (não vai para o Git)
├── .github/workflows/ci.yml   # ruff e pytest a cada push
├── requirements.txt
├── pyproject.toml
└── README.md
```

A estrutura cresce a cada etapa do projeto.

## Tecnologias

- Python 3.10+
- requests (coleta nas APIs) e openpyxl (planilhas da Serasa)
- SQLite e SQL (banco analítico)
- pandas (tabelas lidas do SQL para os gráficos) e Plotly (gráficos interativos)
- Jinja2 (modelo da página) e JavaScript sem bibliotecas (navegação, recorte de período, tabelas e abas)
- pytest e ruff
- GitHub Actions (integração contínua)

Entram nas próximas etapas: GitHub Actions e GitHub Pages (atualização e publicação) (gráficos e página HTML) e GitHub Pages (publicação).

## Como executar

1. Clone o repositório:

   ```
   git clone https://github.com/Serg0-Proxy/Dashboard-Economia-Brasileira.git
   cd Dashboard-Economia-Brasileira
   ```
2. Crie e ative um ambiente virtual:

   ```
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Instale as dependências:

   ```
   pip install -r requirements.txt
   ```
4. Liste as séries do catálogo:

   ```
   economia catalogo
   ```

Outros comandos:

- `economia catalogo --validar`: confere o catálogo (ids, grupos, códigos e fontes) e mostra os erros
- `economia verificar`: consulta o dado mais recente de cada série automática e mostra se o código responde (precisa de internet)
- `economia coletar`: coleta as séries automáticas e grava em `data/series/` (precisa de internet)
- `economia coletar --serie ipca_12m --serie selic_meta`: coleta só as séries indicadas
- `economia importar-serasa arquivo.xlsx`: importa para `data/manual/` uma planilha exportada da Serasa
- `economia validar`: confere os CSVs (colunas, datas, duplicatas, valores plausíveis, defasagem e meses ausentes)
- `economia status`: mostra, por série, quantas linhas e que período os CSVs cobrem (consulta SQL)
- `economia banco`: recria o banco SQLite em `data/economia.db`
- `economia focus ipca`: mostra, por ano, o que o Focus esperava (no início e no fim do ano), o realizado e o erro; também aceita `pib`, `cambio` e `selic`, e `--desde ANO`
- `economia conferir`: confere o IPCA em 12 meses publicado contra o composto dos IPCAs mensais
- `economia build`: gera o dashboard em `site/index.html`, um arquivo único que abre sem internet (valida os dados antes)
- `economia resumo`: último valor de cada série, variação contra o período anterior e contra um ano antes, e as projeções atuais do Focus

Para atualizar os dados da Serasa: em `serasaexperian.com.br/conteudos/indicadores-economicos`, use "Gerar histórico de indicadores", marque "Recuperação Judicial Requerida" e "Empresas | Inadimplência", exporte e rode `economia importar-serasa` com cada arquivo baixado. Os meses do arquivo novo substituem os antigos (a Serasa revisa os números) e os meses que só existem no CSV são mantidos.

Para rodar os testes:

```
pytest
ruff check .
```

## Como funciona

O desenho do projeto, do dado bruto à página publicada:

- Coleta: cada série é buscada na fonte oficial (Banco Central, IBGE e MDIC por API; Serasa Experian por CSV) conforme o `data/catalogo_series.csv`. A coleta tenta de novo em caso de falha, divide as séries diárias em janelas de até 10 anos e só troca o CSV de uma série quando a nova coleta termina bem; se falhar, o arquivo anterior fica intacto. Cada coleta é registrada em `data/coleta_log.csv`.
- Armazenamento: cada série fica em um CSV versionado em `data/`, que é a fonte da verdade. Um banco SQLite é recriado a partir deles a cada execução, e as consultas SQL (em `src/economia_brasil/sql/`) calculam cobertura, últimos valores e, nas próximas etapas, variações e acumulados.
- Cálculo: todo número e todo gráfico são feitos em Python (pandas e Plotly). O HTML só exibe, alterna e recorta o que já vem pronto.
- Expectativa x realizado: o dashboard compara a projeção do Boletim Focus para cada ano com o resultado observado depois. Usa a mediana divulgada no boletim (base de cálculo dos últimos 30 dias), a última projeção do ano anterior (esperado no início) e a última do próprio ano (esperado no fim). O realizado segue a definição de cada indicador: IPCA acumulado em 12 meses de dezembro, meta da Selic no último dia do ano, PIB acumulado em 4 trimestres no 4º trimestre e, para o câmbio, a PTAX do último dia útil até 2020 e a média de dezembro desde 2021, que é como o Focus passou a projetá-lo. O erro é o realizado menos o esperado, e o ano em andamento fica sem realizado.
- Atualização: todo dia útil, às 10h30 (Brasília), o fluxo `atualizar-dados.yml` coleta as séries por API, valida e testa. Só se tudo passar e algum dado tiver mudado, ele grava os CSVs no repositório e chama o `deploy.yml`, que gera a página e publica no GitHub Pages. Se qualquer passo falhar, nada é gravado nem publicado. Os dados da Serasa são importados à mão, e um push na `main` com código ou dados novos também republica a página.
- Gráficos: o pandas lê as tabelas do banco com SQL e o Plotly desenha; a expectativa do Focus é sempre tracejada e o realizado sempre sólido.
- Página: um único arquivo HTML com Plotly.js, fontes e dados embutidos, que abre sem internet. Todo número, tabela e recorte de período vem calculado do Python; o JavaScript só alterna páginas, desenha os gráficos e abre as tabelas.
- Visual: estilo editorial de jornal, com fundo creme, fontes com serifa e vinho como cor de destaque.

Andamento:

| Etapa | Entrega | Situação |
|-------|---------|----------|
| 0 | Catálogo de séries, validação e integração contínua | Concluída |
| 1 | Coleta das séries por API e confirmação dos códigos | Concluída: 16 séries coletadas por API (SGS, Focus, SIDRA e Comex Stat), todas com o código confirmado; as 3 da Serasa entram na etapa 2 |
| 2 | Armazenamento em CSV e SQLite, com validação dos dados | Concluída: 19 séries em CSV, validação sem erros e banco SQLite com consultas em SQL |
| 3 | Métricas: variações, acumulados e expectativa x realizado | Concluída: expectativa x realizado em SQL, conferência do IPCA em 12 meses e resumos de cada série |
| 4 | Gráficos em Plotly no estilo editorial | Concluída |
| 5 | Dashboard em HTML com páginas e filtros | Concluída |
| 6 | Atualização automática e publicação no GitHub Pages | Em andamento: fluxos escritos e validados; falta o primeiro deploy |
| 7 | Documentação final e apresentação | A fazer |

Fontes: Banco Central do Brasil (SGS e Boletim Focus), IBGE (SIDRA), MDIC (Comex Stat) e Serasa Experian. Os dados pertencem às instituições, e o projeto não tem vínculo com elas.

## Publicação e atualização automática

Fluxos em `.github/workflows/`:

- `ci.yml`: a cada push e pull request, roda ruff, os testes (inclusive o do JavaScript da página), a validação do catálogo e dos dados, a conferência do IPCA e uma montagem de teste da página.
- `deploy.yml`: valida os dados, gera o dashboard e publica no GitHub Pages. Roda a cada push na `main` que mude código ou dados, por disparo manual e quando chamado pela atualização de dados.
- `atualizar-dados.yml`: coleta diária das séries por API, descrita em [Como funciona](#como-funciona).

Para ativar a publicação em um repositório novo: em Settings > Pages, escolha "GitHub Actions" como fonte; em Settings > Actions > General, deixe as permissões do fluxo como "Read and write permissions"; depois, na aba Actions, rode "Publicar dashboard" uma vez.

## Créditos

Fonte tipográfica EB Garamond (licença SIL Open Font License, pacote `@fontsource/eb-garamond`) e tradução em português do Plotly.js (`plotly.js-locales`, licença MIT), ambas embutidas na página.
