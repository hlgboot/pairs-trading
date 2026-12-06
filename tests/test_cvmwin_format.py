
from scripts.config import FIXTURES_DIR
from scripts.readers.document import identify_format
from scripts.readers import cvmwin_format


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

        path = FIXTURES_DIR / filename

        content = path.read_bytes()

        document_format = identify_format(content)

        assert document_format == "cvmwin"

        document_type = (
            cvmwin_format.identify_document_type(content)
        )

        records = cvmwin_format.read_statement(
            content,
            "DERE"
        )

        print("\n" + "=" * 60)
        print("Documento:", filename)
        print("Formato:", document_format)
        print("Tipo:", document_type)
        print("Registros DRE:", len(records))

        print("\nPrimeiros registros:")

        for record in records[:5]:

            print(len(record), repr(record))

        print("\nComprimentos dos registros:")

        print(sorted({
            len(record)
            for record in records
        }))


if __name__ == "__main__":
    main()
