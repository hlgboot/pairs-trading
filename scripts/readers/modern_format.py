
from zipfile import ZipFile
from io import BytesIO
import xml.etree.ElementTree as ET

from scripts.readers.document import MODERN_XML_PATTERN


from datetime import datetime
from decimal import Decimal


MONETARY_SCALES = {
    1: 1,
    2: 1000
}

STATEMENTS = {
    "BPA": "BalancoPatrimonialAtivo",
    "BPP": "BalancoPatrimonialPassivo",
    "DRE": "DemonstracaoResultado",
    "DFC": "DemonstracaoFluxoCaixa"
}


def parse_numeric(value: str):

    if value is None or not value.strip():
        return None

    value = value.strip()
    value = value.replace(".", "")
    value = value.replace(",", ".")

    return Decimal(value)


def read_financial_metadata(content: bytes) -> dict:

    root = read_financial_data(content)

    date = datetime.strptime(
        root.findtext("DataReferencia"),
        "%d/%m/%Y"
    ).date().isoformat()

    scale = int(root.findtext("EscalaMoeda"))

    if scale not in MONETARY_SCALES:
        raise ValueError(
            f"Escala monetária desconhecida: {scale}"
        )

    if root.findtext("Moeda") != "1":
        raise ValueError("Moeda diferente de real")

    if root.tag == "DadosITR":

        document_type = "ITR"

    elif root.tag == "DadosDFP":

        document_type = "DFP"

    else:

        raise ValueError(
            f"Tipo de documento desconhecido: {root.tag}"
        )

    return {
        "DATE": date,
        "TYPE": document_type,
        "MONETARY_SCALE": scale,
        "MONETARY_MULTIPLIER": MONETARY_SCALES[scale]
    }


def read_financial_statement(
    content: bytes,
    statement: str,
    consolidated: bool = True
) -> list:

    root = read_financial_data(content)

    statement_name = STATEMENTS[statement.upper()]

    group = (
        "DfConsolidadas"
        if consolidated
        else "DfIndividuais"
    )

    element = root.find(
        f"Formulario/{group}/{statement_name}"
    )

    if element is None:
        raise ValueError(
            f"Demonstração não encontrada: {statement}"
        )

    records = []

    for account in element.findall(".//Conta"):

        values = {
            child.tag: parse_numeric(child.text)
            for child in account
            if child.tag not in {
                "CodigoConta",
                "DescricaoConta",
                "ContaFixa",
                "Metodo"
            }
        }

        records.append({
            "ACCOUNT_CODE": account.findtext(
                "CodigoConta"
            ),
            "ACCOUNT_DESCRIPTION": account.findtext(
                "DescricaoConta"
            ),
            "METHOD": account.findtext("Metodo"),
            "VALUES": values
        })

    if not records:
        raise ValueError(
            f"Demonstração vazia: {statement}"
        )

    return records


def find_account(records: list, code: str) -> dict:

    matches = [
        record for record in records
        if record["ACCOUNT_CODE"] == code
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Conta {code}: {len(matches)} ocorrências"
        )

    return matches[0]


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
