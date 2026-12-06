
from scripts.config import FIXTURES_DIR

from scripts.extractors.free_cash_flow_per_share import (
    extract_free_cash_flow_per_share
)


FILES = [
    "PETR_ITR_2000_1T",
    "PETR_ITR_2005_1T",
    "PETR_ITR_2008_1T",
    "PETR_ITR_2009_1T",
    "PETR_ITR_2010_1T",
    "PETR_DFP_2007",
    "PETR_ITR_2015_1T",
    "PETR_DFP_2015",
    "PETR_ITR_2025_1T",
    "PETR_DFP_2025"
]


def main():

    for name in FILES:

        print("\n" + "=" * 60)
        print(name)
        print("=" * 60)

        content = (FIXTURES_DIR / name).read_bytes()

        result = extract_free_cash_flow_per_share(
            content
        )

        for key, value in result.items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
