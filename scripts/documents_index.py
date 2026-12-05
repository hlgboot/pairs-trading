
import argparse
import csv
import io
import re

from collections import Counter
from zipfile import ZipFile
from datetime import date, datetime

from scripts.config import (
    CVM_INDEXES_DIR,
    HISTORICAL_INDEX_FILE,
    DOCUMENTS_INDEX_FILE,
    START_YEAR,
    END_YEAR,
    HISTORICAL_CATEGORIES,
    COVERAGE_FILE,
)

from scripts.historical_index import (
    INDEX_FIELDS,
    read_csv,
    get_company_codes,
    document_key,
    get_completed_queries,
)


INDEX_PATTERN = re.compile(
    r"(itr|dfp)_cia_aberta_(\d{4})\.zip$",
    re.IGNORECASE
)


# Seleção da versão mais recente

def document_priority(document):

    return (
        document["SOURCE"] == "ENET",
        int(document["VERSION"] or 0),
        document["DELIVERY_DATE"],
        int(document["DOCUMENT_ID"] or 0)
    )


def add_document(documents, document):

    key = document_key(document)

    previous = documents.get(key)

    if (
        previous is None
        or document_priority(document)
        > document_priority(previous)
    ):
        documents[key] = document


# Leitura dos índices anuais

def read_annual_index(path, company_codes):

    match = INDEX_PATTERN.fullmatch(path.name)

    document_type = match.group(1).upper()
    year = int(match.group(2))

    csv_name = (
        f"{document_type.lower()}_cia_aberta_{year}.csv"
    )

    with ZipFile(path) as archive:

        with archive.open(csv_name) as raw_file:

            with io.TextIOWrapper(
                raw_file,
                encoding="latin1",
                newline=""
            ) as file:

                reader = csv.DictReader(
                    file,
                    delimiter=";"
                )

                for row in reader:

                    cvm_code = int(row["CD_CVM"])

                    if cvm_code not in company_codes:
                        continue

                    reference_date = date.fromisoformat(
                        row["DT_REFER"]
                    )

                    if not (
                        START_YEAR
                        <= reference_date.year
                        <= END_YEAR
                    ):
                        continue

                    delivery_date = (
                        row["DT_RECEB"].strip()
                    )

                    if delivery_date:
                        delivery_date = datetime.fromisoformat(
                            delivery_date
                        ).isoformat()

                    url = row["LINK_DOC"].strip()

                    if not url.startswith(
                        ("https://", "http://")
                    ):
                        raise ValueError(
                            f"URL inválida: {url}"
                        )

                    yield {
                        "CD_CVM": cvm_code,
                        "COMPANY": row["DENOM_CIA"],
                        "DATE": reference_date.isoformat(),
                        "TYPE": document_type,
                        "DELIVERY_DATE": delivery_date,
                        "VERSION": row["VERSAO"],
                        "DOCUMENT_ID": row["ID_DOC"],
                        "SOURCE": "ENET",
                        "URL": url
                    }


# Verificação dos índices disponíveis

def get_annual_indexes():

    paths = sorted(
        path
        for path in CVM_INDEXES_DIR.glob("*.zip")
        if INDEX_PATTERN.fullmatch(path.name)
    )

    available = {
        path.name.lower()
        for path in paths
    }

    expected = {
        f"{document_type}_cia_aberta_{year}.zip"
        for document_type, first_year in (
            ("itr", 2011),
            ("dfp", 2010)
        )
        for year in range(
            max(START_YEAR, first_year),
            END_YEAR + 1
        )
    }

    missing = expected - available

    if missing:

        raise FileNotFoundError(
            "Índices anuais ausentes:\n"
            + "\n".join(sorted(missing))
        )

    return paths


# Armazenamento do índice unificado

def save_index(documents, output_path):

    rows = sorted(
        documents.values(),
        key=document_key
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary = output_path.with_suffix(".part")

    with temporary.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=INDEX_FIELDS
        )

        writer.writeheader()
        writer.writerows(rows)

    temporary.replace(output_path)


# Resumo da coleta

def print_summary(documents, company_codes):

    rows = list(documents.values())

    by_source = Counter(
        row["SOURCE"]
        for row in rows
    )

    by_type = Counter(
        row["TYPE"]
        for row in rows
    )

    by_company = Counter(
        int(row["CD_CVM"])
        for row in rows
    )

    print("\nResumo do índice unificado")

    print("Empresas selecionadas:", len(company_codes))
    print("Empresas com documentos:", len(by_company))
    print("Total de documentos:", len(rows))

    print("\nDocumentos por fonte:")

    for source, count in sorted(by_source.items()):
        print(source, count)

    print("\nDocumentos por tipo:")

    for document_type, count in sorted(by_type.items()):
        print(document_type, count)

    print("\nDocumentos por empresa:")

    for code in sorted(company_codes):
        print(code, by_company[code])

    missing_companies = (
        company_codes - set(by_company)
    )

    if missing_companies:

        print("\nEmpresas sem documentos:")

        for code in sorted(missing_companies):
            print(code)


def save_coverage(documents, company_codes, output_path):

    fields = [
        "CD_CVM",
        "FIRST_DATE",
        "LAST_DATE",
        "ITR_COUNT",
        "DFP_COUNT",
        "CVMWIN_COUNT",
        "ENET_COUNT",
        "TOTAL",
        "YEARS_WITHOUT_DOCUMENTS"
    ]

    rows = []

    for code in sorted(company_codes):

        company_documents = [
            doc
            for doc in documents.values()
            if int(doc["CD_CVM"]) == code
        ]

        dates = sorted(
            doc["DATE"]
            for doc in company_documents
        )

        types = Counter(
            doc["TYPE"]
            for doc in company_documents
        )

        sources = Counter(
            doc["SOURCE"]
            for doc in company_documents
        )

        years = {
            int(value[:4])
            for value in dates
        }

        missing_years = (
            set(range(min(years), max(years) + 1))
            - years
            if years
            else set()
        )

        rows.append({
            "CD_CVM": code,
            "FIRST_DATE": dates[0] if dates else "",
            "LAST_DATE": dates[-1] if dates else "",
            "ITR_COUNT": types["ITR"],
            "DFP_COUNT": types["DFP"],
            "CVMWIN_COUNT": sources["CVMWIN"],
            "ENET_COUNT": sources["ENET"],
            "TOTAL": len(company_documents),
            "YEARS_WITHOUT_DOCUMENTS": ",".join(
                map(str, sorted(missing_years))
            )
        })

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary = output_path.with_suffix(".part")

    with temporary.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(rows)

    temporary.replace(output_path)


# Execução principal

def main(company_code=None):

    company_codes = (
        {company_code}
        if company_code is not None
        else set(get_company_codes())
    )

    if not company_codes:
        raise ValueError("Nenhuma empresa selecionada")

    if not HISTORICAL_INDEX_FILE.exists():
        raise FileNotFoundError(
            HISTORICAL_INDEX_FILE
        )

    completed = get_completed_queries()

    expected = {
        (code, document_type)
        for code in company_codes
        for document_type in HISTORICAL_CATEGORIES
    }

    pending = expected - completed

    if pending:

        for code, document_type in sorted(pending):
            print("Consulta pendente:", code, document_type)

        raise RuntimeError(
            f"{len(pending)} consultas históricas pendentes"
        )

    documents = {}

    historical_count = 0

    # Documentos históricos CVMWIN

    for document in read_csv(HISTORICAL_INDEX_FILE):

        if int(document["CD_CVM"]) not in company_codes:
            continue

        year = date.fromisoformat(
            document["DATE"]
        ).year

        if not START_YEAR <= year <= END_YEAR:
            continue

        add_document(documents, document)

        historical_count += 1

    print(
        "Documentos históricos encontrados:",
        historical_count
    )

    # Documentos Empresas.NET

    paths = get_annual_indexes()

    for position, path in enumerate(paths, start=1):

        count = 0

        for document in read_annual_index(
            path,
            company_codes
        ):

            add_document(documents, document)

            count += 1

        print(
            f"[{position}/{len(paths)}]",
            path.name,
            count,
            "registros"
        )

    # Evitar sobrescrever o índice geral em testes

    output_path = DOCUMENTS_INDEX_FILE

    if company_code is not None:

        output_path = output_path.with_name(
            f"documents_index_{company_code}.csv"
        )

    save_index(documents, output_path)

    coverage_path = COVERAGE_FILE

    if company_code is not None:

        coverage_path = COVERAGE_FILE.with_name(
            f"documents_coverage_{company_code}.csv"
        )

    save_coverage(
        documents,
        company_codes,
        coverage_path
    )

    print_summary(documents, company_codes)

    print("\nÍndice salvo em:")
    print(output_path)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--company",
        type=int,
        help="Código CVM de uma empresa específica"
    )

    args = parser.parse_args()

    main(args.company)
