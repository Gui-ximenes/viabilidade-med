"""Confere que modelo_risco.prever() dá exatamente a mesma nota que o treino para os itens de teste de julho.
Também gera modelo_risco/exemplo.json e modelo_risco/exemplo_saida.json (usados pelo teste do pacote).

Precisa dos dados de treino (dados_repo/), por isso fica fora do pacote. Rodar depois do treino.py.
"""
import json
import warnings

import numpy as np
import pandas as pd

import treino
from modelo_risco import prever, variaveis as V
from modelo_risco.prever import _artefatos

warnings.filterwarnings("ignore")


def para_formulario(g):
    """Linhas de uma compra (colunas do PNCP) -> dicts no formato do prever()."""
    r = g.iloc[0]
    data = lambda v: None if pd.isna(v) else pd.Timestamp(v).isoformat()
    compra = {
        "cnpj_orgao": r.orgao_entidade_cnpj, "uf": r.unidade_orgao_uf_sigla, "esfera": r.orgao_entidade_esfera_id,
        "poder": r.orgao_entidade_poder_id, "srp": None if pd.isna(r.srp_original) else bool(r.srp_original),
        "modo_disputa": r.modo_disputa_nome_pncp, "amparo_legal_codigo": str(r.amparo_legal_codigo_pncp),
        "valor_total_estimado": float(r.valor_total_estimado), "data_publicacao": data(r.data_publicacao_pncp),
        "data_abertura_propostas": data(r.data_abertura_proposta_pncp),
        "data_encerramento_propostas": data(r.data_encerramento_proposta_pncp),
        "n_itens": int(r.n_itens_compra), "soma_valor_itens": float(r.soma_itens), "orcamento_sigiloso": False,
    }
    itens = [{
        "descricao": x.descricao_resumida, "descricao_detalhada": x.descricao_detalhada,
        "unidade_medida": x.unidade_medida, "quantidade": float(x.quantidade),
        "valor_unitario_estimado": float(x.valor_unitario_estimado), "valor_total": float(x.valor_total),
        "beneficio": x.tipo_beneficio_nome, "criterio_julgamento": x.criterio_julgamento_nome,
        "margem_preferencia": None if pd.isna(x.margem_original) else bool(x.margem_original),
        "percentual_margem": None if pd.isna(x.percentual_margem_preferencia_normal)
        else float(x.percentual_margem_preferencia_normal),
    } for x in g.itertuples()]
    limpa = lambda dct: {k: (None if (not isinstance(v, (list, dict)) and pd.isna(v)) else v) for k, v in dct.items()}
    return limpa(compra), [limpa(i) for i in itens]


def main():
    d, _, _ = treino.preparar()
    art, modelos, _, _ = _artefatos()
    bruto = pd.read_parquet(treino.ENTRADA)[["id_compra", "numero_item_compra", "srp", "margem_preferencia_normal"]]
    d = d.merge(bruto.rename(columns={"srp": "srp_original", "margem_preferencia_normal": "margem_original"}),
                on=["id_compra", "numero_item_compra"], how="left")
    d.index = range(len(d))
    referencia = {}
    for alvo, y in [("falha", "y_falha"), ("deserto", "y_deserto")]:
        # mesma base do treino: o modelo de deserto só usa itens homologados ou desertos
        x = d.copy() if alvo == "falha" else d[d.situacao_compra_item.isin([2, 4])].copy()
        for h, chave in treino.HIST.items():
            x[h], x["n_" + h], _, _ = treino.historico(x, y, chave)
        referencia[alvo] = pd.Series(modelos[alvo].predict(V.matriz_lgbm(x, art["categorias"][alvo])), index=x.index)

    teste = d[d.grupo == "teste"]
    dif = {"falha": [], "deserto": []}
    exemplo = None
    for id_compra, g in teste.groupby("id_compra"):
        compra, itens = para_formulario(g)
        saida = prever(compra, itens)
        for alvo in dif:
            obtido = pd.Series([s[f"risco_{alvo}"] for s in saida], index=g.index)
            idx = g.index.intersection(referencia[alvo].index)
            dif[alvo].append(float(np.abs(obtido.loc[idx] - referencia[alvo].loc[idx].round(4)).max()))
        if exemplo is None and 4 <= len(g) <= 8 and len({s["faixa_falha"] for s in saida}) >= 2:
            exemplo = ({"compra": compra, "itens": itens}, saida)

    for alvo, v in dif.items():
        print(f"{alvo}: {len(v)} compras de julho | maior diferença prever x treino = {max(v):.2e}")
        assert max(v) < 1e-4, f"prever() diverge do treino em {alvo}"
    entrada, saida = exemplo
    pasta = treino.PACOTE
    (pasta / "exemplo.json").write_text(json.dumps(entrada, ensure_ascii=False, indent=2), encoding="utf-8")
    (pasta / "exemplo_saida.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK. Exemplo com {len(entrada['itens'])} itens salvo em modelo_risco/exemplo.json")


if __name__ == "__main__":
    main()
