
from zipfile import ZipFile
from io import BytesIO
import xml.etree.ElementTree as ET

def identify_document_type(content: bytes) -> str:

    with ZipFile(BytesIO(content)) as archive:

        types = {
            name.rsplit(".", 1)[-1].upper()
            for name in archive.namelist()
            if name.lower().endswith((".itr", ".dfp"))
        }

    if len(types) != 1:
        raise ValueError(
            f"Tipo de documento não identificado: {types}"
        )

    return types.pop()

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


from decimal import Decimal


STATEMENTS = {
    "BPA": "2",
    "BPP": "3",
    "DRE": "4",
    "DFC": "7"
}

MONETARY_SCALES = {
    1: 1,
    2: 1000
}


def read_financial_metadata(content: bytes) -> dict:

    root = read_metadata(content)

    date = root.findtext(
        "DataReferenciaDocumento"
    )[:10]

    scale = int(
        root.findtext("CodigoEscalaMoeda")
    )

    if scale not in MONETARY_SCALES:
        raise ValueError(
            f"Escala monetária desconhecida: {scale}"
        )

    return {
        "DATE": date,
        "TYPE": identify_document_type(content),
        "MONETARY_SCALE": scale,
        "MONETARY_MULTIPLIER": MONETARY_SCALES[scale]
    }

def read_financial_statement(
    content: bytes,
    statement: str,
    consolidated: bool = True
) -> list:

    statement_code = STATEMENTS[statement.upper()]

    group_code = "2" if consolidated else "1"

    root = read_internal_xml(
        content,
        "InfoFinaDFin.xml"
    )

    records = []

    for element in root:

        plan = element.find("PlanoConta")

        if plan is None:
            continue

        version = plan.find("VersaoPlanoConta")

        if version is None:
            continue

        if version.findtext(
            "CodigoTipoDemonstracaoFinanceira"
        ) != statement_code:
            continue

        if version.findtext(
            "CodigoTipoInformacaoFinanceira"
        ) != group_code:
            continue

        values = {}

        for i in range(1, 13):

            value = element.findtext(f"ValorConta{i}")

            values[i] = (
                Decimal(value)
                if value and value.strip()
                else None
            )

        records.append({
            "ACCOUNT_CODE": plan.findtext("NumeroConta"),
            "ACCOUNT_DESCRIPTION": element.findtext(
                "DescricaoConta1"
            ),
            "IS_DECIMAL": plan.findtext(
                "IndicadorDecimal"
            ) == "true",
            "IS_QUANTITY": plan.findtext(
                "IndicadorQuantidade"
            ) == "true",
            "VALUES": values
        })

    if not records:
        raise ValueError(
            f"Demonstração não encontrada: {statement}"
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
