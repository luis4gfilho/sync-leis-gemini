import os
import json
import time
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

REPO_DIR = "./leis"
PARENT_FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

SUBPASTA_NOME = "NotebookLM"
PREFIXO_ARQUIVO = "nb_leis_parte_"

# 2,8 MB equivale a ~420.000 palavras, ficando com margem segura abaixo do teto de 500.000 palavras do NotebookLM
MAX_BYTES_POR_ARQUIVO = int(2.8 * 1024 * 1024)
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")

def criar_servico_drive():
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive"]
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)

def obter_id_subpasta(service, parent_id, nome_subpasta):
    query = (
        f"'{parent_id}' in parents and "
        f"name = '{nome_subpasta}' and "
        f"mimeType = 'application/vnd.google-apps.folder' and "
        f"trashed = false"
    )
    res = service.files().list(q=query, fields="files(id, name)").execute()
    pastas = res.get("files", [])
    if not pastas:
        raise RuntimeError(f"Subpasta '{nome_subpasta}' não encontrada dentro de Base_Leis_Gemini.")
    return pastas[0]["id"]

def listar_arquivos_subpasta(service, subpasta_id):
    partes = {}
    page_token = None
    query = f"'{subpasta_id}' in parents and trashed = false"

    while True:
        resultados = service.files().list(
            q=query,
            pageSize=1000,
            fields="nextPageToken, files(id, name)",
            pageToken=page_token
        ).execute()

        for f in resultados.get("files", []):
            nome = f["name"]
            if nome.startswith(PREFIXO_ARQUIVO) and nome.endswith(".txt"):
                partes[nome] = f["id"]

        page_token = resultados.get("nextPageToken")
        if not page_token:
            break

    return partes

def atualizar_arquivo_com_retry(service, file_id, caminho_local, max_tentativas=5):
    for tentativa in range(1, max_tentativas + 1):
        try:
            media = MediaFileUpload(
                caminho_local,
                mimetype="text/plain",
                resumable=True
            )
            service.files().update(fileId=file_id, media_body=media).execute()
            return service
        except Exception as erro:
            print(f"Aviso no upload de {caminho_local} (tentativa {tentativa}/{max_tentativas}): {erro}")
            if tentativa == max_tentativas:
                raise
            time.sleep(3 * tentativa)
            service = criar_servico_drive()

def consolidar_para_notebooklm():
    service = criar_servico_drive()
    subpasta_id = obter_id_subpasta(service, PARENT_FOLDER_ID, SUBPASTA_NOME)
    destinos = listar_arquivos_subpasta(service, subpasta_id)

    if not destinos:
        raise RuntimeError(f"Nenhum arquivo '{PREFIXO_ARQUIVO}X.txt' encontrado na subpasta '{SUBPASTA_NOME}'.")

    max_partes = len(destinos)
    print(f"Subpasta '{SUBPASTA_NOME}' localizada! Arquivos pré-criados encontrados: {max_partes}")

    parte = 1
    bytes_atuais = 0
    nome_atual = f"{PREFIXO_ARQUIVO}{parte}.txt"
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
                        nome_atual = f"{PREFIXO_ARQUIVO}{parte}.txt"
                        outfile = open(nome_atual, "w", encoding="utf-8")
                        arquivos_gerados.append(nome_atual)

                    outfile.write(bloco)
                    bytes_atuais += bloco_bytes
                except Exception:
                    pass
        if limite_atingido:
            print(f"Capacidade máxima de {max_partes} arquivos de 2,8 MB atingida.")
            break

    if not outfile.closed:
        outfile.close()

    print(f"Consolidados {len(arquivos_gerados)} arquivos calibrados para o NotebookLM. Iniciando upload...")

    for idx, nome_arquivo in enumerate(arquivos_gerados, start=1):
        if nome_arquivo in destinos:
            service = atualizar_arquivo_com_retry(service, destinos[nome_arquivo], nome_arquivo)
            os.remove(nome_arquivo)
            time.sleep(0.2)
            if idx % 25 == 0 or idx == len(arquivos_gerados):
                print(f"Progresso upload NotebookLM: {idx}/{len(arquivos_gerados)} arquivos atualizados.")

    print("Sincronização da subpasta NotebookLM concluída com sucesso!")

if __name__ == "__main__":
    consolidar_para_notebooklm()
