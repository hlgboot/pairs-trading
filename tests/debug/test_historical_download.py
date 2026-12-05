
import requests

from zipfile import ZipFile, is_zipfile
from io import BytesIO

from scripts.config import FIXTURES_DIR


BASE_URL = (
    "https://siteempresas.bovespa.com.br/dxw/download.asp"
)

DATES = [
    "31/03/2000",
    "31/03/2005",
    "31/03/2008",
    "31/03/2009",
    "31/03/2010"
]


for date in DATES:

    print("\n" + "=" * 60)
    print(date)
    print("=" * 60)

    url = (
        f"{BASE_URL}"
        f"?moeda=L"
        f"&tipo=1"
        f"&data={date}"
        f"&razao=PETROLEO%A0BRASILEIRO%A0S.A.%A0PETROBRAS"
        f"&site=C"
        f"&ccvm=009512"
    )

    try:

        response = requests.get(
            url,
            timeout=120
        )

        response.raise_for_status()

        content = response.content

        print("Arquivo:", response.headers.get(
            "Content-Disposition"
        ))

        print("Tamanho:", len(content))
        print("ZIP válido:", is_zipfile(BytesIO(content)))

        if not is_zipfile(BytesIO(content)):
            continue

        with ZipFile(BytesIO(content)) as archive:

            for info in archive.infolist():

                if info.filename.lower().endswith(".001"):

                    print(
                        info.filename,
                        info.file_size,
                        "Criptografado:",
                        bool(info.flag_bits & 1)
                    )

        year = date[-4:]

        destination = (
            FIXTURES_DIR / f"PETR_ITR_{year}_1T"
        )

        destination.write_bytes(content)

        print("Salvo:", destination.name)

    except Exception as error:

        print("Erro:", error)
