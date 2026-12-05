
import requests
import re

from html import unescape
from urllib.parse import quote
from datetime import datetime


BASE_URL = (
    "https://www.rad.cvm.gov.br/ENETWeb/"
    "frmConsultaExternaCVM.aspx"
)

DOWNLOAD_URL = (
    "https://siteempresas.bovespa.com.br/dxw/download.asp"
)

session = requests.Session()

session.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Referer": BASE_URL
})

response = session.get(BASE_URL, timeout=60)
response.raise_for_status()

payload = {
    "dataDe": "01/01/2000",
    "dataAte": "31/12/2011",
    "empresa": ",009512",
    "setorAtividade": "-1",
    "categoriaEmissor": "-1",
    "situacaoEmissor": "-1",
    "tipoParticipante": "-1",
    "dataReferencia": "",
    "categoria": "EST_4",
    "periodo": "2",
    "horaIni": "",
    "horaFim": "",
    "palavraChave": "",
    "ultimaDtRef": "false",
    "tipoEmpresa": "0",
    "token": "",
    "versaoCaptcha": ""
}

print("Categoria consultada:", payload["categoria"])

response = session.post(
    f"{BASE_URL}/ListarDocumentos",
    json=payload,
    headers={
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/json; charset=UTF-8",
        "Accept": "application/json"
    },
    timeout=120
)

response.raise_for_status()

result = response.json()["d"]

print("Erro:", result.get("temErro"))
print("Sessão expirada:", result.get("expirouSessao"))
print("Mensagem:", result.get("msgErro"))
print("CAPTCHA:", result.get("SolicitarCaptcha"))

if (
    result.get("temErro")
    or result.get("expirouSessao")
    or result.get("SolicitarCaptcha") == "S"
):
    raise RuntimeError("Consulta não concluída")

raw_data = result.get("dados") or ""

print("\nPrimeiros registros:")
print(raw_data[:5000])

records = [
    record for record in raw_data.split("$&&*")
    if record.strip()
]

documents = []

for record in records:

    functions = re.findall(
        r"VisualizaArquivo_ITR_DFP_IAN\(([^)]*)\)",
        record
    )

    for function in functions:

        args = re.findall(r"'([^']*)'", function)

        if len(args) != 7:
            continue

        (
            document_type,
            reference_date,
            action,
            company_name,
            trading_name,
            cvm_code,
            currency
        ) = args

        if action != "DOWNLOAD":
            continue

        company_name = unescape(company_name)

        encoded_name = quote(
            company_name,
            encoding="latin1"
        )

        url = (
            f"{DOWNLOAD_URL}"
            f"?moeda={currency}"
            f"&tipo={document_type}"
            f"&data={reference_date}"
            f"&razao={encoded_name}"
            f"&site=C"
            f"&ccvm={cvm_code}"
        )

        documents.append({
            "CD_CVM": int(cvm_code),
            "DATE": datetime.strptime(
                reference_date,
                "%d/%m/%Y"
            ).strftime("%Y-%m-%d"),
            "TYPE": document_type,
            "COMPANY": company_name,
            "URL": url
        })

documents.sort(key=lambda doc: doc["DATE"])

print("\nRegistros retornados:", len(records))
print("Downloads históricos identificados:", len(documents))

for document in documents:

    print(
        document["DATE"],
        document["CD_CVM"],
        document["TYPE"]
    )

if documents:

    print("\nDocumento mais antigo:")
    print(documents[0])

    print("\nDocumento mais recente:")
    print(documents[-1])

from collections import Counter

unique_documents = {
    (doc["CD_CVM"], doc["DATE"], doc["TYPE"]): doc
    for doc in documents
}

print("\nDocumentos por tipo:")
print(Counter(doc["TYPE"] for doc in documents))

print("\nDocumentos únicos por tipo:")
print(Counter(
    doc["TYPE"]
    for doc in unique_documents.values()
))

print("\nURLs distintas:", len({
    doc["URL"] for doc in documents
}))

print("\nDFPs identificados:")

for doc in unique_documents.values():

    if doc["TYPE"] == "2":
        print(doc["DATE"], doc["URL"])