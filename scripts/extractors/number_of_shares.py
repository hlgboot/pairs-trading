
from datetime import datetime
import xml.etree.ElementTree as ET
from scripts.readers import cvmwin_format

from scripts.readers.document import identify_format
from scripts.readers import legacy_format
from scripts.readers import modern_format


SHARE_SCALES = {
    1: 1,
    2: 1000
}


LEGACY_FIELDS = {
    "COMMON_SHARES": "QuantidadeAcaoOrdinariaCapitalIntegralizado",
    "PREFERRED_SHARES": "QuantidadeAcaoPreferencialCapitalIntegralizado",
    "TOTAL_SHARES": "QuantidadeTotalAcaoCapitalIntegralizado",
    "TREASURY_COMMON": "QuantidadeAcaoOrdinariaTesouraria",
    "TREASURY_PREFERRED": "QuantidadeAcaoPreferencialTesouraria",
    "TREASURY_TOTAL": "QuantidadeTotalAcaoTesouraria"
}


MODERN_FIELDS = {
    "COMMON_SHARES": "CaptalIntegralizado/Ordinarias",
    "PREFERRED_SHARES": "CaptalIntegralizado/Preferenciais",
    "TOTAL_SHARES": "CaptalIntegralizado/QtdeTotalAcoes",
    "TREASURY_COMMON": "Tesouraria/Ordinarias",
    "TREASURY_PREFERRED": "Tesouraria/Preferenciais",
    "TREASURY_TOTAL": "Tesouraria/QtdeTotalAcoes"
}


def extract_fields(
    element: ET.Element,
    fields: dict
) -> dict:

    result = {}

    for key, tag in fields.items():

        value = element.findtext(tag)

        if value is None:
            raise ValueError(f"Campo ausente: {tag}")

        result[key] = int(value)

    return result


def extract_cvmwin(content: bytes):

    metadata = cvmwin_format.read_metadata(content)

    capital = cvmwin_format.read_capital(content)

    capital.pop("LAYOUT")

    return (
        capital,
        metadata["QUANTITY_SCALE"],
        metadata["DATE"]
    )


def extract_legacy(content: bytes) -> tuple:

    metadata = legacy_format.read_metadata(content)

    scale = int(
        metadata.findtext("CodigoEscalaQuantidade")
    )

    date = metadata.findtext(
        "DataReferenciaDocumento"
    )[:10]

    capital = legacy_format.read_internal_xml(
        content,
        "ComposicaoCapitalSocialDemonstracaoFinanceiraNegocios.xml"
    )

    records = capital.findall(
        ".//ComposicaoCapitalSocialDemonstracaoFinanceira"
    )

    if len(records) != 1:
        raise ValueError(
            f"Quantidade inesperada de registros: {len(records)}"
        )

    result = extract_fields(
        records[0],
        LEGACY_FIELDS
    )

    return result, scale, date


def extract_modern(content: bytes) -> tuple:

    data = modern_format.read_financial_data(content)

    scale = int(
        data.findtext("EscalaQtdAcoes")
    )

    date = datetime.strptime(
        data.findtext("DataReferencia"),
        "%d/%m/%Y"
    ).strftime("%Y-%m-%d")

    capital = data.find(
        "Formulario/DadosEmpresa/ComposicaoCapital"
    )

    if capital is None:
        raise ValueError("Composição do capital não encontrada")

    result = extract_fields(
        capital,
        MODERN_FIELDS
    )

    return result, scale, date


def extract_number_of_shares(content: bytes) -> dict:

    document_format = identify_format(content)

    if document_format == "legacy":

        result, scale, date = extract_legacy(content)

    elif document_format == "modern":

        result, scale, date = extract_modern(content)

    elif document_format == "cvmwin":

        result, scale, date = extract_cvmwin(content)

    else:

        raise ValueError(
            f"Formato não suportado: {document_format}"
        )


    if scale not in SHARE_SCALES:
        raise ValueError(f"Escala desconhecida: {scale}")

    multiplier = SHARE_SCALES[scale]

    for key in result:
        result[key] *= multiplier

    result["OUTSTANDING_SHARES"] = (
        result["TOTAL_SHARES"] -
        result["TREASURY_TOTAL"]
    )

    result["DATE"] = date
    result["ORIGINAL_SCALE"] = scale
    result["FORMAT"] = document_format

    return result
