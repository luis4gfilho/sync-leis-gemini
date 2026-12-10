import os
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

REPO_DIR = "./leis"
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

# 70 MB por arquivo x 203 arquivos = ~14,2 GB (comporta 100% dos ~12,5 GB do repositório com folga)
MAX_BYTES_POR_ARQUIVO = 70 * 1024 * 1024
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")

def listar_todos_arquivos_drive(service):
    arquivos = {}
    page_token = None
    query = f"'{FOLDER_ID}' in parents and trashed = false"

    while True:
        resultados = service.files().list(
            q=query,
            pageSize=1000,
            fields="nextPageToken, files(id, name)",
            pageToken=page_token
        ).execute()

        for f in resultados.get("files", []):
            if f["name"].startswith("repositorio_leis_parte_") and f["name"].endswith(".txt"):
                arquivos[f["name"]] = f["id"]

        page_token = resultados.get("nextPageToken")
        if not page_token:
            break

    return arquivos

def consolidar_e_atualizar():
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive"]
    )
    service = build("drive", "v3", credentials=creds)

    destinos = listar_todos_arquivos_drive(service)
    if not destinos:
        raise RuntimeError("Nenhum arquivo 'repositorio_leis_parte_X.txt' encontrado na pasta do Drive.")

    max_partes = len(destinos)
    print(f"Total de arquivos pré-criados encontrados no Drive: {max_partes}")

    parte = 1
    bytes_atuais = 0
    nome_atual = f"repositorio_leis_parte_{parte}.txt"
    outfile = open(nome_atual, "w", encoding="utf-8")
    arquivos_gerados = [nome_atual]
    limite_atingido = False

    for root, dirs, files in os.walk(REPO_DIR):
        dirs[:] = sorted([d for d in dirs if not d.startswith(".")])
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
                        if parte >= max_partes:
                            limite_atingido = True
                            break
                        parte += 1
                        bytes_atuais = 0
                        nome_atual = f"repositorio_leis_parte_{parte}.txt"
                        outfile = open(nome_atual, "w", encoding="utf-8")
                        arquivos_gerados.append(nome_atual)

                    outfile.write(bloco)
                    bytes_atuais += bloco_bytes
                except Exception:
                    pass
        if limite_atingido:
            print(f"Aviso: Limite de {max_partes} arquivos atingido.")
            break

    if not outfile.closed:
        outfile.close()

    print(f"Consolidados {len(arquivos_gerados)} arquivos de até 70 MB. Iniciando envio para o Drive...")

    for idx, nome_arquivo in enumerate(arquivos_gerados, start=1):
        if nome_arquivo in destinos:
            media = MediaFileUpload(nome_arquivo, mimetype="text/plain", resumable=True)
            service.files().update(fileId=destinos[nome_arquivo], media_body=media).execute()
            # Apaga o arquivo temporário do servidor do GitHub após o upload para não encher o disco
            os.remove(nome_arquivo)
            if idx % 10 == 0 or idx == len(arquivos_gerados):
                print(f"Progresso upload: {idx}/{len(arquivos_gerados)} arquivos atualizados no Drive.")

    print("Sincronização completa finalizada com sucesso!")

if __name__ == "__main__":
    consolidar_e_atualizar()
