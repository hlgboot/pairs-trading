
import argparse
import pandas as pd
import yfinance as yf

from scripts.config import (
    STOCKS_FILE,
    STOCKS_SHEET,
    TICKER_COLUMNS,
    PRICES_DIR,
    PRICE_PERIOD,
    PRICE_INTERVAL,
    PRICE_AUTO_ADJUST
)


def get_tickers() -> list[str]:

    df = pd.read_excel(
        STOCKS_FILE,
        sheet_name=STOCKS_SHEET
    )

    tickers = set()

    for column in TICKER_COLUMNS:

        for value in df[column].dropna():

            for ticker in str(value).split(","):

                ticker = ticker.strip().upper()

                if ticker:
                    tickers.add(ticker)

    return sorted(tickers)


def download_prices(ticker: str) -> pd.DataFrame:

    data = yf.download(
        f"{ticker}.SA",
        period=PRICE_PERIOD,
        interval=PRICE_INTERVAL,
        auto_adjust=PRICE_AUTO_ADJUST,
        progress=False,
        threads=False
    )

    if isinstance(data.columns, pd.MultiIndex):

        data.columns = data.columns.get_level_values(0)

    data.index.name = "Date"

    return data


def main(update: bool = False):

    PRICES_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    tickers = get_tickers()

    print(f"Total de tickers: {len(tickers)}")

    counters = {
        "downloaded": 0,
        "existing": 0,
        "empty": 0,
        "errors": 0
    }

    for i, ticker in enumerate(tickers, start=1):

        path = PRICES_DIR / f"{ticker}.csv"

        print(f"[{i}/{len(tickers)}] {ticker}")

        if path.exists() and not update:

            print("  Arquivo existente")
            counters["existing"] += 1
            continue

        try:

            data = download_prices(ticker)

            if data.empty:

                print("  Sem dados")
                counters["empty"] += 1
                continue

            temporary = path.with_suffix(".part")

            data.to_csv(temporary)

            temporary.replace(path)

            counters["downloaded"] += 1

            print(f"  Salvo: {len(data)} registros")

        except Exception as error:

            counters["errors"] += 1

            print(f"  Erro: {error}")

    print("\nColeta finalizada!")

    for key, value in counters.items():
        print(f"{key}: {value}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--update",
        action="store_true",
        help="Atualizar os históricos existentes"
    )

    args = parser.parse_args()

    main(update=args.update)
