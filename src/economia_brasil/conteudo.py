"""Textos do dashboard: páginas, blocos, notas de metodologia. Fica separado para a prosa não misturar com o código."""

GITHUB = "https://github.com/Serg0-Proxy/Dashboard-Economia-Brasileira"

PAGINAS = (
    ("visao-geral", "Visão geral"),
    ("precos-juros", "Preços e juros"),
    ("atividade-emprego", "Atividade e emprego"),
    ("expectativa-realizado", "Expectativa × realizado"),
    ("externo-contas", "Setor externo e contas públicas"),
    ("credito-empresas", "Crédito e empresas"),
    ("metodologia", "Metodologia e fontes"),
)

NOTA_SERASA = "Dado da Serasa Experian, exportado do site da empresa; cobre de janeiro de 2024 em diante e é revisado."

# página -> blocos (id do bloco = chave do gráfico, da tabela e do CSV)
BLOCOS = {
    "precos-juros": [
        {
            "id": "ipca",
            "titulo": "IPCA: a inflação oficial",
            "descricao": "Variação do índice de preços ao consumidor: acumulada em 12 meses (linha) e a de cada mês (barras).",
            "fonte": "IBGE, via Banco Central",
        },
        {
            "id": "selic",
            "titulo": "Meta da taxa Selic",
            "descricao": "Taxa básica de juros definida pelo Comitê de Política Monetária (Copom), em % ao ano.",
            "fonte": "Banco Central",
        },
    ],
    "atividade-emprego": [
        {
            "id": "pib",
            "titulo": "PIB trimestral",
            "descricao": "Variação do Produto Interno Bruto: contra o trimestre anterior (barras) e acumulada em 4 trimestres (linha).",
            "fonte": "IBGE",
        },
        {
            "id": "desocupacao",
            "titulo": "Taxa de desocupação",
            "descricao": "Percentual da força de trabalho sem ocupação, em trimestres móveis (PNAD Contínua).",
            "fonte": "IBGE, via Banco Central",
            "nota": "A série começa em 2012.",
        },
    ],
    "externo-contas": [
        {
            "id": "cambio",
            "titulo": "Dólar",
            "descricao": "Taxa de câmbio comercial, venda (PTAX), em reais por dólar.",
            "fonte": "Banco Central",
        },
        {
            "id": "balanca",
            "titulo": "Balança comercial",
            "descricao": "Exportações menos importações, em US$ bilhões: acumulado em 12 meses e saldo de cada mês.",
            "fonte": "MDIC (Comex Stat)",
            "nota": "O saldo desta fonte difere do informe mensal preliminar do ministério; veja a página de metodologia.",
        },
        {
            "id": "divida",
            "titulo": "Dívida pública",
            "descricao": "Dívida bruta do governo geral e dívida líquida do setor público, em % do PIB.",
            "fonte": "Banco Central",
        },
    ],
    "credito-empresas": [
        {
            "id": "inadimplencia",
            "titulo": "Inadimplência da carteira de crédito",
            "descricao": "Parcela das operações de crédito com atraso superior a 90 dias, em %.",
            "fonte": "Banco Central",
            "nota": "A série começa em março de 2011.",
        },
        {
            "id": "cnpjs_negativados",
            "titulo": "CNPJs negativados",
            "descricao": "Empresas com dívidas em atraso registradas nos birôs de crédito, no último dia do mês.",
            "fonte": "Serasa Experian",
            "nota": NOTA_SERASA,
        },
        {
            "id": "rj_processos",
            "titulo": "Pedidos de recuperação judicial: processos",
            "descricao": "Processos de recuperação judicial requeridos em cada mês.",
            "fonte": "Serasa Experian",
            "nota": NOTA_SERASA,
        },
        {
            "id": "rj_cnpjs",
            "titulo": "Pedidos de recuperação judicial: CNPJs",
            "descricao": "CNPJs envolvidos nos pedidos de recuperação judicial de cada mês.",
            "fonte": "Serasa Experian",
            "nota": NOTA_SERASA,
        },
    ],
}

DESCRICAO_ANOS = "O que o Focus esperava no início e no fim de cada ano (tracejado) e o que aconteceu (linha cheia)."
DESCRICAO_ERROS = "Realizado menos esperado. Barra para cima: o resultado superou a expectativa."

DESCRICAO_FOCUS = {
    "focus_ipca": "Inflação (IPCA) acumulada no ano, em %.",
    "focus_pib": "Crescimento do PIB no ano, em %.",
    "focus_selic": "Meta da Selic no fim do ano, em % ao ano.",
    "focus_cambio": "Dólar no fim do ano, em R$ (média de dezembro desde 2021).",
}

NOTAS_METODOLOGIA = (
    "Todos os números, tabelas e gráficos são calculados em Python e SQL antes da publicação; a página só exibe, "
    "alterna e recorta o que já vem pronto.",
    "Expectativa x realizado: usa a mediana do Boletim Focus divulgada (base de cálculo dos últimos 30 dias). "
    '"Esperado no início" é a última mediana antes de 1º de janeiro do ano; "esperado no fim", a última até 31 de '
    "dezembro. O erro é o realizado menos o esperado, e o ano em andamento fica sem realizado.",
    "Realizado de cada indicador: IPCA acumulado em 12 meses de dezembro; meta da Selic no último dia do ano; PIB "
    "acumulado em 4 trimestres no 4º trimestre; câmbio pela PTAX do último dia útil até 2020 e pela média de dezembro "
    "desde 2021, que é como o Focus passou a projetá-lo.",
    "Revisões: PIB, estatísticas fiscais e os dados da Serasa Experian são revisados depois da divulgação. Cada coleta "
    "substitui os valores anteriores, e a data da coleta aparece no rodapé.",
    "Balança comercial: a série vem do Comex Stat (MDIC). Nos meses de agosto e setembro de 2026, o saldo da API ficou "
    "cerca de US$ 0,55 bilhão abaixo do informe mensal preliminar do ministério; a causa não foi confirmada. Não "
    "compare este saldo com as manchetes.",
    "Serasa Experian: os dados de CNPJs negativados e de recuperação judicial não têm API, entram por planilha "
    "exportada do site, cobrem só de janeiro de 2024 em diante e saem com defasagem de semanas (CNPJs) a meses "
    "(recuperação judicial). Cada bloco informa até quando vai o dado.",
    "Algumas séries começam depois de 2000: a PNAD Contínua em 2012 e a inadimplência da carteira de crédito em 2011.",
    "Os dados pertencem às instituições citadas, e este projeto não tem vínculo com elas.",
)
