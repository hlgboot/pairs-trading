
from zipfile import ZipFile
from io import BytesIO
import xml.etree.ElementTree as ET


def read_metadata(content: bytes) -> ET.Element:

    with ZipFile(BytesIO(content)) as archive:

        name = next(
            (
                name for name in archive.namelist()
                if name.endswith((
                    "FormularioDemonstracaoFinanceiraITR.xml",
                    "FormularioDemonstracaoFinanceiraDFP.xml"
                ))
            ),
            None
        )

        if name is None:
            raise ValueError("XML de metadados não encontrado")

        return ET.fromstring(archive.read(name))


def read_internal_xml(
    content: bytes,
    xml_name: str
) -> ET.Element:

    with ZipFile(BytesIO(content)) as archive:

        document_name = next(
            (
                name for name in archive.namelist()
                if name.lower().endswith((".itr", ".dfp"))
            ),
            None
        )

        if document_name is None:
            raise ValueError("Arquivo ITR/DFP interno não encontrado")

        document_content = archive.read(document_name)

        with ZipFile(BytesIO(document_content)) as internal:

            name = next(
                (
                    name for name in internal.namelist()
                    if name.endswith(xml_name)
                ),
                None
            )

            if name is None:
                raise ValueError(f"XML interno não encontrado: {xml_name}")

            return ET.fromstring(internal.read(name))
