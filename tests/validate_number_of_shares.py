
import pandas as pd

from zipfile import ZipFile

from scripts.config import (
    FIXTURES_DIR,
    CVM_INDEXES_DIR
)

from scripts.extractors.number_of_shares import (
    extract_number_of_shares
)


FIELDS = {
    "COMMON_SHARES": "QT_ACAO_ORDIN_CAP_INTEGR",
    "PREFERRED_SHARES": "QT_ACAO_PREF_CAP_INTEGR",
    "TOTAL_SHARES": "QT_ACAO_TOTAL_CAP_INTEGR",
    "TREASURY_COMMON": "QT_ACAO_ORDIN_TESOURO",
    "TREASURY_PREFERRED": "QT_ACAO_PREF_TESOURO",
    "TREASURY_TOTAL": "QT_ACAO_TOTAL_TESOURO"
}


def main():

    file = FIXTURES_DIR / "PETR_ITR_2025_1T"

    original = extract_number_of_shares(
        file.read_bytes()
    )

    with ZipFile(
        CVM_INDEXES_DIR / "itr_cia_aberta_2025.zip"
    ) as archive:

        with archive.open(
            "itr_cia_aberta_composicao_capital_2025.csv"
        ) as csv_file:

            df = pd.read_csv(
                csv_file,
                sep=";",
                encoding="latin1",
                dtype={"CNPJ_CIA": str}
            )

    df = df[
        (
            df["CNPJ_CIA"].str.replace(
                r"\D", "", regex=True
            ) == "33000167000101"
        ) &
        (df["DT_REFER"] == "2025-03-31")
    ]

    if df.empty:
        raise ValueError("Registro não encontrado")

    record = df.sort_values("VERSAO").iloc[-1]

    print("\nVALIDAÇÃO DA COMPOSIÇÃO DO CAPITAL\n")

    for key, column in FIELDS.items():

        xml_value = original[key]
        csv_value = int(record[column])

        assert xml_value == csv_value, (
            f"Divergência em {key}: "
            f"XML={xml_value}, CSV={csv_value}"
        )

        print(f"{key}: {xml_value} - OK")

    print("\nTodos os campos foram validados!")


if __name__ == "__main__":
    main()
