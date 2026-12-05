
from zipfile import ZipFile
from io import BytesIO
import xml.etree.ElementTree as ET

from scripts.readers.document import MODERN_XML_PATTERN


def read_document(content: bytes) -> ET.Element:

    with ZipFile(BytesIO(content)) as archive:

        name = next(
            (
                name for name in archive.namelist()
                if MODERN_XML_PATTERN.search(name)
            ),
            None
        )

        if name is None:
            raise ValueError("XML financeiro não encontrado")

        return ET.fromstring(archive.read(name))


def read_financial_data(content: bytes) -> ET.Element:

    root = read_document(content)

    for tag in ("DadosITR", "DadosDFP"):

        data = root.find(tag)

        if data is not None:
            return data

    raise ValueError("Dados financeiros não encontrados")
