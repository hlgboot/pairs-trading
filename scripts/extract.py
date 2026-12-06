import argparse
import csv

from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime

from scripts.config import (
    CVM_DOCUMENTS_DIR,
    LOGS_DIR,
    NUMBER_OF_SHARES_DIR,
    NET_REVENUE_DIR,
    EARNINGS_PER_SHARE_DIR,
    BOOK_VALUE_PER_SHARE_DIR,
    FREE_CASH_FLOW_PER_SHARE_DIR
)

from scripts.extractors.number_of_shares import (
    extract_number_of_shares
)

from scripts.extractors.net_revenue import (
    extract_net_revenue
)

from scripts.extractors.earnings_per_share import (
    extract_earnings_per_share
)

from scripts.extractors.book_value_per_share import (
    extract_book_value_per_share
)

from scripts.extractors.free_cash_flow_per_share import (
    extract_free_cash_flow_per_share
)


EXTRACTORS = {
    "number_of_shares": (
        extract_number_of_shares,
        NUMBER_OF_SHARES_DIR
    ),
    "net_revenue": (
        extract_net_revenue,
        NET_REVENUE_DIR
    ),
    "earnings_per_share": (
        extract_earnings_per_share,
        EARNINGS_PER_SHARE_DIR
    ),
    "book_value_per_share": (
        extract_book_value_per_share,
        BOOK_VALUE_PER_SHARE_DIR
    ),
    "free_cash_flow_per_share": (
        extract_free_cash_flow_per_share,
        FREE_CASH_FLOW_PER_SHARE_DIR
    )
}


EXTRACTION_LOG = LOGS_DIR / "extraction.csv"

LOG_FIELDS = [
    "CD_CVM",
    "DATE",
    "TYPE",
    "INDICATOR",
    "STATUS",
    "ERROR",
    "FILE_PATH",
    "TIMESTAMP"
]


def read_csv(path: Path) -> list:

    if not path.exists():
        return []

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        return list(csv.DictReader(file))


def write_csv(path: Path, records: list):

    if not records:
        return

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    fields = list(dict.fromkeys(
        key
        for record in records
        for key in record
    ))

    temporary = path.with_suffix(".csv.part")

    with temporary.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(records)

    temporary.replace(path)


def write_log(record: dict):

    LOGS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    exists = (
        EXTRACTION_LOG.exists()
        and EXTRACTION_LOG.stat().st_size > 0
    )

    with EXTRACTION_LOG.open(
        "a",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=LOG_FIELDS
        )

        if not exists:
            writer.writeheader()

        writer.writerow(record)


def get_documents(company_code=None):

    documents = []

    for path in CVM_DOCUMENTS_DIR.glob("*/*.zip"):

        try:

            code = int(path.parent.name)

            date, document_type = (
                path.stem.rsplit("_", 1)
            )

            datetime.strptime(date, "%Y-%m-%d")

        except ValueError:
            continue

        if document_type not in {"ITR", "DFP"}:
            continue

        if company_code is not None:

            if code != company_code:
                continue

        documents.append({
            "CD_CVM": code,
            "DATE": date,
            "TYPE": document_type,
            "PATH": path
        })

    return sorted(
        documents,
        key=lambda item: (
            item["CD_CVM"],
            item["DATE"],
            item["TYPE"]
        )
    )


def document_key(record):

    return (
        record["DATE"],
        record["TYPE"]
    )


def load_results(company_code):

    results = {}

    for indicator, (_, directory) in EXTRACTORS.items():

        path = directory / f"{company_code}.csv"

        records = read_csv(path)

        results[indicator] = {
            document_key(record): record
            for record in records
        }

    return results


def save_results(company_code, results):

    for indicator, records in results.items():

        _, directory = EXTRACTORS[indicator]

        path = directory / f"{company_code}.csv"

        ordered = sorted(
            records.values(),
            key=document_key
        )

        write_csv(path, ordered)


def get_status(indicator, result):

    if indicator == "earnings_per_share":

        fields = [
            "EPS_COMMON_ACCUMULATED",
            "EPS_PREFERRED_ACCUMULATED",
            "EPS_GENERAL_ACCUMULATED"
        ]

        if all(
            result.get(field) is None
            for field in fields
        ):

            return "EPS_NOT_IDENTIFIED"

    return result.get("STATUS") or "SUCCESS"


def process_document(document, results, force=False):

    code = document["CD_CVM"]

    key = document_key(document)

    path = document["PATH"]

    counts = Counter()

    content = None

    for indicator, (extractor, _) in EXTRACTORS.items():

        previous = results[indicator].get(key)

        if (
            not force
            and previous
            and previous.get("STATUS") == "SUCCESS"
        ):

            counts["SKIPPED"] += 1

            continue

        error = ""

        try:

            if content is None:
                content = path.read_bytes()

            result = extractor(content)

            if result["DATE"] != document["DATE"]:

                raise ValueError(
                    "Data do documento divergente"
                )

            if (
                "TYPE" in result
                and result["TYPE"] != document["TYPE"]
            ):

                raise ValueError(
                    "Tipo do documento divergente"
                )

            status = get_status(indicator, result)

            result = {
                "CD_CVM": code,
                **result,
                "TYPE": document["TYPE"],
                "STATUS": status
            }

        except Exception as exception:

            status = "ERROR"

            error = (
                f"{type(exception).__name__}: "
                f"{exception}"
            )

            result = {
                "CD_CVM": code,
                "DATE": document["DATE"],
                "TYPE": document["TYPE"],
                "STATUS": status,
                "ERROR": error
            }

        results[indicator][key] = result

        write_log({
            "CD_CVM": code,
            "DATE": document["DATE"],
            "TYPE": document["TYPE"],
            "INDICATOR": indicator,
            "STATUS": status,
            "ERROR": error,
            "FILE_PATH": str(path),
            "TIMESTAMP": datetime.now().isoformat()
        })

        counts[status] += 1

    return counts


def main(company_code=None, limit=None, force=False):

    documents = get_documents(company_code)

    if limit is not None:
        documents = documents[:limit]

    companies = defaultdict(list)

    for document in documents:

        companies[document["CD_CVM"]].append(
            document
        )

    print(f"Empresas: {len(companies)}")
    print(f"Documentos: {len(documents)}")
    print(f"Extrações possíveis: {len(documents) * 5}")

    totals = Counter()

    processed = 0

    try:

        for code, company_documents in companies.items():

            results = load_results(code)

            try:

                for document in company_documents:

                    counts = process_document(
                        document,
                        results,
                        force=force
                    )

                    totals.update(counts)

                    processed += 1

                    print(
                        f"[{processed}/{len(documents)}] "
                        f"{code} "
                        f"{document['DATE']} "
                        f"{document['TYPE']} "
                        f"{dict(counts)}"
                    )

            finally:

                save_results(code, results)

    except KeyboardInterrupt:

        print("\nProcessamento interrompido.")

    finally:

        print("\n" + "=" * 60)
        print("RESUMO DA EXTRAÇÃO")
        print("=" * 60)

        print(f"Documentos processados: {processed}")

        for status, count in totals.items():

            print(f"{status}: {count}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--company",
        type=int,
        default=None
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None
    )

    parser.add_argument(
        "--force",
        action="store_true"
    )

    args = parser.parse_args()

    main(
        company_code=args.company,
        limit=args.limit,
        force=args.force
    )