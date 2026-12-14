import os
import re
import gzip
import glob
import json

REPO_DIR = "./leis"
MANIFEST_FILE = "catalogo_manifest.json"
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")
MAX_BYTES_BLOCO_DRIVE = 70 * 1024 * 1024
REGISTROS_POR_SHARD = 450000

ESFERAS_LISTA = [
    "Nacional",
    "Pernambuco",
    "Estadual (Outros Estados)",
    "Municipal (Pernambuco)",
    "Municipal (Outros Municípios)",
    "Distrital",
    "Internacional",
]

TIPOS_NORMA_LISTA = [
    "Constituição / Emenda",
    "Tratado / Convenção Internacional",
    "Lei Complementar",
    "Lei Ordinária",
    "Medida Provisória / Decreto-Lei",
    "Decreto",
    "Resolução / Portaria / IN",
    "Súmula / Jurisprudência",
    "Outro Ato Normativo",
]

REGRAS_KELSEN = [
    (1, ["emenda constitucional", "constituicao", "constituição", "adct"]),
    (2, ["tratado", "convencao internacional", "convenção internacional", "pacto internacional", "protocolo adicional"]),
    (3, ["lei complementar", "lc nº", "lc n°", "lc "]),
    (4, ["lei ordinária", "lei ordinaria", "medida provisória", "medida provisoria", "decreto-lei", "lei nº", "lei n°", "lei federal", "lei estadual", "lei municipal"]),
    (6, ["agência nacional", "agencia nacional", "anvisa", "aneel", "anatel", "anp", "ans", "antt", "ana", "bacen", "cvm", "conanda", "conama", "anpd"]),
    (7, ["súmula", "sumula", "acórdão", "acordao", "recurso extraordinário", "recurso especial", "adi ", "adpf ", "tema de repercussão"]),
    (5, ["decreto", "resolução", "resolucao", "portaria", "instrução normativa", "instrucao normativa", "regimento"]),
]

REGRAS_TEMA = [
    ("Direito da Criança, Adolescente e Juventude", ["criança", "crianca", "adolescente", "eca", "8.069", "juventude", "12.852", "primeira infância", "primeira infancia", "13.257", "conselho tutelar", "sinase", "socioeducativo"]),
    ("Direito Administrativo", ["licitação", "licitacao", "14.133", "8.666", "improbidade", "8.429", "servidor", "8.112", "processo administrativo", "9.784", "concessão", "convênio", "convenio", "organização administrativa", "18.139", "18.487"]),
    ("Direito Constitucional", ["constituição", "constituicao", "emenda constitucional", "mandado de segurança", "habeas corpus", "direitos fundamentais", "controle de constitucionalidade"]),
    ("Direito Financeiro e Orçamentário", ["orçamento", "orcamento", "4.320", "responsabilidade fiscal", "lrf", "lc 101", "ppa", "ldo", "loa", "plano plurianual", "lei orçamentária", "crédito suplementar"]),
    ("Direito Tributário", ["tributário", "tributario", "ctn", "5.172", "imposto", "icms", "iss", "ipi", "irpf", "simples nacional", "taxa", "contribuição"]),
    ("Direito Digital e Proteção de Dados", ["lgpd", "13.709", "proteção de dados", "marco civil da internet", "12.965", "governo digital", "14.129"]),
    ("Direito Civil", ["código civil", "codigo civil", "10.406", "obrigações", "contratos", "responsabilidade civil", "família", "sucessões"]),
    ("Direito Processual Civil", ["processo civil", "13.105", "cpc", "ação civil pública", "juizados especiais", "9.099"]),
    ("Direito Penal", ["código penal", "codigo penal", "2.848", "execução penal", "7.210", "maria da penha", "11.340", "drogas", "11.343"]),
    ("Direito Processual Penal", ["processo penal", "3.689", "cpp", "inquérito", "prisão preventiva", "tribunal do júri"]),
    ("Direito do Trabalho", ["clt", "5.452", "trabalhista", "fgts", "8.036", "salário mínimo"]),
    ("Direito Previdenciário", ["previdenciário", "previdenciario", "8.213", "8.212", "inss", "aposentadoria"]),
    ("Direito Ambiental", ["ambiental", "meio ambiente", "6.938", "florestal", "12.651", "licenciamento ambiental"]),
    ("Direito Urbanístico", ["urbanístico", "urbanistico", "estatuto da cidade", "10.257", "plano diretor", "reurb", "13.465", "habitação", "moradia"]),
    ("Direito Educacional", ["educação", "educacao", "ldb", "9.394", "fundeb", "14.113", "ensino"]),
    ("Direito Sanitário e Saúde", ["sus", "8.080", "sanitário", "sanitario", "anvisa", "planos de saúde", "saúde", "saude", "hospitalar"]),
    ("Direito do Consumidor", ["consumidor", "8.078", "cdc", "procon", "superendividamento"]),
    ("Direito Eleitoral", ["eleitoral", "4.737", "9.504", "partidos políticos", "ficha limpa", "tse", "prestação de contas"]),
    ("Direito Empresarial", ["empresarial", "6.404", "falência", "recuperação judicial", "11.101"]),
    ("Direitos Humanos e Assistência Social", ["direitos humanos", "assistência social", "loas", "8.742", "suas", "idoso", "10.741", "pessoa com deficiência", "13.146"]),
]

TEMAS_LISTA = [t[0] for t in REGRAS_TEMA]

MUNICIPIOS_PE = [
    "recife", "jaboatão", "jaboatao", "olinda", "caruaru", "petrolina", "paulista",
    "cabo de santo agostinho", "camaragibe", "garanhuns", "vitória de santo antão",
    "igarassu", "são lourenço da mata", "abreu e lima", "ipojuca", "santa cruz do capibaribe",
    "serra talhada", "araripina", "gravatá", "carpina", "goiana", "belo jardim",
    "arcoverde", "ouricuri", "escada", "pesqueira", "surubim", "palmares", "joão alfredo"
]


def classificar_kelsen(texto_lower):
    for grau, palavras in REGRAS_KELSEN:
        if any(p in texto_lower for p in palavras):
            return grau
    return 5


def classificar_tipo_norma_idx(titulo_lower, caminho_lower):
    amostra = f"{caminho_lower} {titulo_lower}"
    if any(p in amostra for p in ["constituicao", "constituição", "emenda constitucional", "adct"]):
        return 0
    if any(p in amostra for p in ["tratado", "convencao internacional", "convenção internacional", "pacto internacional"]):
        return 1
    if any(p in amostra for p in ["lei complementar", "lc nº", "lc n°"]):
        return 2
    if any(p in amostra for p in ["medida provisoria", "medida provisória", "decreto-lei"]):
        return 4
    if any(p in amostra for p in ["lei ordinaria", "lei ordinária", "lei nº", "lei n°", "lei federal", "lei estadual", "lei municipal"]):
        return 3
    if any(p in amostra for p in ["decreto", "decreto legislativo"]):
        return 5
    if any(p in amostra for p in ["resolucao", "resolução", "portaria", "instrucao normativa", "instrução normativa", "deliberacao", "deliberação"]):
        return 6
    if any(p in amostra for p in ["sumula", "súmula", "acordao", "acórdão", "jurisprudencia", "adi ", "adpf "]):
        return 7
    return 8


def classificar_esfera_idx(rel_path_lower, cabecalho_lower):
    # 1. Prioridade absoluta para o caminho de pastas do repositório ctresb/leis
    partes_caminho = rel_path_lower.replace("\\", "/").split("/")

    if "internacional" in partes_caminho or "tratados" in partes_caminho:
        return 6  # Internacional
    if "federal" in partes_caminho or "nacional" in partes_caminho or "uniao" in partes_caminho:
        return 0  # Nacional
    if "distrital" in partes_caminho or "df" in partes_caminho:
        return 5  # Distrital

    if "estadual" in partes_caminho or "estaduais" in partes_caminho:
        if "pe" in partes_caminho or "pernambuco" in partes_caminho or "pernambuco" in cabecalho_lower or "alepe" in cabecalho_lower:
            return 1  # Pernambuco
        return 2  # Estadual (Outros Estados)

    if "municipal" in partes_caminho or "municipais" in partes_caminho:
        if "pe" in partes_caminho or any(m in rel_path_lower for m in MUNICIPIOS_PE) or "-pe" in cabecalho_lower or "/pe" in cabecalho_lower:
            return 3  # Municipal (Pernambuco)
        return 4  # Municipal (Outros Municípios)

    # 2. Fallback pelo cabeçalho oficial (primeiros 450 caracteres do documento)
    if any(p in cabecalho_lower for p in ["estado de pernambuco", "governo do estado de pernambuco", "assembleia legislativa do estado de pernambuco", "alepe", "doe/pe"]):
        return 1  # Pernambuco
    if any(p in cabecalho_lower for p in ["prefeitura do recife", "câmara municipal do recife", "município do recife", "- pe", "/pe"]):
        return 3  # Municipal (Pernambuco)
    if any(p in cabecalho_lower for p in ["lei municipal", "câmara municipal", "prefeitura municipal", "lei orgânica do município"]):
        return 4  # Municipal (Outros Municípios)
    if any(p in cabecalho_lower for p in ["lei estadual", "decreto estadual", "assembleia legislativa", "constituição do estado"]):
        return 2  # Estadual (Outros Estados)
    if any(p in cabecalho_lower for p in ["distrito federal", "câmara legislativa do distrito federal", "lei distrital"]):
        return 5  # Distrital
    if any(p in cabecalho_lower for p in ["convenção internacional", "tratado internacional", "organização das nações unidas"]):
        return 6  # Internacional

    return 0  # Nacional


def classificar_tema_idx(texto_lower):
    for idx, (_, palavras) in enumerate(REGRAS_TEMA):
        if any(p in texto_lower for p in palavras):
            return idx
    return 1  # Direito Administrativo


def extrair_titulo_ementa(rel_path, conteudo):
    # Se o arquivo de origem for JSON estruturado, extrai os campos limpos sem chaves brutas
    if rel_path.lower().endswith(".json"):
        try:
            obj = json.loads(conteudo)
            if isinstance(obj, dict):
                titulo = str(obj.get("titulo") or obj.get("title") or obj.get("nome") or os.path.basename(rel_path)).strip()
                ementa = str(obj.get("ementa") or obj.get("descricao") or obj.get("resumo") or obj.get("texto", "")[:200]).strip()
                if titulo:
                    return titulo[:140], (ementa[:200] if ementa else rel_path)
        except Exception:
            pass

    linhas = []
    for l in conteudo[:1800].splitlines():
        limpa = re.sub(r'^(titulo|title|ementa|tipo|numero|data)\s*:\s*', '', l.strip(" #*=-_{}\"',\t\r\n"), flags=re.IGNORECASE).strip(' "')
        if len(limpa) > 8:
            linhas.append(limpa)

    titulo = linhas[0][:140] if linhas else os.path.basename(rel_path)
    ementa = " ".join(linhas[1:3])[:200] if len(linhas) > 1 else rel_path
    return titulo, ementa


def salvar_shard(shard_idx, buffer_registros):
    nome_arquivo = f"catalogo_parte_{shard_idx}.json.gz"
    with gzip.open(nome_arquivo, "wt", encoding="utf-8", compresslevel=6) as gz:
        json.dump(buffer_registros, gz, ensure_ascii=False, separators=(",", ":"))
    tamanho_mb = os.path.getsize(nome_arquivo) / (1024 * 1024)
    print(f"Shard {nome_arquivo} salvo: {len(buffer_registros)} normas ({tamanho_mb:.2f} MB)")
    return nome_arquivo


def gerar_catalogo():
    for antigo in glob.glob("catalogo_parte_*.json.gz"):
        os.remove(antigo)

    buffer_registros = []
    shards = []
    total_normas = 0
    parte_drive = 1
    bytes_atuais = 0

    for root, dirs, files in os.walk(REPO_DIR):
        dirs[:] = sorted([d for d in dirs if not d.startswith(".")])
        for file in sorted(files):
            if not file.endswith(EXTENSOES_VALIDAS):
                continue
            filepath = os.path.join(root, file)
            rel_path = os.path.relpath(filepath, REPO_DIR)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    conteudo = f.read()

                bloco_bytes = len(f"\n{'='*60}\nARQUIVO: {rel_path}\n{'='*60}\n\n{conteudo}\n".encode("utf-8"))
                if bytes_atuais + bloco_bytes > MAX_BYTES_BLOCO_DRIVE and bytes_atuais > 0:
                    parte_drive += 1
                    bytes_atuais = 0
                bytes_atuais += bloco_bytes

                rel_lower = rel_path.lower()
                cabecalho_lower = conteudo[:450].lower()
                amostra_lower = f"{rel_lower} {conteudo[:1200].lower()}"

                titulo, ementa = extrair_titulo_ementa(rel_path, conteudo)
                grau = classificar_kelsen(amostra_lower)
                esfera_idx = classificar_esfera_idx(rel_lower, cabecalho_lower)
                tema_idx = classificar_tema_idx(amostra_lower)
                tipo_idx = classificar_tipo_norma_idx(titulo.lower(), rel_lower)

                # Tupla compacta de 7 posições: [titulo, ementa, esfera_idx, grau_kelsen, tema_idx, parte_drive, tipo_idx]
                buffer_registros.append([titulo, ementa, esfera_idx, grau, tema_idx, parte_drive, tipo_idx])
                total_normas += 1

                if len(buffer_registros) >= REGISTROS_POR_SHARD:
                    shards.append(salvar_shard(len(shards) + 1, buffer_registros))
                    buffer_registros = []
            except Exception:
                pass

    if buffer_registros:
        shards.append(salvar_shard(len(shards) + 1, buffer_registros))

    manifest = {
        "total": total_normas,
        "esferas": ESFERAS_LISTA,
        "temas": TEMAS_LISTA,
        "tipos": TIPOS_NORMA_LISTA,
        "shards": shards
    }
    with open(MANIFEST_FILE, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, ensure_ascii=False, indent=2)

    print(f"Concluído! {total_normas} normas indexadas em {len(shards)} arquivos compactados.")


if __name__ == "__main__":
    gerar_catalogo()
