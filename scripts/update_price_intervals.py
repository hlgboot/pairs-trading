
import pandas as pd

from openpyxl import load_workbook

from scripts.config import (
    STOCKS_FILE,
    STOCKS_SHEET,
    PRICES_DIR
)


INTERVAL_COLUMNS = [
    ("Ticker ON", "Intervalo ON"),
    ("Ticker PN", "Intervalo PN"),
    ("Ticker Unit", "Intervalo Unit")
]


def get_price_interval(ticker: str) -> str:

    path = PRICES_DIR / f"{ticker}.csv"

    if not path.exists():
        return "Sem dados"

    try:

        df = pd.read_csv(
            path,
            usecols=["Date", "Close"]
        )

        df["Date"] = pd.to_datetime(
            df["Date"],
            errors="coerce"
        )

        df["Close"] = pd.to_numeric(
            df["Close"],
            errors="coerce"
        )

        df = df.dropna(
            subset=["Date", "Close"]
        )

        if df.empty:
            return "Sem dados"

        start = df["Date"].min().strftime("%d/%m/%Y")
        end = df["Date"].max().strftime("%d/%m/%Y")

        return f"{start} - {end}"

    except Exception as error:

        print(f"Erro em {ticker}: {error}")

        return "Erro"


def get_intervals(tickers) -> str:

    if not tickers:
        return ""

    intervals = []

    for ticker in str(tickers).split(","):

        ticker = ticker.strip().upper()

        if ticker:

            interval = get_price_interval(ticker)

            intervals.append(interval)

    return ", ".join(intervals)


def main():

    workbook = load_workbook(STOCKS_FILE)

    worksheet = workbook[STOCKS_SHEET]

    columns = {
        cell.value: cell.column
        for cell in worksheet[1]
        if cell.value is not None
    }

    for ticker_column, interval_column in INTERVAL_COLUMNS:

        for column in (ticker_column, interval_column):

            if column not in columns:

                raise ValueError(
                    f"Coluna não encontrada: {column}"
                )

    for row in range(2, worksheet.max_row + 1):

        for ticker_column, interval_column in INTERVAL_COLUMNS:

            tickers = worksheet.cell(
                row,
                columns[ticker_column]
            ).value

            interval = get_intervals(tickers)

            worksheet.cell(
                row,
                columns[interval_column]
            ).value = interval

    temporary = STOCKS_FILE.with_name(
        f"{STOCKS_FILE.stem}.tmp.xlsx"
    )

    workbook.save(temporary)

    temporary.replace(STOCKS_FILE)

    print("Intervalos atualizados com sucesso!")


if __name__ == "__main__":
    main()
