import os
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

REPO_DIR = "./leis"
OUTPUT_FILE = "repositorio_leis_completo.txt"
DRIVE_FILE_ID = os.environ["DRIVE_FILE_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

EXTENSOES_VALIDAS = (".md", ".txt", ".py", ".json", ".csv", ".html", ".xml")

def consolidar_repositorio():
    with open(OUTPUT_FILE, "w", encoding="utf-8") as outfile:
        for root, dirs, files in os.walk(REPO_DIR):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for file in sorted(files):
                if file.endswith(EXTENSOES_VALIDAS):
                    filepath = os.path.join(root, file)
                    rel_path = os.path.relpath(filepath, REPO_DIR)
                    outfile.write(f"\n{'='*60}\nARQUIVO: {rel_path}\n{'='*60}\n\n")
                    try:
                        with open(filepath, "r", encoding="utf-8") as infile:
                            outfile.write(infile.read() + "\n")
                    except Exception as e:
                        outfile.write(f"[Erro ao ler arquivo: {e}]\n")

def atualizar_google_drive():
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive"]
    )
    service = build("drive", "v3", credentials=creds)
    media = MediaFileUpload(OUTPUT_FILE, mimetype="text/plain", resumable=True)
    service.files().update(fileId=DRIVE_FILE_ID, media_body=media).execute()
    print("Base atualizada com sucesso no Google Drive!")

if __name__ == "__main__":
    consolidar_repositorio()
    atualizar_google_drive()
