
from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

raiz = Path(__file__).resolve().parents[2]

arquivo = raiz / "dados/teste/PETR_ITR_2025_1T"

with ZipFile(arquivo) as externo:

    nome_xml = next(
        nome for nome in externo.namelist()
        if nome.endswith(".xml")
        and "ITR31" in nome
    )

    conteudo = externo.read(nome_xml)

    print("ARQUIVO:", nome_xml)
    print("TAMANHO:", len(conteudo), "bytes")

    root = ET.fromstring(conteudo)

    print("\nTAG RAIZ:")
    print(root.tag)

    print("\nELEMENTOS PRINCIPAIS:")

    for elemento in root:
        print(elemento.tag)

    print("\nPRIMEIROS 10000 CARACTERES:\n")

    print(conteudo.decode("utf-8", errors="replace")[:10000])

    # Salvar o XML completo para inspeções futuras

    destino = raiz / "dados/teste/PETR_2025.xml"

    destino.write_bytes(conteudo)

    print("\nXML salvo em:", destino)
