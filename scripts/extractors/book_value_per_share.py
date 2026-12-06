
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


def extract_cvmwin(content: bytes) -> dict:

    metadata = cvmwin_format.read_metadata(content)

    document_type = cvmwin_format.identify_document_type(
        content
    )

    records = cvmwin_format.read_financial_statement(
        content,
        "BPPE",
        consolidated=True
    )

    matches = [
        record for record in records
        if record["ACCOUNT_DESCRIPTION"].strip().casefold()
        == "patrimônio líquido"
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Contas de patrimônio líquido: {len(matches)}"
        )

    record = matches[0]

    index = 0 if document_type == "ITR" else 2

    multiplier = metadata["MONETARY_MULTIPLIER"]

    equity = record["VALUES"][index] * multiplier

    return {
        "DATE": metadata["DATE"],
        "TYPE": document_type,
        "EQUITY_PARENT": equity,
        "ACCOUNT_CODE": record["ACCOUNT_CODE"],
        "ACCOUNT_DESCRIPTION": record["ACCOUNT_DESCRIPTION"],
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "FORMAT": "cvmwin"
    }


def extract_xml(content: bytes, document_format: str) -> dict:

    reader = (
        legacy_format
        if document_format == "legacy"
        else modern_format
    )

    metadata = reader.read_financial_metadata(content)

    document_type = metadata["TYPE"]

    records = reader.read_financial_statement(
        content,
        "BPP",
        consolidated=True
    )

    equity_record = reader.find_account(
        records,
        "2.03"
    )

    description = (
        equity_record["ACCOUNT_DESCRIPTION"] or ""
    ).strip().casefold()

    if description not in {
        "patrimônio líquido consolidado",
        "patrimônio líquido"
    }:
        raise ValueError(
            f"Conta de PL não reconhecida: {description}"
        )

    minority_record = reader.find_account(
        records,
        "2.03.09"
    )

    minority_description = (
        minority_record["ACCOUNT_DESCRIPTION"] or ""
    ).strip().casefold()

    if not any(term in minority_description for term in (
        "não controladores",
        "minoritári"
    )):
        raise ValueError(
            "Conta de não controladores não reconhecida"
        )

    if document_format == "legacy":

        field = 2 if document_type == "ITR" else 1

    else:

        field = (
            "TrimestreAtual"
            if document_type == "ITR"
            else "UltimoExercicio"
        )

    multiplier = metadata["MONETARY_MULTIPLIER"]

    equity = (
        equity_record["VALUES"][field] * multiplier
    )

    minority = (
        minority_record["VALUES"][field] * multiplier
    )

    return {
        "DATE": metadata["DATE"],
        "TYPE": document_type,
        "EQUITY_CONSOLIDATED": equity,
        "NON_CONTROLLING_INTEREST": minority,
        "EQUITY_PARENT": equity - minority,
        "ACCOUNT_CODE": equity_record["ACCOUNT_CODE"],
        "ACCOUNT_DESCRIPTION": equity_record["ACCOUNT_DESCRIPTION"],
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "FORMAT": document_format
    }


def extract_book_value_per_share(content: bytes) -> dict:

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
            "Datas do patrimônio e do capital divergentes"
        )

    outstanding = shares["OUTSTANDING_SHARES"]

    if outstanding <= 0:
        raise ValueError(
            "Quantidade de ações inválida"
        )

    result["OUTSTANDING_SHARES"] = outstanding

    result["BOOK_VALUE_PER_SHARE"] = (
        Decimal(result["EQUITY_PARENT"])
        / Decimal(outstanding)
    )

    return result
