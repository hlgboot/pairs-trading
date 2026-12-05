
import argparse
import csv
import json
import os
import time
import shutil
import requests
import hashlib

from datetime import datetime
from pathlib import Path
from email.message import Message
from zipfile import ZipFile, is_zipfile
from concurrent.futures import (
    ThreadPoolExecutor,
    wait,
    FIRST_COMPLETED
)

from scripts.config import (
    DOCUMENTS_INDEX_FILE,
    CVM_DOCUMENTS_DIR,
    DOWNLOAD_LOG,
    MAX_WORKERS,
    MAX_RETRIES,
    CONNECT_TIMEOUT,
    READ_TIMEOUT,
    RETRY_DELAY,
    MIN_FREE_SPACE_GB,
)

from scripts.historical_index import read_csv


TIMEOUT = (CONNECT_TIMEOUT, READ_TIMEOUT)

LOG_FIELDS = [
    "CD_CVM",
    "COMPANY",
    "DATE",
    "TYPE",
    "VERSION",
    "DOCUMENT_ID",
    "SOURCE",
    "URL",
    "ORIGINAL_FILENAME",
    "FILE_PATH",
    "SIZE_BYTES",
    "STATUS",
    "ATTEMPTS",
    "ERROR",
    "TIMESTAMP"
]

def calculate_sha256(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


# Caminhos dos documentos

def get_document_path(document):

    return (
        CVM_DOCUMENTS_DIR
        / str(int(document["CD_CVM"]))
        / f'{document["DATE"]}_{document["TYPE"]}.zip'
    )


def get_metadata_path(path):

    return path.with_suffix(".json")


# Validação dos arquivos

def validate_archive(path):

    if not path.is_file():
        return False

    if not is_zipfile(path):
        return False

    try:

        with ZipFile(path) as archive:

            return bool(archive.infolist())

    except Exception:

        return False


def get_original_filename(response):

    disposition = response.headers.get(
        "Content-Disposition",
        ""
    )

    message = Message()

    message["Content-Disposition"] = disposition

    return message.get_filename() or ""


# Controle de versões

def read_metadata(path):

    metadata_path = get_metadata_path(path)

    if not metadata_path.exists():
        return {}

    try:

        with metadata_path.open(
            encoding="utf-8"
        ) as file:

            return json.load(file)

    except (OSError, ValueError):

        return {}


def is_current_document(document, path):

    if not validate_archive(path):
        return False

    metadata = read_metadata(path)

    fields = (
        "CD_CVM",
        "DATE",
        "TYPE",
        "VERSION",
        "DOCUMENT_ID",
        "SOURCE",
        "DELIVERY_DATE",
        "URL"
    )

    return all(
        str(metadata.get(field, ""))
        == str(document.get(field, ""))
        for field in fields
    ) and metadata.get("SIZE_BYTES") == path.stat().st_size


def save_metadata(document, path, filename, encrypted):

    metadata = {
        **document,
        "ORIGINAL_FILENAME": filename,
        "SIZE_BYTES": path.stat().st_size,
        "DOWNLOADED_AT": datetime.now().isoformat(),
        "SHA256": calculate_sha256(path),
        "ENCRYPTED": encrypted,
    }

    metadata_path = get_metadata_path(path)

    temporary = metadata_path.with_suffix(
        ".json.part"
    )

    with temporary.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            metadata,
            file,
            ensure_ascii=False,
            indent=2
        )

    temporary.replace(metadata_path)


# Resultado de cada operação

def make_result(
    document,
    path,
    status,
    attempts=0,
    error=""
):

    metadata = read_metadata(path)

    result = {
        field: document.get(field, "")
        for field in LOG_FIELDS
    }

    result.update({
        "ORIGINAL_FILENAME": metadata.get(
            "ORIGINAL_FILENAME",
            ""
        ),
        "FILE_PATH": str(path),
        "SIZE_BYTES": (
            path.stat().st_size
            if path.exists()
            else 0
        ),
        "STATUS": status,
        "ATTEMPTS": attempts,
        "ERROR": error,
        "TIMESTAMP": datetime.now().isoformat()
    })

    return result


# Download individual

def download_document(document, force=False):

    path = get_document_path(document)

    if not force and is_current_document(
        document,
        path
    ):

        return make_result(
            document,
            path,
            "SKIPPED"
        )

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary = path.with_suffix(".zip.part")

    last_error = ""

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            with requests.get(
                document["URL"],
                headers={
                    "User-Agent": "Mozilla/5.0"
                },
                timeout=TIMEOUT,
                stream=True
            ) as response:

                response.raise_for_status()

                filename = get_original_filename(
                    response
                )

                with temporary.open("wb") as file:

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):

                        if chunk:
                            file.write(chunk)

                content_length = response.headers.get(
                    "Content-Length"
                )

                content_encoding = response.headers.get(
                    "Content-Encoding",
                    "identity"
                )

                if (
                    content_length
                    and content_encoding == "identity"
                    and temporary.stat().st_size
                    != int(content_length)
                ):

                    raise ValueError(
                        "Tamanho do arquivo incompatível"
                    )

            if not validate_archive(temporary):

                raise ValueError(
                    "Arquivo ZIP inválido"
                )

            # Verificação do conteúdo e CRC

            with ZipFile(temporary) as archive:

                encrypted = any(
                    entry.flag_bits & 1
                    for entry in archive.infolist()
                )

                if not encrypted:

                    invalid_entry = archive.testzip()

                    if invalid_entry is not None:

                        raise ValueError(
                            f"Entrada corrompida: {invalid_entry}"
                        )

            temporary.replace(path)

            save_metadata(
                document,
                path,
                filename,
                encrypted
            )

            return make_result(
                document,
                path,
                (
                    "ENCRYPTED"
                    if encrypted
                    else "SUCCESS"
                ),
                attempt
            )

        except requests.HTTPError as error:

            last_error = str(error)

            temporary.unlink(missing_ok=True)

            delay = RETRY_DELAY * attempt

            response = error.response

            if response is not None:

                if response.status_code in (429, 503):

                    retry_after = response.headers.get(
                        "Retry-After", ""
                    )

                    delay = (
                        max(delay, int(retry_after))
                        if retry_after.isdigit()
                        else max(delay, 60)
                    )

            if attempt < MAX_RETRIES:
                time.sleep(delay)
        
        except Exception as error:

            last_error = str(error)

            temporary.unlink(missing_ok=True)

            if attempt < MAX_RETRIES:

                time.sleep(
                    RETRY_DELAY * attempt
                )

        free_space = shutil.disk_usage(
            path.parent
        ).free

        if free_space < MIN_FREE_SPACE_GB * 1024**3:

            return make_result(
                document,
                path,
                "ERROR",
                attempt,
                "Espaço insuficiente em disco"
            )

    return make_result(
        document,
        path,
        "ERROR",
        MAX_RETRIES,
        last_error
    )


# Registro dos resultados

def write_log(result):

    DOWNLOAD_LOG.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    write_header = (
        not DOWNLOAD_LOG.exists()
        or DOWNLOAD_LOG.stat().st_size == 0
    )

    with DOWNLOAD_LOG.open(
        "a",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=LOG_FIELDS
        )

        if write_header:
            writer.writeheader()

        writer.writerow(result)


# Leitura do índice

def load_documents(company_code=None):

    index_path = DOCUMENTS_INDEX_FILE

    if company_code is not None:

        test_index = index_path.with_name(
            f"documents_index_{company_code}.csv"
        )

        if test_index.exists():
            index_path = test_index

    if not index_path.exists():

        raise FileNotFoundError(index_path)

    documents = read_csv(index_path)

    if company_code is not None:

        documents = [
            document
            for document in documents
            if int(document["CD_CVM"]) == company_code
        ]

    keys = [
        (
            int(document["CD_CVM"]),
            document["DATE"],
            document["TYPE"]
        )
        for document in documents
    ]

    if len(keys) != len(set(keys)):

        raise ValueError(
            "O índice contém documentos duplicados"
        )

    # Priorizar os documentos mais recentes

    documents.sort(
        key=lambda document: document["DATE"],
        reverse=True
    )

    return documents


# Execução principal

def main(
    company_code=None,
    workers=MAX_WORKERS,
    limit=None,
    force=False
):

    if workers < 1:

        raise ValueError(
            "Número de trabalhadores inválido"
        )

    if limit is not None and limit < 1:

        raise ValueError("Limite inválido")

    documents = load_documents(company_code)

    if not documents:

        print("Nenhum documento encontrado.")
        return

    if limit is not None:

        documents = documents[:limit]

    CVM_DOCUMENTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    disk = shutil.disk_usage(CVM_DOCUMENTS_DIR)

    print("Diretório:", CVM_DOCUMENTS_DIR)
    print("Espaço livre:", round(disk.free / 1024**3, 2), "GB")
    print("Documentos:", len(documents))
    print("Trabalhadores:", workers)

    counters = {
        "SUCCESS": 0,
        "SKIPPED": 0,
        "ENCRYPTED": 0,
        "ERROR": 0
    }

    total = len(documents)
    completed = 0
    downloaded_bytes = 0

    started = time.monotonic()

    iterator = iter(documents)

    executor = ThreadPoolExecutor(
        max_workers=workers
    )

    pending = set()

    def submit_next():

        document = next(iterator, None)

        if document is not None:

            future = executor.submit(
                download_document,
                document,
                force
            )

            pending.add(future)

    def process_result(future):

        nonlocal completed, downloaded_bytes

        result = future.result()

        write_log(result)

        status = result["STATUS"]

        counters[status] += 1

        completed += 1

        if status in ("SUCCESS", "ENCRYPTED"):

            downloaded_bytes += result["SIZE_BYTES"]

        print(
            f"[{completed}/{total}]",
            result["CD_CVM"],
            result["DATE"],
            result["TYPE"],
            status,
            f'{result["SIZE_BYTES"] / 1024**2:.2f} MB'
        )

        if result["ERROR"]:

            print("  Erro:", result["ERROR"])

    try:

        for _ in range(workers):

            submit_next()

        while pending:

            finished, _ = wait(
                pending,
                return_when=FIRST_COMPLETED
            )

            for future in finished:

                pending.remove(future)

                process_result(future)

                submit_next()

    except KeyboardInterrupt:

        print("\nInterrompendo a coleta.")
        print("Aguardando downloads em andamento...")

    finally:

        executor.shutdown(
            wait=True,
            cancel_futures=True
        )

        for future in pending:

            if future.done() and not future.cancelled():

                process_result(future)

    elapsed = time.monotonic() - started

    print("\nResumo da coleta")

    for status, count in counters.items():

        print(status, count)

    print("Processados:", completed, "/", total)

    print(
        "Volume baixado:",
        round(downloaded_bytes / 1024**3, 3),
        "GB"
    )

    print(
        "Tempo total:",
        round(elapsed / 60, 2),
        "minutos"
    )

    print("Log:", DOWNLOAD_LOG)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--company",
        type=int
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=MAX_WORKERS
    )

    parser.add_argument(
        "--limit",
        type=int
    )

    parser.add_argument(
        "--force",
        action="store_true"
    )

    args = parser.parse_args()

    main(
        company_code=args.company,
        workers=args.workers,
        limit=args.limit,
        force=args.force
    )
