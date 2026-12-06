
from zipfile import ZipFile
from io import BytesIO
from pathlib import PurePosixPath


def normalize_name(name: str) -> str:

    return PurePosixPath(
        name.replace("\\", "/")
    ).name.upper()


def list_internal_files(content: bytes) -> list:

    with ZipFile(BytesIO(content)) as archive:

        return [
            normalize_name(name)
            for name in archive.namelist()
            if not name.endswith("/")
        ]


def read_internal_file(
    content: bytes,
    filename: str
) -> bytes:

    filename = filename.upper()

    with ZipFile(BytesIO(content)) as archive:

        matches = [
            name
            for name in archive.namelist()
            if normalize_name(name) == filename
        ]

        if len(matches) != 1:

            raise ValueError(
                f"Arquivo {filename}: "
                f"{len(matches)} ocorrências"
            )

        return archive.read(matches[0])


def read_records(
    content: bytes,
    filename: str
) -> list:

    raw_data = read_internal_file(
        content,
        filename
    )

    return [
        line.decode("latin1")
        for line in raw_data.splitlines()
        if line.strip()
    ]


def identify_document_type(content: bytes) -> str:

    names = list_internal_files(content)

    types = [
        document_type
        for document_type in ("ITR", "DFP")
        if f"{document_type}HDR.001" in names
    ]

    if len(types) != 1:

        raise ValueError(
            "Tipo de documento CVMWIN indefinido"
        )

    return types[0]


def read_header(content: bytes) -> list:

    document_type = identify_document_type(
        content
    )

    return read_records(
        content,
        f"{document_type}HDR.001"
    )


def read_config(content: bytes) -> list:

    return read_records(
        content,
        "CONFIG.001"
    )


def read_statement(
    content: bytes,
    statement: str,
    consolidated: bool = True
) -> list:

    document_type = identify_document_type(
        content
    )

    prefix = "C" if consolidated else ""

    filename = (
        f"{document_type}"
        f"{prefix}"
        f"{statement.upper()}.001"
    )

    return read_records(
        content,
        filename
    )

from datetime import datetime


def parse_financial_record(record: str) -> dict:

    if len(record) < 83:

        raise ValueError(
            f"Registro muito curto: {len(record)}"
        )

    values_length = len(record) - 68

    if values_length % 15 != 0:

        raise ValueError(
            f"Comprimento inválido: {len(record)}"
        )

    values = []

    for position in range(67, len(record) - 1, 15):

        value = record[
            position:position + 15
        ].strip()

        values.append(
            int(value) if value else None
        )

    return {
        "CD_CVM": int(record[0:6]),
        "DATE": datetime.strptime(
            record[6:14],
            "%Y%m%d"
        ).date().isoformat(),
        "ACCOUNT_CODE": record[14:27].strip(),
        "ACCOUNT_DESCRIPTION": record[27:67].strip(),
        "VALUES": values,
        "FLAG": record[-1]
    }


def read_financial_statement(
    content: bytes,
    statement: str,
    consolidated: bool = True
) -> list:

    records = read_statement(
        content,
        statement,
        consolidated
    )

    return [
        parse_financial_record(record)
        for record in records
    ]
def normalize_account_code(code: str) -> str:

    parts = code.strip().split(".")

    while len(parts) > 1 and parts[-1] == "00":

        parts.pop()

    return ".".join(parts)


from decimal import Decimal


SCALES = {
    1: 1,
    2: 1000
}


def read_metadata(content: bytes) -> dict:

    records = read_config(content)

    if len(records) != 1:

        raise ValueError(
            "CONFIG.001 com quantidade "
            "inesperada de registros"
        )

    record = records[0]

    if len(record) < 54:

        raise ValueError(
            "CONFIG.001 incompleto"
        )

    currency = record[31:33].strip()

    if currency != "01":

        raise ValueError(
            f"Moeda não suportada: {currency}"
        )

    monetary_scale = int(record[33:35])
    quantity_scale = int(record[35:37])

    if (
        monetary_scale not in SCALES
        or quantity_scale not in SCALES
    ):

        raise ValueError(
            "Escala desconhecida"
        )

    factor = record[37:54].strip()

    return {
        "CD_CVM": int(record[0:6]),

        "DATE": datetime.strptime(
            record[6:14],
            "%Y%m%d"
        ).date().isoformat(),

        "STATUS": record[14:16],

        "CURRENCY": "BRL",

        "MONETARY_SCALE": monetary_scale,

        "QUANTITY_SCALE": quantity_scale,

        "MONETARY_MULTIPLIER": SCALES[
            monetary_scale
        ],

        "QUANTITY_MULTIPLIER": SCALES[
            quantity_scale
        ],

        "CORRECTION_FACTOR": (
            Decimal(factor.replace(",", "."))
            if factor else None
        )
    }


CAPITAL_LAYOUTS = {
    "ITR": {
        "V5_V7": (628, 643, 658, 990, 1005, 1020),
        "V8_V9": (723, 738, 753, 1085, 1100, 1115)
    },
    "DFP": {
        "V5_V7": (936, 981, 1026, 1071, 1116, 1161),
        "V8_V9": (1031, 1076, 1121, 1166, 1211, 1256)
    }
}


CAPITAL_FIELDS = (
    "COMMON_SHARES",
    "PREFERRED_SHARES",
    "TOTAL_SHARES",
    "TREASURY_COMMON",
    "TREASURY_PREFERRED",
    "TREASURY_TOTAL"
)


def read_capital(content: bytes) -> dict:

    document_type = identify_document_type(content)

    records = read_header(content)

    if len(records) != 1:
        raise ValueError("Cabeçalho HDR inválido")

    record = records[0]

    candidates = []

    for layout, positions in CAPITAL_LAYOUTS[
        document_type
    ].items():

        if len(record) < max(positions) + 15:
            continue

        try:

            values = {
                field: int(
                    record[position:position + 15].strip()
                )
                for field, position in zip(
                    CAPITAL_FIELDS, positions
                )
            }

        except ValueError:
            continue

        if any(value < 0 for value in values.values()):
            continue

        if values["TOTAL_SHARES"] <= 0:
            continue

        if (
            values["COMMON_SHARES"]
            + values["PREFERRED_SHARES"]
            != values["TOTAL_SHARES"]
        ):
            continue

        if (
            values["TREASURY_COMMON"]
            + values["TREASURY_PREFERRED"]
            != values["TREASURY_TOTAL"]
        ):
            continue

        if (
            values["TREASURY_COMMON"]
            > values["COMMON_SHARES"]
            or values["TREASURY_PREFERRED"]
            > values["PREFERRED_SHARES"]
        ):
            continue

        candidates.append((layout, values))

    if len(candidates) != 1:

        raise ValueError(
            "Leiaute de capital social indefinido: "
            f"{len(candidates)} candidatos válidos"
        )

    layout, values = candidates[0]

    return {
        **values,
        "LAYOUT": layout
    }


def read_earnings_per_share(content: bytes) -> dict:

    header = read_header(content)[0]

    document_type = identify_document_type(content)

    capital = read_capital(content)

    def read_value(offset):

        value = header[offset:offset + 15].strip()

        if not value:
            raise ValueError("Campo de LPA vazio")

        return Decimal(value.replace(",", "."))

    def signed_value(profit, loss):

        if profit != 0 and loss != 0:
            raise ValueError(
                "Lucro e prejuízo simultaneamente preenchidos"
            )

        return profit - abs(loss)

    if document_type == "ITR":

        # Identifica o layout pela posição
        # dos campos de composição do capital.

        candidates = []

        for offset in (628, 723):

            try:

                shares = [
                    int(header[p:p + 15].strip())
                    for p in (
                        offset,
                        offset + 15,
                        offset + 30
                    )
                ]

                expected = [
                    capital["COMMON_SHARES"],
                    capital["PREFERRED_SHARES"],
                    capital["TOTAL_SHARES"]
                ]

                if shares == expected:
                    candidates.append(offset)

            except ValueError:
                continue

        if len(candidates) != 1:
            raise ValueError(
                "Layout de LPA não identificado"
            )

        offset = candidates[0] - 132

        quarterly = signed_value(
            read_value(offset),
            read_value(offset + 30)
        )

        accumulated = signed_value(
            read_value(offset + 15),
            read_value(offset + 45)
        )

    else:

        # Campos consolidados do último exercício.

        quarterly = None

        accumulated = signed_value(
            read_value(431),
            read_value(476)
        )

    return {
        "EPS_GENERAL_QUARTERLY": quarterly,
        "EPS_GENERAL_ACCUMULATED": accumulated
    }
