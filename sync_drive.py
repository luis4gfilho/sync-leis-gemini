import os
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

REPO_DIR = "./leis"
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

# Divide em blocos de 25 MB para garantir leitura perfeita no Gem do Gemini
MAX_BYTES_POR_ARQUIVO = 25 * 1024 * 1024
EXTENSOES_VALIDAS = (".md", ".txt", ".py", ".json", ".csv", ".html", ".xml")

def gerar_arquivos_divididos():
    arquivos_gerados = []
    parte = 1
    bytes_atuais = 0
    nome_atual = f"repositorio_leis_parte_{parte}.txt"
    outfile = open(nome_atual, "w", encoding="utf-8")
    arquivos_gerados.append(nome_atual)

    for root, dirs, files in os.walk(REPO_DIR):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for file in sorted(files):
            if file.endswith(EXTENSOES_VALIDAS):
                filepath = os.path.join(root, file)
                rel_path = os.path.relpath(filepath, REPO_DIR)
                try:
                    with open(filepath, "r", encoding="utf-8") as infile:
                        conteudo = infile.read()
                    bloco = f"\n{'='*60}\nARQUIVO: {rel_path}\n{'='*60}\n\n{conteudo}\n"
                    bloco_bytes = len(bloco.encode("utf-8"))

                    if bytes_atuais + bloco_bytes > MAX_BYTES_POR_ARQUIVO and bytes_atuais > 0:
                        outfile.close()
                        parte += 1
                        bytes_atuais = 0
                        nome_atual = f"repositorio_leis_parte_{parte}.txt"
                        outfile = open(nome_atual, "w", encoding="utf-8")
                        arquivos_gerados.append(nome_atual)

                    outfile.write(bloco)
                    bytes_atuais += bloco_bytes
                except Exception:
                    pass

    outfile.close()
    print(f"Total de arquivos consolidados: {len(arquivos_gerados)}")
    return arquivos_gerados

def sincronizar_pasta_drive(arquivos_locais):
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive"]
    )
    service = build("drive", "v3", credentials=creds)

    # Lista arquivos existentes na pasta do Drive para atualizar mantendo os mesmos IDs
    query = f"'{FOLDER_ID}' in parents and trashed = false"
    resultados = service.files().list(q=query, fields="files(id, name)").execute()
    existentes = {f["name"]: f["id"] for f in resultados.get("files", [])}

    for nome_arquivo in arquivos_locais:
        media = MediaFileUpload(nome_arquivo, mimetype="text/plain", resumable=True)
        if nome_arquivo in existentes:
            service.files().update(fileId=existentes[nome_arquivo], media_body=media).execute()
            print(f"Atualizado: {nome_arquivo}")
        else:
            metadata = {"name": nome_arquivo, "parents": [FOLDER_ID]}
            service.files().create(body=metadata, media_body=media, fields="id").execute()
            print(f"Criado: {nome_arquivo}")

if __name__ == "__main__":
    arquivos = gerar_arquivos_divididos()
    sincronizar_pasta_drive(arquivos)
