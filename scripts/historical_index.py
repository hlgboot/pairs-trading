from collections import Counter
import argparse
import csv
import re
import time
import requests

from datetime import datetime
from html import unescape
from urllib.parse import quote

from scripts.config import (
    COMPANIES_FILE,
    HISTORICAL_INDEX_FILE,
    HISTORICAL_QUERY_LOG,
    HISTORICAL_QUERY_URL,
    HISTORICAL_DOWNLOAD_URL,
    HISTORICAL_QUERY_START,
    HISTORICAL_QUERY_END,
    HISTORICAL_CATEGORIES,
    HISTORICAL_DOCUMENT_TYPES,
    START_YEAR,
    MAX_RETRIES,
    CONNECT_TIMEOUT,
    READ_TIMEOUT,
    QUERY_DELAY,
    RETRY_DELAY,
    END_YEAR,
    HISTORICAL_RESPONSES_DIR,
)


INDEX_FIELDS = [
    "CD_CVM",
    "COMPANY",
    "DATE",
    "TYPE",
    "DELIVERY_DATE",
    "VERSION",
    "DOCUMENT_ID",
    "SOURCE",
    "URL"
]

LOG_FIELDS = [
    "CD_CVM",
    "TYPE",
    "STATUS",
    "DOCUMENTS",
    "ERROR",
    "TIMESTAMP"
]

TIMEOUT = (CONNECT_TIMEOUT, READ_TIMEOUT)


class CaptchaRequired(Exception):
    pass


# Leitura e armazenamento dos índices

def read_csv(path):

    if not path.exists():
        return []

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as file:
        return list(csv.DictReader(file))


def append_csv(path, rows, fields):

    if not rows:
        return

    path.parent.mkdir(parents=True, exist_ok=True)

    write_header = (
        not path.exists()
        or path.stat().st_size == 0
    )

    with path.open(
        "a",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        if write_header:
            writer.writeheader()

        writer.writerows(rows)


def get_company_codes():

    companies = read_csv(COMPANIES_FILE)

    codes = {
        int(row["CD_CVM"])
        for row in companies
        if row.get("CD_CVM", "").strip()
    }

    return sorted(codes)


def document_key(document):

    return (
        int(document["CD_CVM"]),
        document["DATE"],
        document["TYPE"]
    )


# Comunicação com a CVM

def create_session():

    session = requests.Session()

    session.headers.update({
        "User-Agent": "Mozilla/5.0",
        "Referer": HISTORICAL_QUERY_URL
    })

    response = session.get(
        HISTORICAL_QUERY_URL,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    return session


def query_documents(session, cvm_code, document_type):

    payload = {
        "dataDe": HISTORICAL_QUERY_START,
        "dataAte": HISTORICAL_QUERY_END,
        "empresa": f",{cvm_code:06d}",
        "setorAtividade": "-1",
        "categoriaEmissor": "-1",
        "situacaoEmissor": "-1",
        "tipoParticipante": "-1",
        "dataReferencia": "",
        "categoria": HISTORICAL_CATEGORIES[document_type],
        "periodo": "2",
        "horaIni": "",
        "horaFim": "",
        "palavraChave": "",
        "ultimaDtRef": "false",
        "tipoEmpresa": "0",
        "token": "",
        "versaoCaptcha": ""
    }

    response = session.post(
        f"{HISTORICAL_QUERY_URL}/ListarDocumentos",
        json=payload,
        headers={
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json"
        },
        timeout=TIMEOUT
    )

    response.raise_for_status()

    result = response.json()["d"]

    if result.get("SolicitarCaptcha") == "S":
        raise CaptchaRequired("CAPTCHA solicitado pela CVM")

    if result.get("expirouSessao"):
        raise RuntimeError("Sessão expirada")

    if result.get("temErro"):
        raise RuntimeError(
            result.get("msgErro") or "Erro na consulta"
        )

    if "dados" not in result:
        raise ValueError("Resposta sem campo de documentos")

    return result["dados"] or ""


# Interpretação dos documentos retornados


def parse_documents(raw_data):

    documents = {}

    records = [
        record
        for record in raw_data.split("$&&*")
        if record.strip()
    ]

    pattern = re.compile(
        r"VisualizaArquivo_ITR_DFP_IAN\("
        + r"\s*,\s*".join(
            [r"'((?:\\.|[^'\\])*)'"] * 7
        )
        + r"\s*\)"
    )

    for record in records:

        fields = record.split("$&")

        if "OpenDownloadDocumentos(" in record:
            continue

        functions = pattern.findall(record)

        downloads = [
            args
            for args in functions
            if args[2] == "DOWNLOAD"
        ]

        if len(downloads) != 1:

            raise ValueError(
                "Registro histórico não interpretado: "
                + record[:300]
            )

        (
            type_code,
            reference_date,
            action,
            company_name,
            trading_name,
            cvm_code,
            currency
        ) = downloads[0]

        if type_code not in HISTORICAL_DOCUMENT_TYPES:

            raise ValueError(
                f"Tipo desconhecido: {type_code}"
            )

        document_type = HISTORICAL_DOCUMENT_TYPES[
            type_code
        ]

        date = datetime.strptime(
            reference_date,
            "%d/%m/%Y"
        )

        if not START_YEAR <= date.year <= END_YEAR:
            continue

        company_name = unescape(
            company_name.replace("\\'", "'")
        )

        encoded_name = quote(
            company_name,
            encoding="latin1",
            safe=""
        )

        delivery_text = re.sub(
            r"<spanOrder>.*?</spanOrder>",
            "",
            fields[6]
        ).strip()

        delivery_date = (
            datetime.strptime(
                delivery_text,
                "%d/%m/%Y %H:%M"
            ).isoformat()
            if delivery_text
            else ""
        )

        url = (
            f"{HISTORICAL_DOWNLOAD_URL}"
            f"?moeda={currency}"
            f"&tipo={type_code}"
            f"&data={reference_date}"
            f"&razao={encoded_name}"
            f"&site=C"
            f"&ccvm={cvm_code}"
        )

        document = {
            "CD_CVM": int(cvm_code),
            "COMPANY": company_name.replace("\xa0", " "),
            "DATE": date.strftime("%Y-%m-%d"),
            "TYPE": document_type,
            "DELIVERY_DATE": delivery_date,
            "VERSION": "",
            "DOCUMENT_ID": "",
            "SOURCE": "CVMWIN",
            "URL": url
        }

        key = document_key(document)

        previous = documents.get(key)

        if (
            previous is None
            or delivery_date > previous["DELIVERY_DATE"]
        ):
            documents[key] = document

    return list(documents.values())


# Controle das consultas

def log_query(cvm_code, document_type, status,
              documents=0, error=""):

    append_csv(
        HISTORICAL_QUERY_LOG,
        [{
            "CD_CVM": cvm_code,
            "TYPE": document_type,
            "STATUS": status,
            "DOCUMENTS": documents,
            "ERROR": error,
            "TIMESTAMP": datetime.now().isoformat()
        }],
        LOG_FIELDS
    )



def get_completed_queries():

    if not HISTORICAL_INDEX_FILE.exists():
        return set()

    counts = Counter(
        (int(row["CD_CVM"]), row["TYPE"])
        for row in read_csv(HISTORICAL_INDEX_FILE)
    )

    statuses = {}

    for row in read_csv(HISTORICAL_QUERY_LOG):

        key = (
            int(row["CD_CVM"]),
            row["TYPE"]
        )

        statuses[key] = row

    return {
        key
        for key, row in statuses.items()
        if row["STATUS"] in ("SUCCESS", "EMPTY")
        and counts[key] == int(row["DOCUMENTS"])
    }


def save_documents(documents, code, document_type):

    existing = {
        document_key(row): row
        for row in read_csv(HISTORICAL_INDEX_FILE)
        if not (
            int(row["CD_CVM"]) == code
            and row["TYPE"] == document_type
        )
    }

    for document in documents:

        key = document_key(document)
        previous = existing.get(key)

        if (
            previous is None
            or document["DELIVERY_DATE"]
            >= previous["DELIVERY_DATE"]
        ):
            existing[key] = document

    rows = sorted(
        existing.values(),
        key=document_key
    )

    HISTORICAL_INDEX_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary = HISTORICAL_INDEX_FILE.with_suffix(".part")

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

    temporary.replace(HISTORICAL_INDEX_FILE)


# Execução principal

def main(company_code=None, refresh=False):

    codes = (
        [company_code]
        if company_code is not None
        else get_company_codes()
    )

    completed = (
        set()
        if refresh
        else get_completed_queries()
    )

    tasks = [
        (code, document_type)
        for code in codes
        for document_type in HISTORICAL_CATEGORIES
        if (code, document_type) not in completed
    ]

    print("Empresas:", len(codes))
    print("Consultas pendentes:", len(tasks))

    if not tasks:
        return

    session = None

    try:

        for position, (code, document_type) in enumerate(
            tasks,
            start=1
        ):

            print(
                f"[{position}/{len(tasks)}]",
                code,
                document_type
            )

            for attempt in range(1, MAX_RETRIES + 1):

                try:

                    if session is None:
                        session = create_session()

                    raw_data = query_documents(
                        session,
                        code,
                        document_type
                    )

                    HISTORICAL_RESPONSES_DIR.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    response_path = (
                        HISTORICAL_RESPONSES_DIR
                        / f"{code}_{document_type}.txt"
                    )

                    response_path.write_text(
                        raw_data,
                        encoding="utf-8"
                    )

                    documents = parse_documents(raw_data)

                    for document in documents:

                        if (
                            document["CD_CVM"] != code
                            or document["TYPE"] != document_type
                        ):
                            raise ValueError(
                                "Documento incompatível com a consulta"
                            )

                    save_documents(documents, code, document_type)

                    status = (
                        "SUCCESS"
                        if documents
                        else "EMPTY"
                    )

                    log_query(
                        code,
                        document_type,
                        status,
                        len(documents)
                    )

                    print(
                        status,
                        len(documents),
                        "documentos"
                    )

                    break

                except CaptchaRequired as error:

                    log_query(
                        code,
                        document_type,
                        "CAPTCHA",
                        error=str(error)
                    )

                    print(error)
                    print("Coleta interrompida.")
                    return

                except Exception as error:

                    print(
                        f"Tentativa {attempt}:",
                        error
                    )

                    if session is not None:
                        session.close()
                        session = None

                    if attempt == MAX_RETRIES:

                        log_query(
                            code,
                            document_type,
                            "ERROR",
                            error=str(error)
                        )

                    else:

                        time.sleep(
                            RETRY_DELAY * attempt
                        )

            time.sleep(QUERY_DELAY)

    except KeyboardInterrupt:

        print("\nColeta interrompida pelo usuário.")

    finally:

        if session is not None:
            session.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--company",
        type=int,
        help="Código CVM de uma empresa específica"
    )

    parser.add_argument(
        "--refresh",
        action="store_true"
    )

    args = parser.parse_args()

    main(args.company, args.refresh)
