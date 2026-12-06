
import os

from pathlib import Path


# Diretórios principais

ROOT_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
METADATA_DIR = DATA_DIR / "metadata"
PROCESSED_DIR = DATA_DIR / "processed"
EXPORTS_DIR = DATA_DIR / "exports"

LOGS_DIR = ROOT_DIR / "logs"
TESTS_DIR = ROOT_DIR / "tests"
FIXTURES_DIR = TESTS_DIR / "fixtures"
LEGACY_DIR = ROOT_DIR / "legacy"

AUDIT_DIR = DATA_DIR / "audit"


# Dados brutos

CVM_DIR = RAW_DIR / "cvm"
CVM_INDEXES_DIR = CVM_DIR / "indexes"

CVM_DOCUMENTS_DIR = Path(
    os.environ.get(
        "CVM_DOCUMENTS_DIR",
        str(CVM_DIR / "documents")
    )
).expanduser().resolve()

PRICES_DIR = RAW_DIR / "prices"


# Metadados

COMPANIES_FILE = METADATA_DIR / "companies.csv"
CVM_REGISTRY_FILE = METADATA_DIR / "cvm_registry.csv"
SIMPLIFIED_REGISTRY_FILE = METADATA_DIR / "simplified_registry.csv"
STOCKS_FILE = METADATA_DIR / "stocks.xlsx"

HISTORICAL_INDEX_FILE = METADATA_DIR / "historical_index.csv"
DOCUMENTS_INDEX_FILE = METADATA_DIR / "documents_index.csv"


# Dados processados

NET_REVENUE_DIR = PROCESSED_DIR / "net_revenue"
EARNINGS_PER_SHARE_DIR = PROCESSED_DIR / "earnings_per_share"
BOOK_VALUE_PER_SHARE_DIR = PROCESSED_DIR / "book_value_per_share"
FREE_CASH_FLOW_PER_SHARE_DIR = PROCESSED_DIR / "free_cash_flow_per_share"
NUMBER_OF_SHARES_DIR = PROCESSED_DIR / "number_of_shares"


# Logs

HISTORICAL_QUERY_LOG = LOGS_DIR / "historical_queries.csv"
DOWNLOAD_LOG = LOGS_DIR / "downloads.csv"


# Período da coleta

START_YEAR = 2000
END_YEAR = 2026

HISTORICAL_QUERY_START = "01/01/2000"
HISTORICAL_QUERY_END = "31/12/2011"

HISTORICAL_RESPONSES_DIR = CVM_DIR / "historical_responses"

COVERAGE_FILE = METADATA_DIR / "documents_coverage.csv"

MIN_FREE_SPACE_GB = 2

# Endpoints históricos

HISTORICAL_QUERY_URL = (
    "https://www.rad.cvm.gov.br/ENETWeb/"
    "frmConsultaExternaCVM.aspx"
)

HISTORICAL_DOWNLOAD_URL = (
    "https://siteempresas.bovespa.com.br/dxw/download.asp"
)

HISTORICAL_CATEGORIES = {
    "ITR": "EST_3",
    "DFP": "EST_4"
}

HISTORICAL_DOCUMENT_TYPES = {
    "1": "ITR",
    "2": "DFP"
}


# Configurações de rede

MAX_WORKERS = 4
MAX_RETRIES = 3

CONNECT_TIMEOUT = 20
READ_TIMEOUT = 180

QUERY_DELAY = 1.0
RETRY_DELAY = 5.0


# Planilha de empresas

STOCKS_SHEET = "IBRX100 + Tickers pares"

TICKER_COLUMNS = (
    "Ticker ON",
    "Ticker PN",
    "Ticker Unit"
)


# Coleta de preços

PRICE_PERIOD = "max"
PRICE_INTERVAL = "1d"
PRICE_AUTO_ADJUST = True
