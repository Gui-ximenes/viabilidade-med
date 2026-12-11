"""Nota de risco de itens de um pregão eletrônico de medicamentos.

Uso:
    from modelo_risco import prever
    resultado = prever(compra, itens)       # compra: dict; itens: lista de dicts (ver LEIAME.md)

Linha de comando:
    python -m modelo_risco.prever exemplo.json
"""
import json
import sys
from functools import lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import variaveis as V

PASTA = Path(__file__).resolve().parent
ESFERAS = {"M", "E", "F", "D"}
PODERES = {"E", "L", "J", "N"}


@lru_cache(maxsize=1)
def _artefatos():
    art = json.loads((PASTA / "artefatos.json").read_text(encoding="utf-8"))
    modelos = {a: lgb.Booster(model_file=str(PASTA / f"modelo_{a}.txt")) for a in ["falha", "deserto"]}
    hist = {nome: pd.read_csv(PASTA / f"historico_{nome}.csv", dtype={"chave": str}).set_index("chave")
            for nome in ["orgao", "produto"]}
    preco = pd.read_csv(PASTA / "preco_mediano.csv", dtype={"chave": str}).set_index("chave")["mediana_log_preco"]
    return art, modelos, hist, preco


def _faixa(p, f):
    return "alto" if p >= f["p90_validacao"] else ("baixo" if p < f["p50_validacao"] else "medio")


def _tabela(compra, itens):
    """Converte o formulário (compra + itens) para as colunas que o modelo usa (nomes do PNCP)."""
    linhas = []
    for it in itens:
        qtd, unit = it.get("quantidade"), it.get("valor_unitario_estimado")
        total = it.get("valor_total")
        if total is None and qtd is not None and unit is not None:
            total = float(qtd) * float(unit)
        linhas.append({
            "descricao_resumida": it.get("descricao"),
            "descricao_detalhada": it.get("descricao_detalhada") or "",
            "unidade_medida": it.get("unidade_medida"),
            "quantidade": qtd, "valor_unitario_estimado": unit, "valor_total": total,
            "tipo_beneficio_nome": it.get("beneficio"),
            "criterio_julgamento_nome": it.get("criterio_julgamento"),
            "margem_preferencia_normal": it.get("margem_preferencia"),
            "percentual_margem_preferencia_normal": it.get("percentual_margem"),
        })
    d = pd.DataFrame(linhas)
    soma = compra.get("soma_valor_itens")
    if soma is None:
        soma = float(pd.to_numeric(d.valor_total, errors="coerce").fillna(0).sum())
    d = d.assign(
        orgao_entidade_cnpj="".join(ch for ch in str(compra.get("cnpj_orgao", "")) if ch.isdigit()),
        unidade_orgao_uf_sigla=compra.get("uf"),
        orgao_entidade_esfera_id=compra.get("esfera"),
        orgao_entidade_poder_id=compra.get("poder"),
        srp=compra.get("srp"),
        modo_disputa_nome_pncp=compra.get("modo_disputa"),
        amparo_legal_codigo_pncp=str(compra.get("amparo_legal_codigo", "")),
        valor_total_estimado=compra.get("valor_total_estimado"),
        data_publicacao_pncp=pd.to_datetime(compra.get("data_publicacao")),
        data_abertura_proposta_pncp=pd.to_datetime(compra.get("data_abertura_propostas")),
        data_encerramento_proposta_pncp=pd.to_datetime(compra.get("data_encerramento_propostas")),
        n_itens_compra=compra.get("n_itens") or len(itens),
        soma_itens=soma,
    )
    for c in ["quantidade", "valor_unitario_estimado", "valor_total", "valor_total_estimado",
              "percentual_margem_preferencia_normal", "n_itens_compra", "soma_itens"]:
        d[c] = pd.to_numeric(d[c], errors="coerce").astype(float)
    for c in ["descricao_resumida", "descricao_detalhada", "unidade_medida", "tipo_beneficio_nome",
              "criterio_julgamento_nome", "orgao_entidade_cnpj", "unidade_orgao_uf_sigla", "orgao_entidade_esfera_id",
              "orgao_entidade_poder_id", "modo_disputa_nome_pncp", "amparo_legal_codigo_pncp"]:
        d[c] = d[c].astype("string")
    return d


def _variaveis(d, art, hist, preco):
    d = V.variaveis_sem_historico(d)
    d = V.aplica_unidade_e_preco(d, art["unidades_top"], preco)
    por_alvo = {}
    for alvo in ["falha", "deserto"]:
        x = d.copy()
        for nome, chave in [("orgao", "orgao_entidade_cnpj"), ("produto", "produto")]:
            h = hist[nome]
            x[f"hist_{nome}"], x[f"n_hist_{nome}"] = V.taxa_historico(
                x[chave], h[f"soma_{alvo}"], h[f"n_{alvo}"], art["taxa_geral"][alvo])
        por_alvo[alvo] = x
    return d, por_alvo


def prever(compra, itens):
    """Devolve uma lista com o risco de cada item, na mesma ordem de `itens`.

    risco_falha: probabilidade de o item terminar deserto ou fracassado.
    risco_deserto: probabilidade de deserto (ninguém fez proposta), entre itens que não fracassaram.
    faixa: baixo (< mediana da validação), medio, alto (>= 10% de maior risco da validação).
    """
    art, modelos, hist, preco = _artefatos()
    if not itens:
        return []
    avisos_compra = []
    if compra.get("orcamento_sigiloso"):
        return [{"item": i + 1, "aplica": False, "avisos": ["orçamento sigiloso: o modelo não se aplica"]}
                for i in range(len(itens))]
    if compra.get("esfera") not in ESFERAS:
        avisos_compra.append(f"esfera '{compra.get('esfera')}' desconhecida (use M, E, F ou D)")
    if compra.get("poder") not in PODERES:
        avisos_compra.append(f"poder '{compra.get('poder')}' desconhecido (use E, L, J ou N)")
    if compra.get("uf") not in V.REGIAO:
        avisos_compra.append(f"UF '{compra.get('uf')}' desconhecida")

    d = _tabela(compra, itens)
    base, por_alvo = _variaveis(d, art, hist, preco)
    riscos = {}
    for alvo, x in por_alvo.items():
        riscos[alvo] = modelos[alvo].predict(V.matriz_lgbm(x, art["categorias"][alvo]))

    cnpj_conhecido = base.orgao_entidade_cnpj.iloc[0] in hist["orgao"].index
    saida = []
    for i in range(len(itens)):
        r = base.iloc[i]
        avisos = list(avisos_compra)
        if not (r.valor_total > 0):
            saida.append({"item": i + 1, "aplica": False,
                          "avisos": avisos + ["valor total do item precisa ser maior que zero"]})
            continue
        if not cnpj_conhecido:
            avisos.append("órgão sem histórico no treino: usa a taxa geral (nota menos precisa)")
        if pd.isna(r.principio):
            avisos.append("princípio ativo não identificado na descrição")
        elif r.produto not in hist["produto"].index:
            avisos.append("produto sem histórico no treino: usa a taxa geral")
        if pd.isna(r.preco_rel):
            avisos.append("sem preço de referência para este produto e unidade")
        for c in V.VARS_CAT:
            if str(r[c]) not in art["categorias"]["falha"][c]:
                avisos.append(f"valor '{r[c]}' de {c} não visto no treino: tratado como desconhecido")
        saida.append({
            "item": i + 1, "aplica": True,
            "risco_falha": round(float(riscos["falha"][i]), 4),
            "faixa_falha": _faixa(riscos["falha"][i], art["faixas"]["falha"]),
            "risco_deserto": round(float(riscos["deserto"][i]), 4),
            "faixa_deserto": _faixa(riscos["deserto"][i], art["faixas"]["deserto"]),
            "produto": None if pd.isna(r.produto) else r.produto,
            "avisos": avisos,
        })
    return saida


def taxa_geral():
    """Taxas médias do treino, para mostrar junto da nota (ex.: 'média: 20%')."""
    return _artefatos()[0]["taxa_geral"]


if __name__ == "__main__":
    entrada = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(json.dumps({"taxa_geral": taxa_geral(), "itens": prever(entrada["compra"], entrada["itens"])},
                     ensure_ascii=False, indent=2))
