
import requests

from zipfile import is_zipfile

from scripts.config import (
    CVM_INDEXES_DIR,
    END_YEAR
)


BASE_URL = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC"

START_YEARS = {
    "itr": 2011,
    "dfp": 2010
}


def download_indexes():

    CVM_INDEXES_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    for document_type, start_year in START_YEARS.items():

        for year in range(start_year, END_YEAR + 1):

            name = f"{document_type}_cia_aberta_{year}.zip"

            url = (
                f"{BASE_URL}/"
                f"{document_type.upper()}/DADOS/{name}"
            )

            destination = CVM_INDEXES_DIR / name

            if destination.exists() and is_zipfile(destination):

                print(f"{name}: já existe")
                continue

            print(f"Baixando {name}...")

            temporary = destination.with_suffix(".part")

            try:

                response = requests.get(
                    url,
                    timeout=120
                )

                response.raise_for_status()

                temporary.write_bytes(response.content)

                if not is_zipfile(temporary):
                    raise ValueError("Arquivo ZIP inválido")

                temporary.replace(destination)

                print(f"{name}: concluído")

            except Exception as error:

                temporary.unlink(missing_ok=True)

                print(f"{name}: ERRO - {error}")

    print("Downloads concluídos!")


if __name__ == "__main__":
    download_indexes()
