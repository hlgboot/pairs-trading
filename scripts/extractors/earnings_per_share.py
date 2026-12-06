
from scripts.readers.document import identify_format

from scripts.readers import (
    cvmwin_format,
    legacy_format,
    modern_format
)


def empty_result(date, document_type, document_format):

    return {
        "DATE": date,
        "TYPE": document_type,
        "EPS_COMMON_QUARTERLY": None,
        "EPS_COMMON_ACCUMULATED": None,
        "EPS_PREFERRED_QUARTERLY": None,
        "EPS_PREFERRED_ACCUMULATED": None,
        "EPS_GENERAL_QUARTERLY": None,
        "EPS_GENERAL_ACCUMULATED": None,
        "FORMAT": document_format
    }


def extract_cvmwin(content: bytes) -> dict:

    metadata = cvmwin_format.read_metadata(content)

    document_type = cvmwin_format.identify_document_type(
        content
    )

    result = empty_result(
        metadata["DATE"],
        document_type,
        "cvmwin"
    )

    result.update(
        cvmwin_format.read_earnings_per_share(content)
    )

    return result


def extract_xml(content: bytes, document_format: str) -> dict:

    reader = (
        legacy_format
        if document_format == "legacy"
        else modern_format
    )

    metadata = reader.read_financial_metadata(content)

    date = metadata["DATE"]

    document_type = metadata["TYPE"]

    result = empty_result(
        date,
        document_type,
        document_format
    )

    records = reader.read_financial_statement(
        content,
        "DRE",
        consolidated=True
    )

    accounts = {
        "COMMON": "3.99.01.01",
        "PREFERRED": "3.99.01.02"
    }

    for share_type, code in accounts.items():

        matches = [
            record for record in records
            if record["ACCOUNT_CODE"] == code
        ]

        if not matches:
            continue

        if len(matches) != 1:
            raise ValueError(
                f"Conta de LPA duplicada: {code}"
            )

        record = matches[0]

        description = (
            record["ACCOUNT_DESCRIPTION"] or ""
        ).strip().upper()

        expected = (
            "ON" if share_type == "COMMON" else "PN"
        )

        if description != expected:
            continue

        values = record["VALUES"]

        if document_format == "legacy":

            if document_type == "ITR":

                accumulated = values[4]

                quarterly = (
                    accumulated
                    if date[5:] == "03-31"
                    else values[2]
                )

            else:

                quarterly = None

                accumulated = values[1]

        else:

            if document_type == "ITR":

                quarterly = values["TrimestreAtual"]

                accumulated = values[
                    "AcumuladoExercicioAtual"
                ]

            else:

                quarterly = None

                accumulated = values["UltimoExercicio"]

        result[f"EPS_{share_type}_QUARTERLY"] = quarterly

        result[f"EPS_{share_type}_ACCUMULATED"] = accumulated

    return result


def extract_earnings_per_share(content: bytes) -> dict:

    document_format = identify_format(content)

    if document_format == "cvmwin":
        return extract_cvmwin(content)

    elif document_format in {"legacy", "modern"}:
        return extract_xml(content, document_format)

    raise NotImplementedError(
        f"Formato não implementado: {document_format}"
    )
