
import pandas as pd
import re
from pathlib import Path
from zipfile import ZipFile

empresas = pd.read_csv("dados/empresas.csv")
codigos_cvm = empresas["CD_CVM"].tolist()

pasta_cvm = Path("dados/cvm")
pasta_saida = Path("data/earnings_per_share")

pasta_saida.mkdir(parents=True, exist_ok=True)

itrs = []
dfps = []

# 1. Ler todos os arquivos da CVM

for arquivo in sorted(pasta_cvm.glob("*.zip")):

    tipo, _, _, ano = arquivo.stem.split("_")

    nome_csv = f"{tipo}_cia_aberta_DRE_con_{ano}.csv"

    print(f"Processando {nome_csv}")

    with ZipFile(arquivo) as zip_file:
        with zip_file.open(nome_csv) as csv_file:

            df = pd.read_csv(
                csv_file,
                sep=";",
                encoding="latin1",
                dtype={"CD_CONTA": str},
                low_memory=False
            )

    # 2. Filtrar empresas e lucro básico por ação ON

    lpa = df[
        (df["CD_CVM"].isin(codigos_cvm)) &
        (df["ORDEM_EXERC"] == "ÚLTIMO") &
        (df["CD_CONTA"] == "3.99.01.01") &
        (df["DS_CONTA"].str.strip().str.upper() == "ON")
    ].copy()

    # 3. Converter datas

    lpa["DT_INI_EXERC"] = pd.to_datetime(
        lpa["DT_INI_EXERC"]
    )

    lpa["DT_FIM_EXERC"] = pd.to_datetime(
        lpa["DT_FIM_EXERC"]
    )

    lpa["DURACAO"] = (
        lpa["DT_FIM_EXERC"] -
        lpa["DT_INI_EXERC"]
    ).dt.days + 1

    # 4. Não aplicar escala monetária
    # O LPA já está expresso em reais por ação

    lpa = lpa[lpa["MOEDA"] == "REAL"].copy()

    # 5. Separar ITRs e DFPs
    # Manter também os valores acumulados das ITRs

    if tipo == "itr":
        itrs.append(lpa)

    elif tipo == "dfp":

        lpa = lpa[
            lpa["DURACAO"].between(365, 366)
        ]

        dfps.append(lpa)


# 6. Consolidar os dados

itrs = pd.concat(itrs, ignore_index=True)
dfps = pd.concat(dfps, ignore_index=True)

chaves = [
    "CD_CVM",
    "DT_INI_EXERC",
    "DT_FIM_EXERC"
]

itrs = itrs.sort_values("VERSAO").drop_duplicates(
    subset=chaves,
    keep="last"
)

dfps = dfps.sort_values("VERSAO").drop_duplicates(
    subset=chaves,
    keep="last"
)


# 7. Processar cada empresa separadamente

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

    dados_itr = itrs[
        itrs["CD_CVM"] == codigo
    ].copy()

    anual = dfps[
        dfps["CD_CVM"] == codigo
    ].copy()

    # Selecionar os trimestres isolados

    trimestral = dados_itr[
        dados_itr["DURACAO"].between(89, 92)
    ].copy()

    resultado = trimestral[
        ["DT_FIM_EXERC", "VL_CONTA"]
    ].copy()

    # 8. Calcular o quarto trimestre

    for _, linha in anual.iterrows():

        inicio = linha["DT_INI_EXERC"]
        fim = linha["DT_FIM_EXERC"]

        # Encontrar o LPA acumulado de nove meses

        acumulado_9m = dados_itr[
            (dados_itr["DT_INI_EXERC"] == inicio) &
            (dados_itr["DURACAO"].between(273, 276)) &
            (dados_itr["DT_FIM_EXERC"] < fim)
        ]

        if len(acumulado_9m) != 1:
            continue

        fim_9m = acumulado_9m["DT_FIM_EXERC"].iloc[0]

        duracao_4t = (fim - fim_9m).days

        if not 89 <= duracao_4t <= 92:
            continue

        # Aproximação do LPA do quarto trimestre

        lpa_4t = (
            linha["VL_CONTA"] -
            acumulado_9m["VL_CONTA"].iloc[0]
        )

        resultado = pd.concat([
            resultado,
            pd.DataFrame({
                "DT_FIM_EXERC": [fim],
                "VL_CONTA": [lpa_4t]
            })
        ], ignore_index=True)

    # 9. Organizar a série temporal

    resultado = resultado.rename(columns={
        "DT_FIM_EXERC": "DATA",
        "VL_CONTA": "VALOR"
    })

    resultado = resultado.sort_values("DATA")

    resultado = resultado.drop_duplicates(
        subset="DATA",
        keep="last"
    )

    resultado["VALOR"] = resultado["VALOR"].round(8)

    # 10. Exportar o CSV da empresa

    if resultado.empty:
        print(f"{nome}: sem dados disponíveis")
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
