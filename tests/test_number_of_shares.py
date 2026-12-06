
from scripts.config import FIXTURES_DIR

from scripts.extractors.number_of_shares import (
    extract_number_of_shares
)


FILES = [
    # CVMWIN
    "PETR_ITR_2000_1T",
    "PETR_ITR_2005_1T",
    "PETR_ITR_2008_1T",
    "PETR_ITR_2009_1T",
    "PETR_ITR_2010_1T",
    "PETR_DFP_2007",

    # Legacy
    "PETR_ITR_2015_1T",
    "PETR_DFP_2015",
    "BBAS_ITR_2015_1T",

    # Modern
    "PETR_ITR_2025_1T",
    "PETR_DFP_2025"
]


def main():

    for name in FILES:

        print("\n" + "=" * 60)
        print(name)
        print("=" * 60)

        file = FIXTURES_DIR / name

        result = extract_number_of_shares(
            file.read_bytes()
        )

        for key, value in result.items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
