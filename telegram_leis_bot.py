import os
import io
import re
import json
import time
import requests
from google import genai
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

BOT_NOME = "Advogado LAGFF"
TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ALLOWED_CHAT_IDS = {
    cid.strip()
    for cid in os.environ["TELEGRAM_ALLOWED_CHAT_IDS"].split(",")
    if cid.strip()
}
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
STATE_FILE = "telegram_offset.txt"


def gerar_conteudo_com_fallback(client, contents):
    modelos = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    ultimo_erro = None
    for idx, modelo in enumerate(modelos):
        try:
            resp = client.models.generate_content(
                model=modelo,
                contents=contents,
            )
            return resp.text
        except Exception as e:
            ultimo_erro = e
            if idx < len(modelos) - 1:
                time.sleep(1.5)
    raise ultimo_erro


def criar_servico_drive():
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive.readonly"]
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def listar_arquivos_drive(service):
    arquivos = {}
    page_token = None
    query = f"'{FOLDER_ID}' in parents and trashed = false"
    while True:
        res = service.files().list(
            q=query,
            pageSize=1000,
            fields="nextPageToken, files(id, name)",
            pageToken=page_token,
        ).execute()
        for f in res.get("files", []):
            arquivos[f["name"]] = f["id"]
        page_token = res.get("nextPageToken")
        if not page_token:
            break
    return arquivos


def baixar_texto_drive(service, file_id, max_bytes=None):
    request = service.files().get_media(fileId=file_id)
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request, chunksize=10 * 1024 * 1024)
    done = False
    while not done:
        _, done = downloader.next_chunk()
        if max_bytes and fh.tell() >= max_bytes:
            break
    return fh.getvalue().decode("utf-8", errors="ignore")


def extrair_trechos_relevantes(texto_completo, termos_busca, janela=2500, max_trechos=12):
    trechos = []
    texto_lower = texto_completo.lower()
    posicoes_usadas = []

    for termo in termos_busca:
        if len(termo) < 3:
            continue
        inicio = 0
        while len(trechos) < max_trechos:
            idx = texto_lower.find(termo.lower(), inicio)
            if idx == -1:
                break
            inicio = idx + len(termo)
            if any(abs(idx - p) < janela for p in posicoes_usadas):
                continue
            posicoes_usadas.append(idx)
            ini_recorte = max(0, idx - 600)
            fim_recorte = min(len(texto_completo), idx + janela)
            trechos.append(texto_completo[ini_recorte:fim_recorte])
    return trechos


def responder_consulta_juridica(pergunta, service, mapa_drive):
    client = genai.Client(api_key=GEMINI_API_KEY)

    indice_texto = ""
    if "indice_tematico_leis.txt" in mapa_drive:
        indice_texto = baixar_texto_drive(service, mapa_drive["indice_tematico_leis.txt"])

    prompt_roteamento = f"""
Analise a consulta jurídica abaixo e o índice temático do repositório de leis.
Retorne APENAS um JSON válido com:
- "arquivos": lista de até 4 nomes exatos de arquivos (ex: ["repositorio_leis_parte_12.txt"]) mais prováveis de conterem a norma. Se não houver certeza pelo índice, inclua ["repositorio_leis_parte_1.txt", "repositorio_leis_parte_2.txt"].
- "termos": lista de 3 a 6 termos-chave exatos para localizar os artigos no texto (ex: ["14.133", "dispensa de licitação", "art. 75"]).

Consulta: {pergunta}

Índice Temático:
{indice_texto[:28000]}
"""
    raw_json = gerar_conteudo_com_fallback(client, prompt_roteamento).strip()
    raw_json = re.sub(r"^```json\s*|\s*```$", "", raw_json, flags=re.MULTILINE).strip()

    try:
        plano = json.loads(raw_json)
        arquivos_alvo = plano.get("arquivos", [])[:4]
        termos = plano.get("termos", [])
    except Exception:
        arquivos_alvo = ["repositorio_leis_parte_1.txt", "repositorio_leis_parte_2.txt"]
        termos = [p for p in re.findall(r"\w+", pergunta) if len(p) > 4][:5]

    contexto_coletado = []
    for nome_arq in arquivos_alvo:
        if nome_arq in mapa_drive:
            conteudo_arq = baixar_texto_drive(service, mapa_drive[nome_arq])
            trechos = extrair_trechos_relevantes(conteudo_arq, termos)
            for t in trechos:
                contexto_coletado.append(f"[FONTE: {nome_arq}]\n{t}")

    contexto_final = "\n\n---\n\n".join(contexto_coletado)[:120000]

    prompt_resposta = f"""
Você é o {BOT_NOME}, assistente jurídico especialista na legislação brasileira.
Responda à consulta abaixo com base rigorosa nos dispositivos legais extraídos do acervo.
Cite o número exato da lei/decreto, artigos, incisos, esfera federativa (Federal, Estadual/PE, Distrital, Municipal ou Internacional) e o arquivo de origem ([FONTE: ...]).
Estruture a resposta de forma clara, técnica e direta para leitura no Telegram.

Consulta: {pergunta}

Trechos extraídos do acervo:
{contexto_final if contexto_final else "Nenhum trecho literal localizado nos arquivos selecionados."}
"""
    return gerar_conteudo_com_fallback(client, prompt_resposta)


def enviar_mensagem_telegram(chat_id, texto):
    partes = [texto[i : i + 4000] for i in range(0, len(texto), 4000)]
    for parte in partes:
        requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json={"chat_id": chat_id, "text": parte},
            timeout=30,
        )


def processar_fila_telegram():
    offset = 0
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            conteudo = f.read().strip()
            if conteudo.isdigit():
                offset = int(conteudo)

    resp = requests.get(
        f"{TELEGRAM_API}/getUpdates",
        params={"offset": offset, "timeout": 10},
        timeout=20,
    ).json()

    updates = resp.get("result", [])
    if not updates:
        print(f"[{BOT_NOME}] Nenhuma nova mensagem na fila.")
        return

    service = criar_servico_drive()
    mapa_drive = listar_arquivos_drive(service)

    novo_offset = offset
    for upd in updates:
        novo_offset = max(novo_offset, upd["update_id"] + 1)
        msg = upd.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        texto = msg.get("text", "").strip()

        if not texto or chat_id not in ALLOWED_CHAT_IDS:
            continue

        if texto in ("/start", "/ajuda"):
            enviar_mensagem_telegram(
                chat_id,
                f"⚖️ {BOT_NOME} ativo.\n\n"
                "Conectado ao acervo legislativo completo (175 blocos • 41 ramos do Direito • 6 esferas federativas).\n"
                "Envie sua dúvida jurídica indicando, se desejar, a norma ou esfera (Federal, Pernambuco, Municipal, etc.).",
            )
            continue

        enviar_mensagem_telegram(chat_id, f"🔍 {BOT_NOME} consultando o acervo legislativo...")
        try:
            resposta = responder_consulta_juridica(texto, service, mapa_drive)
            enviar_mensagem_telegram(chat_id, resposta)
        except Exception as e:
            enviar_mensagem_telegram(chat_id, f"⚠️ Erro ao processar consulta no {BOT_NOME}: {e}")

    with open(STATE_FILE, "w") as f:
        f.write(str(novo_offset))


if __name__ == "__main__":
    processar_fila_telegram()
