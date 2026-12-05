from zipfile import ZipFile, is_zipfile
from pathlib import Path
from io import BytesIO

caminho = Path("dados/teste/PETR_ITR_2015_1T")

with ZipFile(caminho) as arquivo:

    for nome in arquivo.namelist():

        if nome.endswith(".pdf"):
            continue

        conteudo = arquivo.read(nome)

        print("\n" + "=" * 60)
        print("Arquivo:", nome)
        print("Tamanho:", len(conteudo))
        print("Primeiros bytes:", conteudo[:150])

        if is_zipfile(BytesIO(conteudo)):

            print("\nZIP INTERNO ENCONTRADO:")

            with ZipFile(BytesIO(conteudo)) as interno:

                for item in interno.infolist():

                    print(item.filename, item.file_size)

        elif nome.endswith(".xml"):

            print("\nCONTEÚDO XML:")
            print(conteudo.decode("utf-8", errors="replace")[:10000])

        else:

            destino = caminho.parent / nome
            destino.write_bytes(conteudo)

            print("Arquivo extraído:", destino)