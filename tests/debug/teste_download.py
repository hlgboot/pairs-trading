import requests
from pathlib import Path

url = (
    "https://www.rad.cvm.gov.br/ENETCONSULTA/"
    "frmDownloadDocumento.aspx?"
    "CodigoInstituicao=1&NumeroSequencialDocumento=47464"
)

response = requests.get(url, timeout=60)

print("Status:", response.status_code)
print("Content-Type:", response.headers.get("Content-Type"))
print("Content-Disposition:", response.headers.get("Content-Disposition"))
print("Tamanho:", len(response.content), "bytes")
print("Primeiros bytes:", response.content[:200])

response.raise_for_status()

pasta = Path("dados/teste")
pasta.mkdir(parents=True, exist_ok=True)

arquivo = pasta / "PETR_ITR_2015_1T"

arquivo.write_bytes(response.content)

print("Arquivo salvo:", arquivo)