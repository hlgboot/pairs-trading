
from scripts.config import FIXTURES_DIR
from scripts.readers.cvmwin_format import read_metadata


FIXTURES = [
    "PETR_ITR_2000_1T",
    "PETR_ITR_2005_1T",
    "PETR_ITR_2008_1T",
    "PETR_ITR_2009_1T",
    "PETR_ITR_2010_1T",
    "PETR_DFP_2007"
]


for filename in FIXTURES:

    content = (
        FIXTURES_DIR / filename
    ).read_bytes()

    print(filename)
    print(read_metadata(content))
    print()
