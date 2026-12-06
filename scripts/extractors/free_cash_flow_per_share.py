
import unicodedata

from decimal import Decimal

from scripts.readers.document import identify_format

from scripts.readers import (
    cvmwin_format,
    legacy_format,
    modern_format
)

from scripts.extractors.number_of_shares import (
    extract_number_of_shares
)


CAPEX_DESCRIPTIONS = {
    "aquisicoes de ativos imobilizados e intangiveis",
    "aquisicao de ativos imobilizados e intangiveis",
    "aquisicoes de imobilizados e intangiveis",
    "aquisicao de imobilizados e intangiveis",
    "aquisicoes de imobilizado e intangivel",
    "aquisicao de imobilizado e intangivel",
    "aquisicao de ativo imobilizado",
    "aquisicao de imobilizado",
    "aquisicao de intangivel",
    "aquisicao de ativo intangivel",
    "aquisicoes de imobilizado",
    "aquisicoes de intangivel"
}


def normalize_description(description: str) -> str:

    text = unicodedata.normalize(
        "NFKD",
        description or ""
    )

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    return " ".join(text.lower().split())


def find_capex(records: list, prefix: str) -> list:

    matches = []

    for record in records:

        code = record["ACCOUNT_CODE"] or ""

        code = cvmwin_format.normalize_account_code(code)

        if not code.startswith(prefix + "."):
            continue

        description = normalize_description(
            record["ACCOUNT_DESCRIPTION"]
        )

        if description in CAPEX_DESCRIPTIONS:
            matches.append(record)

    # Evita contabilizar simultaneamente
    # uma conta e suas subcontas.

    selected = []

    for record in matches:

        code = cvmwin_format.normalize_account_code(
            record["ACCOUNT_CODE"]
        )

        has_parent = any(
            code.startswith(
                cvmwin_format.normalize_account_code(
                    other["ACCOUNT_CODE"]
                ) + "."
            )
            for other in matches
            if other is not record
        )

        if not has_parent:
            selected.append(record)

    return selected


def empty_result(metadata, document_format):

    return {
        "DATE": metadata["DATE"],
        "TYPE": metadata["TYPE"],
        "OPERATING_CASH_FLOW_ACCUMULATED": None,
        "CAPEX_ACCUMULATED": None,
        "FREE_CASH_FLOW_ACCUMULATED": None,
        "CAPEX_ACCOUNTS": None,
        "CAPEX_DESCRIPTIONS": None,
        "OUTSTANDING_SHARES": None,
        "FCF_PER_SHARE_ACCUMULATED": None,
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "STATUS": None,
        "FORMAT": document_format
    }


def extract_cvmwin(content: bytes) -> dict:

    metadata = cvmwin_format.read_metadata(content)

    metadata["TYPE"] = (
        cvmwin_format.identify_document_type(content)
    )

    result = empty_result(metadata, "cvmwin")

    document_type = metadata["TYPE"]

    filename = f"{document_type}CDFCE.001"

    if filename not in cvmwin_format.list_internal_files(
        content
    ):

        result["STATUS"] = "DFC_NOT_FOUND"

        return result

    records = cvmwin_format.read_financial_statement(
        content,
        "DFCE",
        consolidated=True
    )

    matches = [
        record for record in records
        if cvmwin_format.normalize_account_code(
            record["ACCOUNT_CODE"]
        ) == "4.01"
    ]

    if len(matches) != 1:
        raise ValueError(
            "Conta de FCO não identificada"
        )

    field = 1 if document_type == "ITR" else 2

    return extract_values(
        result,
        records,
        matches[0],
        field,
        "4.02",
        metadata["MONETARY_MULTIPLIER"]
    )


def extract_xml(content: bytes, document_format: str) -> dict:

    reader = (
        legacy_format
        if document_format == "legacy"
        else modern_format
    )

    metadata = reader.read_financial_metadata(content)

    result = empty_result(metadata, document_format)

    document_type = metadata["TYPE"]

    records = reader.read_financial_statement(
        content,
        "DFC",
        consolidated=True
    )

    operating_record = reader.find_account(
        records,
        "6.01"
    )

    if document_format == "legacy":

        field = 4 if document_type == "ITR" else 1

    else:

        field = (
            "AcumuladoAtualExercicio"
            if document_type == "ITR"
            else "UltimoExercicio"
        )

    return extract_values(
        result,
        records,
        operating_record,
        field,
        "6.02",
        metadata["MONETARY_MULTIPLIER"]
    )


def extract_values(
    result,
    records,
    operating_record,
    field,
    investment_prefix,
    multiplier
):

    operating = operating_record["VALUES"][field]

    if operating is None:

        result["STATUS"] = "FCO_NOT_FOUND"

        return result

    operating = Decimal(operating) * multiplier

    result["OPERATING_CASH_FLOW_ACCUMULATED"] = operating

    capex_records = find_capex(
        records,
        investment_prefix
    )

    if not capex_records:

        result["STATUS"] = "CAPEX_NOT_IDENTIFIED"

        return result

    values = [
        record["VALUES"][field]
        for record in capex_records
    ]

    if any(value is None for value in values):

        result["STATUS"] = "CAPEX_VALUE_MISSING"

        return result

    # As aquisições de ativos devem representar
    # saídas de caixa.

    if any(value > 0 for value in values):

        result["STATUS"] = "CAPEX_SIGN_UNEXPECTED"

        return result

    capex = -sum(
        Decimal(value) for value in values
    ) * multiplier

    result["CAPEX_ACCUMULATED"] = capex

    result["FREE_CASH_FLOW_ACCUMULATED"] = (
        operating - capex
    )

    result["CAPEX_ACCOUNTS"] = "; ".join(
        record["ACCOUNT_CODE"]
        for record in capex_records
    )

    result["CAPEX_DESCRIPTIONS"] = "; ".join(
        record["ACCOUNT_DESCRIPTION"]
        for record in capex_records
    )

    result["STATUS"] = "SUCCESS"

    return result


def extract_free_cash_flow_per_share(content: bytes) -> dict:

    document_format = identify_format(content)

    if document_format == "cvmwin":

        result = extract_cvmwin(content)

    elif document_format in {"legacy", "modern"}:

        result = extract_xml(
            content,
            document_format
        )

    else:

        raise NotImplementedError(
            f"Formato não implementado: {document_format}"
        )

    shares = extract_number_of_shares(content)

    if shares["DATE"] != result["DATE"]:
        raise ValueError(
            "Datas do fluxo de caixa e do capital divergentes"
        )

    outstanding = shares["OUTSTANDING_SHARES"]

    if outstanding <= 0:
        raise ValueError(
            "Quantidade de ações inválida"
        )

    result["OUTSTANDING_SHARES"] = outstanding

    free_cash_flow = result["FREE_CASH_FLOW_ACCUMULATED"]

    if free_cash_flow is not None:

        result["FCF_PER_SHARE_ACCUMULATED"] = (
            free_cash_flow / Decimal(outstanding)
        )

    return result
