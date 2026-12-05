import pandas as pd
from zipfile import ZipFile

with ZipFile("dados/cvm/itr_cia_aberta_2015.zip") as arquivo:

    with arquivo.open("itr_cia_aberta_2015.csv") as csv:

        df = pd.read_csv(
            csv,
            sep=";",
            encoding="latin1",
            low_memory=False
        )

print(df.columns.tolist())

print(
    df[df["CD_CVM"] == 9512].to_string(index=False)
)