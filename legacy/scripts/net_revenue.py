
import pandas as pd
import re
from pathlib import Path
from zipfile import ZipFile

empresas = pd.read_csv("dados/empresas.csv")
codigos_cvm = empresas["CD_CVM"].tolist()

pasta_cvm = Path("dados/cvm")
pasta_saida = Path("net_revenue")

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

    # 2. Filtrar empresas e conta contábil

    receita = df[
        (df["CD_CVM"].isin(codigos_cvm)) &
        (df["ORDEM_EXERC"] == "ÚLTIMO") &
        (df["CD_CONTA"] == "3.01")
    ].copy()

    # 3. Converter datas

    receita["DT_INI_EXERC"] = pd.to_datetime(
        receita["DT_INI_EXERC"]
    )

    receita["DT_FIM_EXERC"] = pd.to_datetime(
        receita["DT_FIM_EXERC"]
    )

    receita["DURACAO"] = (
        receita["DT_FIM_EXERC"] -
        receita["DT_INI_EXERC"]
    ).dt.days + 1

    # 4. Converter valores para reais

    receita = receita[
        (receita["MOEDA"] == "REAL") &
        (receita["ESCALA_MOEDA"].isin(["MIL", "UNIDADE"]))
    ].copy()

    receita.loc[
        receita["ESCALA_MOEDA"] == "MIL",
        "VL_CONTA"
    ] *= 1000

    # 5. Separar ITRs e DFPs

    if tipo == "itr":

        receita = receita[
            receita["DURACAO"].between(89, 92)
        ]

        itrs.append(receita)

    elif tipo == "dfp":

        receita = receita[
            receita["DURACAO"].between(365, 366)
        ]

        dfps.append(receita)


# 6. Consolidar os dados

itrs = pd.concat(itrs, ignore_index=True)
dfps = pd.concat(dfps, ignore_index=True)

chaves = [
    "CD_CVM",
    "DT_INI_EXERC",
    "DT_FIM_EXERC"
]

# Manter a versão mais recente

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

    # Identificar o ticker da empresa

    ticker = empresa["Ticker ON"]

    if pd.isna(ticker):
        ticker = empresa["Ticker PN"]

    if pd.isna(ticker):
        ticker = empresa["Ticker Unit"]

    if pd.isna(ticker):
        print(f"{codigo}: ticker não encontrado")
        continue

    # Remover os números finais do ticker
    # PETR3 -> PETR
    # B3SA3 -> B3SA

    ticker = str(ticker).split(",")[0].strip()
    nome = re.sub(r"\d+$", "", ticker)

    trimestral = itrs[
        itrs["CD_CVM"] == codigo
    ].copy()

    anual = dfps[
        dfps["CD_CVM"] == codigo
    ].copy()

    resultado = trimestral[
        ["DT_FIM_EXERC", "VL_CONTA"]
    ].copy()

    # 8. Calcular o quarto trimestre

    for _, linha in anual.iterrows():

        inicio = linha["DT_INI_EXERC"]
        fim = linha["DT_FIM_EXERC"]

        primeiros_trimestres = trimestral[
            (trimestral["DT_INI_EXERC"] >= inicio) &
            (trimestral["DT_FIM_EXERC"] < fim)
        ].sort_values("DT_INI_EXERC")

        # Verificar se existem três trimestres

        if len(primeiros_trimestres) != 3:
            continue

        # Verificar se os períodos são consecutivos

        proximo_inicio = inicio
        valido = True

        for _, trimestre in primeiros_trimestres.iterrows():

            if trimestre["DT_INI_EXERC"] != proximo_inicio:
                valido = False
                break

            proximo_inicio = (
                trimestre["DT_FIM_EXERC"] +
                pd.Timedelta(days=1)
            )

        if not valido:
            continue

        duracao_4t = (fim - proximo_inicio).days + 1

        if not 89 <= duracao_4t <= 92:
            continue

        receita_4t = (
            linha["VL_CONTA"] -
            primeiros_trimestres["VL_CONTA"].sum()
        )

        resultado = pd.concat([
            resultado,
            pd.DataFrame({
                "DT_FIM_EXERC": [fim],
                "VL_CONTA": [receita_4t]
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
