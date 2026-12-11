"""Coleta pregões eletrônicos (modalidade 6) do PNCP e os itens das compras de medicamentos.

Cada resposta da API é salva em coleta/bruto/ como JSON. Se o script parar, rode de novo:
ele pula o que já baixou. O CSV final é montado depois por montar_csv.py.

Exemplos:
  python coletar.py --inicio 20260115 --fim 20260115          (teste de 1 dia)
  python coletar.py --inicio 20260101 --fim 20260630          (coleta completa)
  python coletar.py ... --paginas-por-dia 0                    (todas as páginas, sem sorteio)
  python coletar.py ... --itens todos                          (itens de todos os setores)
"""
import argparse
import json
import random
import re
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

URL_LISTA = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
URL_ITENS = "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens"
TAM_LISTA = 50   # máximo aceito pela API de consulta
TAM_ITENS = 500

# Mesma regra do preparar.py (objeto da compra sem acento, minúsculo; exclui veterinários)
RX_MED = re.compile(r"medicament|farmac|remedio|psicotropic|comprimid|ampola|mg/ml|xarope|injetave")
RX_VET = re.compile(r"veterin")
PASTA_REPO = Path(__file__).resolve().parent.parent / "dados_repo"


def chaves_repo():
    """(cnpj, ano, seq) das compras que já estão no repositório Compras.gov.br (não precisa baixar de novo)."""
    import zipfile
    import pandas as pd
    chaves = set()
    for arq in sorted(PASTA_REPO.glob("compra_2026_*.csv.zip")):
        with zipfile.ZipFile(arq) as z, z.open(z.namelist()[0]) as f:
            c = pd.read_csv(f, sep=";", encoding="utf-8", quotechar='"', dtype=str,
                            usecols=["orgao_entidade_cnpj", "ano_compra_pncp", "sequencial_compra_pncp"])
        chaves |= set(zip(c.orgao_entidade_cnpj, c.ano_compra_pncp.astype(int), c.sequencial_compra_pncp.astype(int)))
    return chaves

RAIZ = Path(__file__).resolve().parent
BRUTO = RAIZ / "bruto"
LOG = RAIZ / "coleta.log"


def norm(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def log(msg):
    linha = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(linha, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


class Cliente:
    def __init__(self, pausa):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "viabilidade-med (pesquisa academica)"
        self.pausa = pausa
        self.ultima = 0.0
        self.chamadas = 0

    def get(self, url, params):
        """Retorna (status, json). 204/404 viram lista vazia. 429 e erros 5xx esperam e tentam de novo."""
        espera_429 = 60
        tentativas_erro = 0
        while True:
            dt = time.time() - self.ultima
            if dt < self.pausa:
                time.sleep(self.pausa - dt)
            self.ultima = time.time()
            self.chamadas += 1
            try:
                r = self.s.get(url, params=params, timeout=90)
            except requests.RequestException as e:
                tentativas_erro += 1
                if tentativas_erro > 8:
                    raise
                log(f"erro de rede ({e.__class__.__name__}), tentando de novo em {15 * tentativas_erro}s")
                time.sleep(15 * tentativas_erro)
                continue
            if r.status_code == 429:
                self.pausa = min(self.pausa * 1.5, 10.0)  # passa a ir mais devagar
                log(f"429 limite excedido apos {self.chamadas} chamadas, esperando {espera_429}s; "
                    f"nova pausa {self.pausa:.1f}s")
                time.sleep(espera_429)
                espera_429 = min(espera_429 * 2, 900)
                continue
            if r.status_code >= 500:
                tentativas_erro += 1
                if tentativas_erro > 8:
                    r.raise_for_status()
                log(f"HTTP {r.status_code}, tentando de novo em {15 * tentativas_erro}s")
                time.sleep(15 * tentativas_erro)
                continue
            if r.status_code in (204, 404):
                return r.status_code, None
            r.raise_for_status()
            return r.status_code, r.json()


def salvar(caminho, dado):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dado, ensure_ascii=False), encoding="utf-8")
    tmp.replace(caminho)


def pagina_lista(cli, dia, pag):
    arq = BRUTO / "lista" / f"{dia}_p{pag:03d}.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    _, j = cli.get(URL_LISTA, dict(dataInicial=dia, dataFinal=dia, codigoModalidadeContratacao=6,
                                   pagina=pag, tamanhoPagina=TAM_LISTA))
    j = j or {"data": [], "totalPaginas": 0, "totalRegistros": 0}
    salvar(arq, j)
    return j


def itens_compra(cli, cnpj, ano, seq):
    arq = BRUTO / "itens" / f"{cnpj}_{ano}_{seq}.json"
    if arq.exists():
        return False
    todos, pag = [], 1
    while True:
        _, j = cli.get(URL_ITENS.format(cnpj=cnpj, ano=ano, seq=seq), dict(pagina=pag, tamanhoPagina=TAM_ITENS))
        j = j or []
        todos.extend(j)
        if len(j) < TAM_ITENS:
            break
        pag += 1
    salvar(arq, todos)
    return True


def dias(inicio, fim):
    d = datetime.strptime(inicio, "%Y%m%d").date()
    f = datetime.strptime(fim, "%Y%m%d").date()
    while d <= f:
        yield d.strftime("%Y%m%d")
        d += timedelta(days=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inicio", required=True)
    ap.add_argument("--fim", required=True)
    ap.add_argument("--paginas-por-dia", type=int, default=2, help="0 = todas")
    ap.add_argument("--itens", choices=["med", "todos"], default="med")
    ap.add_argument("--pausa", type=float, default=2.0, help="segundos mínimos entre chamadas (aumenta sozinho a cada 429)")
    ap.add_argument("--nao-pular-repo", dest="pular_repo", action="store_false",
                    help="baixa itens mesmo das compras que já estão em dados_repo/")
    ap.add_argument("--semente", type=int, default=42)
    a = ap.parse_args()

    cli = Cliente(a.pausa)
    lista_dias = list(dias(a.inicio, a.fim))
    log(f"INICIO {a.inicio}-{a.fim} ({len(lista_dias)} dias) paginas_por_dia={a.paginas_por_dia} itens={a.itens} pausa={a.pausa}")

    # Etapa 1: listas de compras
    compras = []
    for dia in lista_dias:
        p1 = pagina_lista(cli, dia, 1)
        total = p1.get("totalPaginas") or 0
        if total == 0:
            continue
        if a.paginas_por_dia == 0 or a.paginas_por_dia >= total:
            pags = list(range(1, total + 1))
        else:
            rnd = random.Random(f"{a.semente}-{dia}")
            pags = sorted(rnd.sample(range(1, total + 1), a.paginas_por_dia))
        for pag in pags:
            j = p1 if pag == 1 else pagina_lista(cli, dia, pag)
            compras.extend(j.get("data", []))
        # guarda quais páginas entraram na amostra (página 1 é baixada só para saber o total)
        salvar(BRUTO / "amostra" / f"{dia}.json", {"totalPaginas": total, "paginas": pags})
        log(f"lista {dia}: {total} paginas | {len(compras)} compras acumuladas | {cli.chamadas} chamadas")
    log(f"LISTAS OK: {len(compras)} compras, {cli.chamadas} chamadas ate agora")

    # Etapa 2: itens (medicamentos fora do repositório, ou todos)
    if a.itens == "todos":
        alvo = compras
    else:
        med = [c for c in compras if RX_MED.search(norm(c.get("objetoCompra")))
               and not RX_VET.search(norm(c.get("objetoCompra")))]
        repo = chaves_repo() if a.pular_repo else set()
        alvo = [c for c in med if (c["orgaoEntidade"]["cnpj"], int(c["anoCompra"]), int(c["sequencialCompra"])) not in repo]
        log(f"medicamentos: {len(med)} compras | {len(med) - len(alvo)} ja estao no repositorio")
    # ordem aleatória: se a coleta parar no meio, o que já veio é amostra do período inteiro
    random.Random(a.semente).shuffle(alvo)
    log(f"ITENS: {len(alvo)} compras para baixar itens (ordem aleatoria)")
    t0, novos = time.time(), 0
    for i, c in enumerate(alvo, 1):
        if itens_compra(cli, c["orgaoEntidade"]["cnpj"], c["anoCompra"], c["sequencialCompra"]):
            novos += 1
        if i % 50 == 0 or i == len(alvo):
            vel = (time.time() - t0) / max(novos, 1)
            falta = (len(alvo) - i) * vel / 60
            log(f"itens {i}/{len(alvo)} | ~{falta:.0f} min restantes | {cli.chamadas} chamadas")
    log(f"FIM: {len(compras)} compras, {len(alvo)} com itens, {cli.chamadas} chamadas nesta execucao")


if __name__ == "__main__":
    main()
