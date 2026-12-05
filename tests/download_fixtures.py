
import pandas as pd
import requests

from pathlib import Path
from zipfile import ZipFile, is_zipfile
from io import BytesIO

pasta = Path("dados/teste")
pasta.mkdir(parents=True, exist_ok=True)

testes = [
    ("dfp", 2025, 9512, "2025-12-31", "PETR_DFP_2025")
]

for tipo, ano, codigo, data, nome in testes:

    arquivo_zip = Path(
        f"dados/cvm/{tipo}_cia_aberta_{ano}.zip"
    )

    with ZipFile(arquivo_zip) as arquivo:

        with arquivo.open(
            f"{tipo}_cia_aberta_{ano}.csv"
        ) as csv:

            df = pd.read_csv(
                csv,
                sep=";",
                encoding="latin1",
                low_memory=False
            )

    registros = df[
        (df["CD_CVM"] == codigo) &
        (df["DT_REFER"] == data)
    ]

    if registros.empty:
        print(f"{nome}: documento não encontrado")
        continue

    registro = registros.sort_values(
        "VERSAO"
    ).iloc[-1]

    url = registro["LINK_DOC"].replace(
        "http://", "https://", 1
    )

    print(f"\nBaixando {nome}...")
    print("Empresa:", registro["DENOM_CIA"])
    print("URL:", url)

    try:

        response = requests.get(url, timeout=120)
        response.raise_for_status()

        if not is_zipfile(BytesIO(response.content)):
            print("Resposta não é um ZIP válido")
            continue

        destino = pasta / nome
        destino.write_bytes(response.content)

        print("Arquivo salvo:", destino)
        print("Tamanho:", len(response.content), "bytes")

    except Exception as erro:

        print(f"Erro: {erro}")
