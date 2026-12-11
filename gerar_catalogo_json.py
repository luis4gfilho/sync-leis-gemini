import os
import re
import json

REPO_DIR = "./leis"
OUTPUT_FILE = "catalogo_leis.json"
EXTENSOES_VALIDAS = (".md", ".txt", ".json", ".csv", ".html", ".xml")
MAX_BYTES_BLOCO = 70 * 1024 * 1024

REGRAS_KELSEN = [
    (1, "Constituição / Emendas", ["emenda constitucional", "constituicao", "constituição", "adct"]),
    (2, "Tratados Internacionais", ["tratado", "convencao internacional", "convenção internacional", "pacto internacional", "protocolo adicional"]),
    (3, "Leis Complementares", ["lei complementar", "lc nº", "lc n°", "lc "]),
    (4, "Leis Ordinárias e MPs", ["lei ordinária", "lei ordinaria", "medida provisória", "medida provisoria", "decreto-lei", "lei nº", "lei n°", "lei federal", "lei estadual", "lei municipal"]),
    (6, "Normas Reguladoras", ["agência nacional", "agencia nacional", "anvisa", "aneel", "anatel", "anp", "ans", "antt", "ana", "bacen", "cvm", "conanda", "conama", "anpd"]),
    (7, "Jurisprudência e Súmulas", ["súmula", "sumula", "acórdão", "acordao", "recurso extraordinário", "recurso especial", "adi ", "adpf ", "tema de repercussão"]),
    (5, "Decretos e Atos Infralegais", ["decreto", "resolução", "resolucao", "portaria", "instrução normativa", "instrucao normativa", "regimento"]),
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


def classificar_kelsen(texto_lower):
    for grau, rotulo, palavras in REGRAS_KELSEN:
        if any(p in texto_lower for p in palavras):
            return grau, rotulo
    return 5, "Decretos e Atos Infralegais"


def classificar_esfera(texto_lower):
    for esfera, palavras in REGRAS_ESFERA:
        if any(p in texto_lower for p in palavras):
            return esfera
    return "Nacional"


def classificar_tema(texto_lower):
    for tema, palavras in REGRAS_TEMA:
        if any(p in texto_lower for p in palavras):
            return tema
    return "Direito Administrativo"


def extrair_titulo_ementa(rel_path, conteudo):
    linhas = [l.strip(" #*=-_\t\r\n") for l in conteudo[:2500].splitlines() if len(l.strip(" #*=-_\t\r\n")) > 8]
    titulo = linhas[0][:140] if linhas else os.path.basename(rel_path)
    ementa = " ".join(linhas[1:4])[:260] if len(linhas) > 1 else f"Norma indexada a partir de {rel_path}."
    return titulo, ementa


def gerar_catalogo():
    registros = []
    parte = 1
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
                if bytes_atuais + bloco_bytes > MAX_BYTES_BLOCO and bytes_atuais > 0:
                    parte += 1
                    bytes_atuais = 0
                bytes_atuais += bloco_bytes

                amostra_lower = f"{rel_path} {conteudo[:1200]}".lower()
                grau, classe = classificar_kelsen(amostra_lower)
                esfera = classificar_esfera(amostra_lower)
                tema = classificar_tema(amostra_lower)
                titulo, ementa = extrair_titulo_ementa(rel_path, conteudo)

                # Chaves compactas para manter 320k+ normas abaixo do teto de 100 MB do GitHub
                registros.append({
                    "t": titulo,
                    "e": ementa,
                    "es": esfera,
                    "k": grau,
                    "c": classe,
                    "tm": tema,
                    "f": f"repositorio_leis_parte_{parte}.txt",
                    "p": rel_path
                })
            except Exception:
                pass

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(registros, out, ensure_ascii=False, separators=(",", ":"))

    tamanho_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"Catálogo gerado com {len(registros)} normas ({tamanho_mb:.2f} MB) em '{OUTPUT_FILE}'.")


if __name__ == "__main__":
    gerar_catalogo()
