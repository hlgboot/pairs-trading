
from scripts.config import FIXTURES_DIR
from scripts.readers import legacy_format
from scripts.readers import modern_format
from xml.etree import ElementTree as ET


def inspect_legacy():

    content = (
        FIXTURES_DIR / "PETR_ITR_2015_1T"
    ).read_bytes()

    files = [
        "InfoFinaDFin.xml",
        "InformacaoFinanceiraDemonstracaoFinanceira.xml",
        "PeriodoDemonstracaoFinanceira.xml"
    ]

    for filename in files:

        print("\n" + "=" * 60)
        print(filename)

        try:

            root = legacy_format.read_internal_xml(
                content,
                filename
            )

            print("ROOT:", root.tag)
            print("REGISTROS:", len(root))

            for element in list(root)[:3]:

                print(
                    ET.tostring(
                        element,
                        encoding="unicode"
                    )[:3000]
                )

        except Exception as error:

            print("ERRO:", error)


def inspect_modern():

    content = (
        FIXTURES_DIR / "PETR_ITR_2025_1T"
    ).read_bytes()

    root = modern_format.read_financial_data(
        content
    )

    consolidated = root.find(
        "Formulario/DfConsolidadas"
    )

    if consolidated is None:

        print("Demonstrações consolidadas não localizadas")

        print("Estrutura do formulário:")

        formulario = root.find("Formulario")

        if formulario is not None:

            for child in formulario:

                print(child.tag)

        return

    for statement in consolidated:

        print("\n" + "=" * 60)
        print("DEMONSTRAÇÃO:", statement.tag)

        accounts = statement.findall(".//Conta")

        print("CONTAS:", len(accounts))

        for account in accounts[:3]:

            print(
                ET.tostring(
                    account,
                    encoding="unicode"
                )[:3000]
            )


if __name__ == "__main__":

    print("\nLEGACY")
    inspect_legacy()

    print("\nMODERN")
    inspect_modern()
