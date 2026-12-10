import os
import json
import time
from collections import defaultdict
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

REPO_DIR = "./leis"
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
SERVICE_ACCOUNT_INFO = json.loads(os.environ["GCP_SERVICE_ACCOUNT"])

# 70 MB por arquivo x 203 arquivos = ~14,2 GB (preserva 100% da base nos seus 5 TB)
MAX_BYTES_POR_ARQUIVO = 70 * 1024 * 1024
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")
ARQUIVO_INDICE = "indice_tematico_leis.txt"

# 41 Áreas Temáticas (28 originais + Criança/Juventude + 12 áreas identificadas na taxonomia jurídica)
TEMAS_JURIDICOS = {
    "direito_administrativo": [
        "licitacao", "licitação", "14.133", "8.666", "improbidade", "8.429", "servidor publico",
        "8.112", "administrativo", "processo administrativo", "9.784", "desapropriacao", "concessao"
    ],
    "direito_aeronautico": [
        "aeronautico", "aeronáutico", "codigo brasileiro de aeronautica", "7.565", "aviacao civil",
        "aviação civil", "anac", "aeroporto", "espaco aereo", "espaço aéreo", "aeronave"
    ],
    "direito_agrario": [
        "agrario", "agrário", "estatuto da terra", "4.504", "reforma agraria", "reforma agrária",
        "incra", "imovel rural", "imóvel rural", "usucapiao rural", "agricola", "agrícola"
    ],
    "direito_ambiental": [
        "ambiental", "meio ambiente", "6.938", "florestal", "12.651", "ibama", "icmbio",
        "unidades de conservacao", "9.985", "crimes ambientais", "9.605", "licenciamento ambiental"
    ],
    "direito_bancario_e_mercado_de_capitais": [
        "sistema financeiro nacional", "4.595", "mercado de capitais", "6.385", "cvm", "banco central",
        "bacen", "instituicao financeira", "instituição financeira", "pix", "valores mobiliarios"
    ],
    "direito_civil": [
        "codigo civil", "código civil", "10.406", "obrigacoes", "obrigações", "contratos",
        "direito das coisas", "responsabilidade civil", "prescricao", "decadencia"
    ],
    "direito_compliance_e_anticorrupcao": [
        "anticorrupcao", "anticorrupção", "12.846", "compliance", "lavagem de dinheiro", "9.613",
        "integridade", "conflito de interesses", "12.813", "lei das estatais", "13.303"
    ],
    "direito_constitucional": [
        "constituicao", "constituição", "emenda constitucional", "adct", "supremo tribunal", "stf",
        "acao direta de inconstitucionalidade", "adi", "adpf", "mandado de seguranca", "12.016", "habeas corpus"
    ],
    "direito_crianca_adolescente_e_juventude": [
        "crianca", "criança", "adolescente", "eca", "8.069", "juventude", "12.852", "primeira infancia",
        "primeira infância", "13.257", "conselho tutelar", "sinase", "12.594", "assistencia social", "loas"
    ],
    "direito_cultural_e_patrimonio_historico": [
        "cultura", "rouanet", "8.313", "paulo gustavo", "aldir blanc", "patrimonio historico",
        "patrimônio histórico", "iphan", "tombamento", "decreto-lei 25", "audiovisual"
    ],
    "direito_desportivo": [
        "desportivo", "esporte", "lei pele", "lei pelé", "9.615", "lei geral do esporte", "14.597",
        "atleta", "torcedor", "10.671", "justica desportiva", "justiça desportiva", "cbf"
    ],
    "direito_digital_e_protecao_de_dados": [
        "protecao de dados", "proteção de dados", "lgpd", "13.709", "marco civil da internet",
        "12.965", "anpd", "governo digital", "14.129", "assinatura eletronica", "14.063", "inteligencia artificial"
    ],
    "direito_do_consumidor": [
        "consumidor", "8.078", "cdc", "procon", "relacao de consumo", "relação de consumo",
        "superendividamento", "14.181", "vicio do produto", "pratica abusiva"
    ],
    "direito_do_trabalho": [
        "clt", "consolidacao das leis do trabalho", "consolidação das leis do trabalho", "5.452",
        "trabalhista", "fgts", "8.036", "salario minimo", "salário mínimo", "terceirizacao", "empregado"
    ],
    "direito_economico": [
        "economico", "econômico", "cade", "12.529", "concorrencia", "concorrência", "ordem economica",
        "ordem econômica", "abuso do poder economico", "defesa da concorrencia", "livre iniciativa"
    ],
    "direito_educacional": [
        "educacao", "educação", "ldb", "diretrizes e bases da educacao", "9.394", "fundeb",
        "14.113", "plano nacional de educacao", "pne", "ensino superior", "prouni", "fies"
    ],
    "direito_eleitoral": [
        "eleitoral", "codigo eleitoral", "código eleitoral", "4.737", "lei das eleicoes", "9.504",
        "partidos politicos", "9.096", "inelegibilidade", "ficha limpa", "lc 64", "tse"
    ],
    "direito_empresarial": [
        "empresarial", "sociedades por acoes", "6.404", "falencia", "falência", "recuperacao judicial",
        "11.101", "sociedade limitada", "junta comercial", "8.934", "duplicata", "cheque", "titulo de credito"
    ],
    "direito_energetico": [
        "energia eletrica", "energia elétrica", "petroleo", "petróleo", "9.478", "gas natural",
        "gás natural", "biocombustiveis", "biocombustíveis", "geracao distribuida", "14.300", "setor eletrico"
    ],
    "direito_espacial": [
        "espacial", "agencia espacial brasileira", "agência espacial brasileira", "aeb", "8.854",
        "satelite", "satélite", "lancamento espacial", "lançamento espacial", "alcantara", "alcântara", "orbita"
    ],
    "direito_familia_e_sucessoes": [
        "familia", "família", "casamento", "uniao estavel", "união estável", "divorcio", "divórcio",
        "alimentos", "5.478", "guarda compartilhada", "inventario", "inventário", "testamento", "sucessoes"
    ],
    "direito_financeiro": [
        "financeiro", "4.320", "orcamento", "orçamento", "responsabilidade fiscal", "lrf", "lc 101",
        "lei diretrizes orcamentarias", "ldo", "loa", "ppa", "credito publico", "divida publica"
    ],
    "direito_imobiliario": [
        "imobiliario", "imobiliário", "inquilinato", "locacao", "locação", "8.245", "incorporacao imobiliaria",
        "4.591", "alienacao fiduciaria", "9.514", "condominio", "condomínio", "multipropriedade"
    ],
    "direito_infraestrutura_e_licitacoes": [
        "parceria publico-privada", "parceria público-privada", "ppp", "11.079", "concessoes", "8.987",
        "saneamento basico", "11.445", "14.026", "ferrovias", "rodovias", "infraestrutura"
    ],
    "direito_internacional_privado": [
        "internacional privado", "lindb", "lei de introducao", "4.657", "homologacao de sentenca estrangeira",
        "cooperacao juridica internacional", "conflito de leis no espaco", "extradicao", "migracao", "13.445"
    ],
    "direito_internacional_publico": [
        "internacional publico", "internacional público", "tratado", "convencao internacional",
        "convenção internacional", "onu", "mercosul", "oea", "direitos humanos", "relacoes exteriores"
    ],
    "direito_maritimo": [
        "maritimo", "marítimo", "tribunal maritimo", "2.180", "portos", "12.815", "navegacao",
        "navegação", "9.432", "antaq", "marinha mercante", "embarcacao", "embarcação", "agua jurisdicional"
    ],
    "direito_militar": [
        "militar", "codigo penal militar", "código penal militar", "cpm", "1.001",
        "processo penal militar", "cppm", "1.002", "estatuto dos militares", "6.880", "forcas armadas"
    ],
    "direito_minerario": [
        "minerario", "minerário", "codigo de mineracao", "código de mineração", "decreto-lei 227",
        "anm", "agencia nacional de mineracao", "lavra", "cfem", "garimpo", "recursos minerais"
    ],
    "direito_notarial_e_registral": [
        "notarial", "registral", "cartorio", "cartório", "8.935", "registros publicos", "registros públicos",
        "6.015", "protesto de titulos", "9.492", "tabeliao", "tabelião", "oficial de registro"
    ],
    "direito_penal": [
        "codigo penal", "código penal", "2.848", "execucao penal", "execução penal", "7.210",
        "drogas", "11.343", "maria da penha", "11.340", "hediondos", "8.072", "organizacao criminosa", "12.850"
    ],
    "direito_previdenciario": [
        "previdenciario", "previdenciário", "previdencia social", "previdência social", "8.213",
        "custeio", "8.212", "inss", "aposentadoria", "beneficio previdenciario", "rgps", "rpps"
    ],
    "direito_processual_civil": [
        "processo civil", "13.105", "cpc", "juizados especiais", "9.099", "acao civil publica", "7.347",
        "execucao", "recurso especial", "recurso extraordinario", "tutela provisoria", "arbitragem", "9.307"
    ],
    "direito_processual_do_trabalho": [
        "processo do trabalho", "justica do trabalho", "justiça do trabalho", "tst", "trt",
        "reclamacao trabalhista", "reclamação trabalhista", "dissidio", "dissídio", "execucao trabalhista"
    ],
    "direito_processual_penal": [
        "processo penal", "3.689", "cpp", "inquerito policial", "inquérito policial", "prisao preventiva",
        "tribunal do juri", "tribunal do júri", "interceptacao telefonica", "9.296", "juiz das garantias"
    ],
    "direito_propriedade_intelectual": [
        "propriedade intelectual", "propriedade industrial", "9.279", "direitos autorais", "9.610",
        "inpi", "patente", "marca", "software", "9.609", "cultivares", "9.456"
    ],
    "direito_regulatorio": [
        "regulatorio", "regulatório", "agencia reguladora", "agência reguladora", "13.848",
        "aneel", "anatel", "anp", "anvisa", "ans", "antt", "ana", "regulacao", "regulação"
    ],
    "direito_sanitario_e_medico": [
        "sanitario", "sanitário", "medico", "médico", "sus", "sistema unico de saude", "8.080",
        "8.142", "vigilancia sanitaria", "vigilância sanitária", "9.782", "planos de saude", "9.656", "bioetica"
    ],
    "direito_securitario": [
        "securitario", "securitário", "seguro privado", "resseguro", "lc 126", "susep",
        "previdencia complementar", "previdência complementar", "lc 109", "apolice", "apólice", "sinistro"
    ],
    "direito_tributario": [
        "tributario", "tributário", "ctn", "5.172", "imposto", "icms", "iss", "ipi", "irpf", "irpj",
        "execucao fiscal", "6.830", "simples nacional", "lc 123", "reforma tributaria"
    ],
    "direito_urbanistico": [
        "urbanistico", "urbanístico", "estatuto da cidade", "10.257", "parcelamento do solo", "6.766",
        "plano diretor", "regularizacao fundiaria", "reurb", "13.465", "metropole", "13.089"
    ]
}

# 6 Filtros Territoriais e de Esfera Federativa
ESFERAS_TERRITORIAIS = {
    "esfera_federal": [
        "uniao", "união", "presidencia da republica", "presidência da república", "congresso nacional",
        "lei federal", "decreto federal", "medida provisoria", "medida provisória", "diario oficial da uniao", "dou"
    ],
    "esfera_estadual": [
        "lei estadual", "decreto estadual", "assembleia legislativa", "governo do estado",
        "constituicao estadual", "constituição estadual", "diario oficial do estado", "doe"
    ],
    "esfera_pernambuco": [
        "pernambuco", "recife", "assembleia legislativa do estado de pernambuco", "alepe",
        "governo do estado de pernambuco", "jaboatao", "jaboatão", "olinda", "caruaru", "petrolina"
    ],
    "esfera_distrital": [
        "distrito federal", "lei distrital", "decreto distrital", "camara legislativa do distrito federal",
        "cldf", "governo do distrito federal", "gdf", "brasilia", "brasília"
    ],
    "esfera_municipal": [
        "lei municipal", "decreto municipal", "camara municipal", "câmara municipal", "prefeitura municipal",
        "municipio de", "município de", "lei organica", "lei orgânica", "plano diretor municipal"
    ],
    "esfera_internacional": [
        "tratado internacional", "convencao internacional", "convenção internacional", "acordo internacional",
        "protocolo adicional", "organizacao das nacoes unidas", "onu", "mercosul", "oea", "ratificacao"
    ]
}

def criar_servico_drive():
    creds = service_account.Credentials.from_service_account_info(
        SERVICE_ACCOUNT_INFO, scopes=["https://www.googleapis.com/auth/drive"]
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)

def listar_arquivos_drive(service):
    partes = {}
    indice_id = None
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
            nome = f["name"]
            if nome.startswith("repositorio_leis_parte_") and nome.endswith(".txt"):
                partes[nome] = f["id"]
            elif nome == ARQUIVO_INDICE:
                indice_id = f["id"]

        page_token = resultados.get("nextPageToken")
        if not page_token:
            break

    return partes, indice_id

def atualizar_arquivo_com_retry(service, file_id, caminho_local, max_tentativas=5):
    # Envia em blocos fatiados de 10 MB para evitar BrokenPipeError em arquivos de 70 MB
    chunk_10mb = 10 * 1024 * 1024
    for tentativa in range(1, max_tentativas + 1):
        try:
            media = MediaFileUpload(
                caminho_local,
                mimetype="text/plain",
                chunksize=chunk_10mb,
                resumable=True
            )
            request = service.files().update(fileId=file_id, media_body=media)
            response = None
            while response is None:
                _, response = request.next_chunk(num_retries=3)
            return service
        except Exception as erro:
            print(f"Aviso no upload de {caminho_local} (tentativa {tentativa}/{max_tentativas}): {erro}")
            if tentativa == max_tentativas:
                raise
            time.sleep(3 * tentativa)
            # Renova a conexão SSL/HTTP antes da próxima tentativa
            service = criar_servico_drive()

def classificar_dicionario(texto_lower, dicionario):
    encontrados = []
    for chave, palavras in dicionario.items():
        if any(p in texto_lower for p in palavras):
            encontrados.append(chave)
    return encontrados

def consolidar_e_atualizar():
    service = criar_servico_drive()

    destinos, indice_id = listar_arquivos_drive(service)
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

    mapa_temas = defaultdict(lambda: defaultdict(int))
    mapa_esferas = defaultdict(lambda: defaultdict(int))
    pastas_por_parte = defaultdict(set)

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

                    # Indexação temática e territorial via caminho + ementa inicial (1500 chars)
                    pasta_raiz = rel_path.split(os.sep)[0] if os.sep in rel_path else "raiz"
                    pastas_por_parte[nome_atual].add(pasta_raiz)
                    amostra_lower = f"{rel_path} {conteudo[:1500]}".lower()

                    for tema in classificar_dicionario(amostra_lower, TEMAS_JURIDICOS):
                        mapa_temas[tema][nome_atual] += 1

                    for esfera in classificar_dicionario(amostra_lower, ESFERAS_TERRITORIAIS):
                        mapa_esferas[esfera][nome_atual] += 1

                except Exception:
                    pass
        if limite_atingido:
            print(f"Aviso: Limite de {max_partes} arquivos atingido.")
            break

    if not outfile.closed:
        outfile.close()

    # Gera o relatório completo com as 41 áreas jurídicas + 6 esferas territoriais
    with open(ARQUIVO_INDICE, "w", encoding="utf-8") as idx_file:
        idx_file.write("MAPA TEMÁTICO E TERRITORIAL DA BASE DE LEIS (GUIA PARA OS GEMS)\n")
        idx_file.write("=" * 78 + "\n")
        idx_file.write("Como cada Gem aceita até 10 arquivos, selecione as partes de maior densidade\n")
        idx_file.write("por ramo jurídico e/ou esfera federativa:\n\n")

        idx_file.write("=" * 78 + "\n")
        idx_file.write("SEÇÃO 1: FILTROS TERRITORIAIS E ESFERAS FEDERATIVAS (6 ESFERAS)\n")
        idx_file.write("=" * 78 + "\n")
        for esfera in sorted(ESFERAS_TERRITORIAIS.keys()):
            idx_file.write(f"\n>>> {esfera}\n")
            ranking = sorted(mapa_esferas[esfera].items(), key=lambda x: x[1], reverse=True)
            if not ranking:
                idx_file.write("    (Nenhuma ocorrência mapeada)\n")
            else:
                for nome_parte, qtd in ranking[:15]:
                    idx_file.write(f"    - {nome_parte}: {qtd} normas/arquivos encontrados\n")

        idx_file.write("\n" + "=" * 78 + "\n")
        idx_file.write("SEÇÃO 2: RAMOS DO DIREITO (41 ÁREAS TEMÁTICAS)\n")
        idx_file.write("=" * 78 + "\n")
        for tema in sorted(TEMAS_JURIDICOS.keys()):
            idx_file.write(f"\n>>> {tema}\n")
            ranking = sorted(mapa_temas[tema].items(), key=lambda x: x[1], reverse=True)
            if not ranking:
                idx_file.write("    (Nenhuma ocorrência mapeada)\n")
            else:
                for nome_parte, qtd in ranking[:15]:
                    idx_file.write(f"    - {nome_parte}: {qtd} normas/arquivos encontrados\n")

        idx_file.write("\n" + "=" * 78 + "\n")
        idx_file.write("SEÇÃO 3: ESTRUTURA DE PASTAS ORIGINAIS POR ARQUIVO GERADO\n")
        idx_file.write("=" * 78 + "\n\n")
        for nome_parte in arquivos_gerados:
            pastas = ", ".join(sorted(pastas_por_parte[nome_parte]))
            idx_file.write(f"- {nome_parte} -> Pastas: [{pastas}]\n")

    print(f"Consolidados {len(arquivos_gerados)} arquivos de até 70 MB. Iniciando envio fatiado para o Drive...")

    for idx, nome_arquivo in enumerate(arquivos_gerados, start=1):
        if nome_arquivo in destinos:
            service = atualizar_arquivo_com_retry(service, destinos[nome_arquivo], nome_arquivo)
            os.remove(nome_arquivo)
            time.sleep(0.3)
            if idx % 10 == 0 or idx == len(arquivos_gerados):
                print(f"Progresso upload: {idx}/{len(arquivos_gerados)} arquivos atualizados no Drive.")

    if indice_id:
        service = atualizar_arquivo_com_retry(service, indice_id, ARQUIVO_INDICE)
        print(f"Índice temático '{ARQUIVO_INDICE}' atualizado com sucesso no Drive!")
    else:
        print(f"Aviso: Crie um arquivo vazio chamado '{ARQUIVO_INDICE}' na pasta do Drive para receber o mapa temático.")

    print("Sincronização completa finalizada com sucesso!")

if __name__ == "__main__":
    consolidar_e_atualizar()
