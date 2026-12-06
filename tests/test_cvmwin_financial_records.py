
from scripts.config import FIXTURES_DIR
from scripts.readers.cvmwin_format import (
    read_financial_statement
)


FIXTURES = [
    "PETR_ITR_2000_1T",
    "PETR_ITR_2005_1T",
    "PETR_ITR_2008_1T",
    "PETR_ITR_2009_1T",
    "PETR_ITR_2010_1T",
    "PETR_DFP_2007"
]


def main():

    for filename in FIXTURES:

        content = (
            FIXTURES_DIR / filename
        ).read_bytes()

        print("\n" + "=" * 60)
        print(filename)

        for statement in ("DERE", "BPAE", "BPPE"):

            print("\nDemonstração:", statement)

            try:

                records = read_financial_statement(
                    content,
                    statement
                )

                print("Registros:", len(records))

                for record in records[:5]:

                    print(record)

            except Exception as error:

                print("ERRO:", error)


if __name__ == "__main__":
    main()
