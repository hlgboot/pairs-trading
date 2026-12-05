
import pandas as pd

from scripts.config import (
    STOCKS_FILE,
    STOCKS_SHEET,
    CVM_REGISTRY_FILE,
    SIMPLIFIED_REGISTRY_FILE,
    METADATA_DIR
)


REGISTRY_COLUMNS = [
    "CD_CVM",
    "CNPJ_CIA",
    "DENOM_SOCIAL",
    "DENOM_COMERC",
    "SIT"
]


def load_registry() -> pd.DataFrame:

    registry = pd.read_csv(
        CVM_REGISTRY_FILE,
        sep=";",
        encoding="latin1",
        dtype={"CNPJ_CIA": str}
    )

    registry = (
        registry[REGISTRY_COLUMNS]
        .drop_duplicates()
        .sort_values("DENOM_SOCIAL")
    )

    return registry


def main():

    portfolio = pd.read_excel(
        STOCKS_FILE,
        sheet_name=STOCKS_SHEET
    )

    registry = load_registry()

    registry.to_csv(
        SIMPLIFIED_REGISTRY_FILE,
        index=False
    )

    candidates = portfolio.merge(
        registry,
        left_on="Ação",
        right_on="DENOM_COMERC",
        how="left"
    )

    matches = (
        candidates.groupby("Ação")["CD_CVM"]
        .nunique()
    )

    candidates["MATCH_COUNT"] = (
        candidates["Ação"].map(matches)
    )

    candidates["MATCH_STATUS"] = (
        candidates["MATCH_COUNT"].map(
            lambda count:
                "NOT_FOUND" if count == 0
                else "UNIQUE" if count == 1
                else "AMBIGUOUS"
        )
    )

    destination = (
        METADATA_DIR / "company_candidates.csv"
    )

    candidates.to_csv(
        destination,
        index=False
    )

    print("\nRESULTADO DAS ASSOCIAÇÕES\n")

    print(f"Correspondência única: {(matches == 1).sum()}")
    print(f"Correspondência ambígua: {(matches > 1).sum()}")
    print(f"Não encontradas: {(matches == 0).sum()}")

    pending = candidates[
        candidates["MATCH_STATUS"] != "UNIQUE"
    ]

    print("\nEmpresas para revisão:\n")

    print(
        pending[[
            "Ação",
            "CD_CVM",
            "DENOM_SOCIAL",
            "SIT",
            "MATCH_STATUS"
        ]].to_string(index=False)
    )

    print(f"\nCandidatos salvos em: {destination}")


if __name__ == "__main__":
    main()
