import os
import gzip
import json

REPO_DIR = "./leis"
MANIFEST_FILE = "catalogo_manifest.json"
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")
MAX_BYTES_BLOCO_DRIVE = 70 * 1024 * 1024
REGISTROS_POR_SHARD = 450000  # ~15-20 MB compactado por arquivo .json.gz

REGRAS_KELSEN = [
    (1, "1. Constituição e Emendas", ["emenda constitucional", "constituicao", "constituição", "adct"]),
    (2, "2. Tratados Internacionais", ["tratado", "convencao internacional", "convenção internacional", "pacto internacional", "protocolo adicional"]),
    (3, "3. Leis Complementares", ["lei complementar", "lc nº", "lc n°", "lc "]),
    (4, "4. Leis Ordinárias e MPs", ["lei ordinária", "lei ordinaria", "medida provisória", "medida provisoria", "decreto-lei", "lei nº", "lei n°", "lei federal", "lei estadual", "lei municipal"]),
    (6, "6. Normas Reguladoras", ["agência nacional", "agencia nacional", "anvisa", "aneel", "anatel", "anp", "ans", "antt", "ana", "bacen", "cvm", "conanda", "conama", "anpd"]),
    (7, "7. Jurisprudência e Súmulas", ["súmula", "sumula", "acórdão", "acordao", "recurso extraordinário", "recurso especial", "adi ", "adpf ", "tema de repercussão"]),
    (5, "5. Decretos e Atos Infralegais", ["decreto", "resolução", "resolucao", "portaria", "instrução normativa", "instrucao normativa", "regimento"]),
]

REGRAS_ESFERA = [
    ("Pernambuco", ["pernambuco", "alepe", "recife", "jaboatão", "jaboatao", "olinda", "caruaru", "petrolina"]),
    ("Internacional", ["onu", "oea", "mercosul", "tratado internacional", "convenção internacional", "convencao internacional"]),
    ("Municipal", ["lei municipal", "decreto municipal", "câmara municipal", "camara municipal", "prefeitura municipal", "lei orgânica", "lei organica"]),
    ("Distrital", ["distrito federal", "lei distrital", "decreto distrital", "cldf", "brasília", "brasilia"]),
    ("Estadual", ["lei estadual", "decreto estadual", "assembleia legislativa", "constituição estadual", "constituicao estadual"]),
]

REGRAS_TEMA = [
    ("Direito da Criança, Adolescente e Juventude", ["criança", "crianca", "adolescente", "eca", "8.069", "juventude", "12.852", "primeira infância", "primeira infancia", "13.257", "conselho tutelar", "sinase"]),
    ("Direito Administrativo", ["licitação", "licitacao", "14.133", "8.666", "improbidade", "8.429", "servidor", "8.112", "processo administrativo", "9.784", "concessão"]),
    ("Direito Constitucional", ["constituição", "constituicao", "emenda constitucional", "mandado de segurança", "habeas corpus", "direitos fundamentais"]),
    ("Direito Financeiro", ["orçamento", "orcamento", "4.320", "responsabilidade fiscal", "lrf", "lc 101", "ppa", "ldo", "loa"]),
    ("Direito Tributário", ["tributário", "tributario", "ctn", "5.172", "imposto", "icms", "iss", "ipi", "irpf", "simples nacional"]),
    ("Direito Digital e Proteção de Dados", ["lgpd", "13.709", "proteção de dados", "marco civil da internet", "12.965", "governo digital", "14.129"]),
    ("Direito Civil", ["código civil", "codigo civil", "10.406", "obrigações", "contratos", "responsabilidade civil"]),
    ("Direito Processual Civil", ["processo civil", "13.105", "cpc", "ação civil pública", "juizados especiais", "9.099"]),
    ("Direito Penal", ["código penal", "codigo penal", "2.848", "execução penal", "7.210", "maria da penha", "11.340", "drogas", "11.343"]),
    ("Direito Processual Penal", ["processo penal", "3.689", "cpp", "inquérito", "prisão preventiva", "tribunal do júri"]),
    ("Direito do Trabalho", ["clt", "5.452", "trabalhista", "fgts", "8.036", "salário mínimo"]),
    ("Direito Previdenciário", ["previdenciário", "previdenciario", "8.213", "8.212", "inss", "aposentadoria"]),
    ("Direito Ambiental", ["ambiental", "meio ambiente", "6.938", "florestal", "12.651", "licenciamento ambiental"]),
    ("Direito Urbanístico", ["urbanístico", "urbanistico", "estatuto da cidade", "10.257", "plano diretor", "reurb", "13.465"]),
    ("Direito Educacional", ["educação", "educacao", "ldb", "9.394", "fundeb", "14.113"]),
    ("Direito Sanitário e Médico", ["sus", "8.080", "sanitário", "sanitario", "anvisa", "planos de saúde"]),
    ("Direito do Consumidor", ["consumidor", "8.078", "cdc", "procon", "superendividamento"]),
    ("Direito Eleitoral", ["eleitoral", "4.737", "9.504", "partidos políticos", "ficha limpa", "tse"]),
    ("Direito Empresarial", ["empresarial", "6.404", "falência", "recuperação judicial", "11.101"]),
]

ESFERAS_LISTA = ["Nacional", "Pernambuco", "Internacional", "Municipal", "Distrital", "Estadual"]
TEMAS_LISTA = [t[0] for t in REGRAS_TEMA]


def classificar_kelsen(texto_lower):
    for grau, _, palavras in REGRAS_KELSEN:
        if any(p in texto_lower for p in palavras):
            return grau
    return 5


def classificar_esfera_idx(texto_lower):
    for esfera, palavras in REGRAS_ESFERA:
        if any(p in texto_lower for p in palavras):
            return ESFERAS_LISTA.index(esfera)
    return 0


def classificar_tema_idx(texto_lower):
    for idx, (_, palavras) in enumerate(REGRAS_TEMA):
        if any(p in texto_lower for p in palavras):
            return idx
    return 1  # Direito Administrativo


def extrair_titulo_ementa(rel_path, conteudo):
    linhas = [l.strip(" #*=-_\t\r\n") for l in conteudo[:1500].splitlines() if len(l.strip(" #*=-_\t\r\n")) > 8]
    titulo = linhas[0][:120] if linhas else os.path.basename(rel_path)
    ementa = " ".join(linhas[1:3])[:180] if len(linhas) > 1 else rel_path
    return titulo, ementa


def salvar_shard(shard_idx, buffer_registros):
    nome_arquivo = f"catalogo_parte_{shard_idx}.json.gz"
    with gzip.open(nome_arquivo, "wt", encoding="utf-8", compresslevel=6) as gz:
        json.dump(buffer_registros, gz, ensure_ascii=False, separators=(",", ":"))
    tamanho_mb = os.path.getsize(nome_arquivo) / (1024 * 1024)
    print(f"Shard {nome_arquivo} salvo: {len(buffer_registros)} normas ({tamanho_mb:.2f} MB)")
    return nome_arquivo


def gerar_catalogo():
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

                amostra_lower = f"{rel_path} {conteudo[:1000]}".lower()
                grau = classificar_kelsen(amostra_lower)
                esfera_idx = classificar_esfera_idx(amostra_lower)
                tema_idx = classificar_tema_idx(amostra_lower)
                titulo, ementa = extrair_titulo_ementa(rel_path, conteudo)

                # Array posicional compacto: [titulo, ementa, esfera_idx, grau_kelsen, tema_idx, parte_drive]
                buffer_registros.append([titulo, ementa, esfera_idx, grau, tema_idx, parte_drive])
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
        "shards": shards
    }
    with open(MANIFEST_FILE, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, ensure_ascii=False, indent=2)

    print(f"Concluído! {total_normas} normas indexadas em {len(shards)} arquivos compactados.")


if __name__ == "__main__":
    gerar_catalogo()
