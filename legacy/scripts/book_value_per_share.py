
import pandas as pd
import re
from pathlib import Path
from zipfile import ZipFile

empresas = pd.read_csv("dados/empresas.csv")
codigos_cvm = empresas["CD_CVM"].tolist()

pasta_cvm = Path("dados/cvm")
pasta_saida = Path("data/book_value_per_share")
pasta_acoes = Path("data/nunber_of_shares")

pasta_saida.mkdir(parents=True, exist_ok=True)
pasta_acoes.mkdir(parents=True, exist_ok=True)

balancos = []
capitais = []

# 1. Ler todos os arquivos da CVM

for arquivo in sorted(pasta_cvm.glob("*.zip")):

    tipo, _, _, ano = arquivo.stem.split("_")

    nome_bpp = f"{tipo}_cia_aberta_BPP_con_{ano}.csv"
    nome_capital = f"{tipo}_cia_aberta_composicao_capital_{ano}.csv"

    print(f"Processando {arquivo.name}")

    with ZipFile(arquivo) as zip_file:

        with zip_file.open(nome_bpp) as csv_file:

            bpp = pd.read_csv(
                csv_file,
                sep=";",
                encoding="latin1",
                dtype={"CD_CONTA": str},
                low_memory=False
            )

        with zip_file.open(nome_capital) as csv_file:

            capital = pd.read_csv(
                csv_file,
                sep=";",
                encoding="latin1",
                low_memory=False
            )

    # 2. Filtrar as contas do patrimônio líquido

    pl = bpp[
        (bpp["CD_CVM"].isin(codigos_cvm)) &
        (bpp["ORDEM_EXERC"] == "ÚLTIMO") &
        (bpp["CD_CONTA"].isin(["2.03", "2.03.09"])) &
        (bpp["MOEDA"] == "REAL") &
        (bpp["ESCALA_MOEDA"].isin(["MIL", "UNIDADE"]))
    ].copy()

    # 3. Converter patrimônio líquido para reais

    pl.loc[
        pl["ESCALA_MOEDA"] == "MIL",
        "VL_CONTA"
    ] *= 1000

    pl["DT_FIM_EXERC"] = pd.to_datetime(
        pl["DT_FIM_EXERC"]
    )

    balancos.append(pl)

    # 4. Filtrar a composição do capital

    cnpjs = pl["CNPJ_CIA"].unique()

    capital = capital[
        capital["CNPJ_CIA"].isin(cnpjs)
    ].copy()

    capital["DT_REFER"] = pd.to_datetime(
        capital["DT_REFER"]
    )

    # Calcular quantidade de ações em circulação
    # Excluir ações em tesouraria

    capital["QUANTIDADE_ACOES"] = (
        capital["QT_ACAO_TOTAL_CAP_INTEGR"] -
        capital["QT_ACAO_TOTAL_TESOURO"]
    )

    capital = capital[
        capital["QUANTIDADE_ACOES"] > 0
    ]

    capitais.append(capital)


# 5. Consolidar os dados

balancos = pd.concat(balancos, ignore_index=True)
capitais = pd.concat(capitais, ignore_index=True)

balancos = balancos.sort_values("VERSAO").drop_duplicates(
    subset=[
        "CD_CVM",
        "CNPJ_CIA",
        "DT_FIM_EXERC",
        "CD_CONTA"
    ],
    keep="last"
)

capitais = capitais.sort_values("VERSAO").drop_duplicates(
    subset=[
        "CNPJ_CIA",
        "DT_REFER"
    ],
    keep="last"
)


# 6. Processar cada empresa

for _, empresa in empresas.iterrows():

    codigo = empresa["CD_CVM"]

    ticker = empresa["Ticker ON"]

    if pd.isna(ticker):
        ticker = empresa["Ticker PN"]

    if pd.isna(ticker):
        ticker = empresa["Ticker Unit"]

    if pd.isna(ticker):
        print(f"{codigo}: ticker não encontrado")
        continue

    ticker = str(ticker).split(",")[0].strip()
    nome = re.sub(r"\d+$", "", ticker)

    dados_pl = balancos[
        balancos["CD_CVM"] == codigo
    ].copy()

    if dados_pl.empty:
        print(f"{nome}: sem dados de patrimônio líquido")
        continue

    # 7. Separar as contas contábeis

    pl_total = dados_pl[
        dados_pl["CD_CONTA"] == "2.03"
    ][[
        "CNPJ_CIA",
        "DT_FIM_EXERC",
        "VL_CONTA"
    ]].rename(columns={
        "VL_CONTA": "PL_TOTAL"
    })

    pl_nao_controladores = dados_pl[
        dados_pl["CD_CONTA"] == "2.03.09"
    ][[
        "CNPJ_CIA",
        "DT_FIM_EXERC",
        "VL_CONTA"
    ]].rename(columns={
        "VL_CONTA": "PL_NAO_CONTROLADORES"
    })

    pl = pl_total.merge(
        pl_nao_controladores,
        on=["CNPJ_CIA", "DT_FIM_EXERC"],
        how="left"
    )

    # Assumir zero quando a conta não estiver presente
    # Validar essa hipótese posteriormente

    pl["PL_NAO_CONTROLADORES"] = (
        pl["PL_NAO_CONTROLADORES"].fillna(0)
    )

    pl["PL_CONTROLADORA"] = (
        pl["PL_TOTAL"] -
        pl["PL_NAO_CONTROLADORES"]
    )

    # 8. Obter quantidade de ações

    acoes = capitais[
        capitais["CNPJ_CIA"].isin(
            dados_pl["CNPJ_CIA"].unique()
        )
    ][[
        "CNPJ_CIA",
        "DT_REFER",
        "QUANTIDADE_ACOES"
    ]].copy()

    acoes = acoes.rename(columns={
        "DT_REFER": "DT_FIM_EXERC"
    })

    # 9. Exportar quantidade de ações

    resultado_acoes = acoes[[
        "DT_FIM_EXERC",
        "QUANTIDADE_ACOES"
    ]].rename(columns={
        "DT_FIM_EXERC": "DATA",
        "QUANTIDADE_ACOES": "VALOR"
    })

    resultado_acoes = resultado_acoes.sort_values("DATA")

    resultado_acoes = resultado_acoes.drop_duplicates(
        subset="DATA",
        keep=False
    )

    if not resultado_acoes.empty:

        resultado_acoes.to_csv(
            pasta_acoes / f"{nome}.csv",
            index=False
        )

    # 10. Cruzar patrimônio líquido e quantidade de ações

    resultado = pl.merge(
        acoes,
        on=["CNPJ_CIA", "DT_FIM_EXERC"],
        how="inner"
    )

    # 11. Calcular patrimônio líquido por ação

    resultado["VALOR"] = (
        resultado["PL_CONTROLADORA"] /
        resultado["QUANTIDADE_ACOES"]
    )

    resultado = resultado.rename(columns={
        "DT_FIM_EXERC": "DATA"
    })

    resultado = resultado[["DATA", "VALOR"]]

    resultado = resultado.sort_values("DATA")

    resultado = resultado.drop_duplicates(
        subset="DATA",
        keep=False
    )

    resultado["VALOR"] = resultado["VALOR"].round(8)

    # 12. Exportar o CSV da empresa

    if resultado.empty:
        print(f"{nome}: sem dados suficientes")
        continue

    resultado.to_csv(
        pasta_saida / f"{nome}.csv",
        index=False
    )

    print(
        f"{nome}: "
        f"{len(resultado)} registros | "
        f"{resultado['DATA'].min().date()} até "
        f"{resultado['DATA'].max().date()}"
    )

print("Processamento concluído!")
