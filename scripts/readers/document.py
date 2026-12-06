
from zipfile import ZipFile
from io import BytesIO
import re


MODERN_XML_PATTERN = re.compile(
    r"\d+(ITR|DFP).*\.xml$",
    re.IGNORECASE
)


def identify_format(content: bytes) -> str:

    with ZipFile(BytesIO(content)) as archive:

        names = archive.namelist()

        if any(
            name.lower().endswith((".itr", ".dfp"))
            for name in names
        ):
            return "legacy"

        if any(
            MODERN_XML_PATTERN.search(name)
            for name in names
        ):
            return "modern"

        if any(
            re.search(
                r"(ITR|DFP)HDR\.001$",
                name,
                re.IGNORECASE
            )
            for name in names
        ):
            return "cvmwin"

    raise ValueError(
        "Formato de documento desconhecido"
    )
