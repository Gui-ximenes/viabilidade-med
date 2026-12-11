"""Testa a cada 60 s se a API do PNCP voltou a responder (até 15 min) e mede a velocidade."""
import time
import requests

B = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
P = dict(dataInicial="20260115", dataFinal="20260115", codigoModalidadeContratacao=6, pagina=1, tamanhoPagina=50)
LOG = __file__.replace(".py", ".log")


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")


inicio = time.time()
while time.time() - inicio < 15 * 60:
    t = time.time()
    try:
        r = requests.get(B, params=P, timeout=60)
    except Exception as e:  # rede
        log(f"erro {e!r}")
        time.sleep(60)
        continue
    log(f"lista status={r.status_code} {time.time() - t:.2f}s")
    if r.ok:
        j = r.json()
        log(f"totalRegistros={j.get('totalRegistros')} totalPaginas={j.get('totalPaginas')}")
        # mede itens e vê quando o limite volta
        for i, x in enumerate(j["data"][:30]):
            u = f"https://pncp.gov.br/api/pncp/v1/orgaos/{x['orgaoEntidade']['cnpj']}/compras/{x['anoCompra']}/{x['sequencialCompra']}/itens"
            t = time.time()
            r2 = requests.get(u, params=dict(pagina=1, tamanhoPagina=500), timeout=60)
            n = len(r2.json()) if r2.ok else -1
            log(f"itens {i} status={r2.status_code} n={n} {time.time() - t:.2f}s")
            if r2.status_code == 429:
                log("429 nos itens apos %d chamadas" % (i + 1))
                break
            time.sleep(1)
        log("FIM_OK")
        break
    time.sleep(60)
else:
    log("FIM_SEM_LIBERAR")
