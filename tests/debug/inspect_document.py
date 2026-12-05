
from pathlib import Path
from zipfile import ZipFile, is_zipfile
from io import BytesIO

raiz = Path(__file__).resolve().parents[2]

arquivo = raiz / "dados/teste/PETR_ITR_2025_1T"

with ZipFile(arquivo) as externo:

    print("\nARQUIVOS EXTERNOS:\n")

    for nome in externo.namelist():

        print(nome)

    for nome in externo.namelist():

        if nome.endswith("/"):
            continue

        conteudo = externo.read(nome)

        if is_zipfile(BytesIO(conteudo)):

            print(f"\nARQUIVOS INTERNOS DE {nome}:\n")

            with ZipFile(BytesIO(conteudo)) as interno:

                for item in interno.namelist():

                    print(item)
