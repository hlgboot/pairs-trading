
from scripts.readers.document import identify_format
from scripts.readers import cvmwin_format
from scripts.readers import legacy_format
from scripts.readers import modern_format

def extract_cvmwin(content: bytes) -> dict:

    metadata = cvmwin_format.read_metadata(content)

    document_type = (
        cvmwin_format.identify_document_type(content)
    )

    records = cvmwin_format.read_financial_statement(
        content,
        "DERE",
        consolidated=True
    )

    matches = [
        record
        for record in records
        if cvmwin_format.normalize_account_code(
            record["ACCOUNT_CODE"]
        ) == "3.03"
    ]

    if len(matches) != 1:

        raise ValueError(
            "Conta de receita líquida não identificada"
        )

    record = matches[0]

    multiplier = metadata["MONETARY_MULTIPLIER"]

    values = record["VALUES"]

    if document_type == "ITR":

        quarterly = values[0] * multiplier
        accumulated = values[1] * multiplier

    else:

        quarterly = None
        accumulated = values[2] * multiplier

    return {
        "DATE": metadata["DATE"],
        "TYPE": document_type,
        "NET_REVENUE_QUARTERLY": quarterly,
        "NET_REVENUE_ACCUMULATED": accumulated,
        "ACCOUNT_CODE": record["ACCOUNT_CODE"],
        "ACCOUNT_DESCRIPTION": record[
            "ACCOUNT_DESCRIPTION"
        ],
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "FORMAT": "cvmwin"
    }


def extract_legacy(content: bytes) -> dict:

    metadata = legacy_format.read_financial_metadata(
        content
    )

    records = legacy_format.read_financial_statement(
        content,
        "DRE",
        consolidated=True
    )

    record = legacy_format.find_account(
        records,
        "3.01"
    )

    description = record["ACCOUNT_DESCRIPTION"]

    if description not in {
        "Receita de Venda de Bens e/ou Serviços",
        "Receita Líquida de Vendas e/ou Serviços"
    }:
        raise ValueError(
            f"Conta de receita não reconhecida: {description}"
        )

    values = record["VALUES"]

    multiplier = metadata["MONETARY_MULTIPLIER"]

    document_type = metadata["TYPE"]

    date = metadata["DATE"]

    if document_type == "ITR":

        accumulated = values[4] * multiplier

        if date[5:10] == "03-31":

            quarterly = accumulated

        else:

            quarterly = values[2] * multiplier

    else:

        quarterly = None

        accumulated = values[1] * multiplier

    return {
        "DATE": date,
        "TYPE": document_type,
        "NET_REVENUE_QUARTERLY": quarterly,
        "NET_REVENUE_ACCUMULATED": accumulated,
        "ACCOUNT_CODE": record["ACCOUNT_CODE"],
        "ACCOUNT_DESCRIPTION": description,
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "FORMAT": "legacy"
    }


def extract_modern(content: bytes) -> dict:

    metadata = modern_format.read_financial_metadata(
        content
    )

    records = modern_format.read_financial_statement(
        content,
        "DRE",
        consolidated=True
    )

    record = modern_format.find_account(
        records,
        "3.01"
    )

    description = record["ACCOUNT_DESCRIPTION"]

    if description not in {
        "Receita de Venda de Bens e/ou Serviços",
        "Receita Líquida de Vendas e/ou Serviços"
    }:
        raise ValueError(
            f"Conta de receita não reconhecida: {description}"
        )

    values = record["VALUES"]

    multiplier = metadata["MONETARY_MULTIPLIER"]

    document_type = metadata["TYPE"]

    if document_type == "ITR":

        quarterly = (
            values["TrimestreAtual"] * multiplier
        )

        accumulated = (
            values["AcumuladoExercicioAtual"] * multiplier
        )

    else:

        quarterly = None

        accumulated = (
            values["UltimoExercicio"] * multiplier
        )

    return {
        "DATE": metadata["DATE"],
        "TYPE": document_type,
        "NET_REVENUE_QUARTERLY": quarterly,
        "NET_REVENUE_ACCUMULATED": accumulated,
        "ACCOUNT_CODE": record["ACCOUNT_CODE"],
        "ACCOUNT_DESCRIPTION": description,
        "ORIGINAL_SCALE": metadata["MONETARY_SCALE"],
        "FORMAT": "modern"
    }


def extract_net_revenue(content: bytes) -> dict:

    document_format = identify_format(content)

    if document_format == "cvmwin":
        return extract_cvmwin(content)

    elif document_format == "legacy":
        return extract_legacy(content)

    elif document_format == "modern":
        return extract_modern(content)

    raise NotImplementedError(
        f"Formato não implementado: {document_format}"
    )
