"""Treina modelos de risco de falha (deserto/fracassado) e de deserto em itens de pregões de medicamentos.

Entrada: dados_repo/itens_med.parquet (preparar.py) e, se existir, dados_api/itens_med_api.parquet (juntar_api.py).
Não chama a API. Saídas:
  metricas.json                       métricas de todos os conjuntos e modelos
  modelo_risco/modelo_falha.txt       LightGBM do conjunto "+historico" (usado pelo prever.py)
  modelo_risco/modelo_deserto.txt
  modelo_risco/artefatos.json         categorias, unidades, taxas gerais, faixas de risco, métricas de julho
  modelo_risco/historico_orgao.csv    somas de falha/deserto por órgão no treino
  modelo_risco/historico_produto.csv  somas de falha/deserto por produto no treino
  modelo_risco/preco_mediano.csv      preço mediano por produto+unidade no treino

Separação por mês de publicação da compra: treino mar-mai, validação jun (early stopping e escolha do C
da regressão logística), teste jul. Teste extra: julho da API (outros portais) e ago-set (incompletos).
Os dados da API nunca entram no treino.

Três conjuntos de variáveis, para medir o ganho de cada grupo:
  base      as 14 variáveis do Pedido 3
  +compra   modo de disputa, poder, amparo legal, valor estimado da compra, peso do item na compra,
            dias de recebimento de propostas, margem de preferência
  +historico taxa de falha do órgão e do produto (princípio ativo + forma) e preço relativo ao produto,
            calculados só com o treino (mar-mai); no próprio treino, fora da dobra (5 dobras por compra)
O CATMAT (cod_item_catalogo) e a classe não entram: só vêm preenchidos em mar-abr no repositório e quase nunca na API.
usuario_nome não entra: no repositório é sempre Compras.gov.br, então o modelo não aprende nada com ele.
O cálculo das variáveis fica em modelo_risco/variaveis.py, compartilhado com o prever.py.
"""
import json
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from modelo_risco import variaveis as V

RAIZ = Path(__file__).resolve().parent
ENTRADA = RAIZ / "dados_repo" / "itens_med.parquet"
ENTRADA_API = RAIZ / "dados_api" / "itens_med_api.parquet"
PACOTE = RAIZ / "modelo_risco"

# Colunas que só existem depois do resultado (ou definem o alvo): nunca entram como variável.
PROIBIDAS = {"situacao_compra_item", "tem_resultado", "valor_unitario_resultado", "data_resultado",
             "data_atualizacao_pncp", "orcamento_sigiloso", "valor_total_homologado", "existe_resultado"}

CONJUNTOS = {
    "base": (["log_valor_total", "log_valor_unit", "log_qtd", "n_itens_compra", "dias_ate_abertura", "mes", "tem_dose"],
             ["unidade", "beneficio", "criterio", "forma", "srp", "esfera", "regiao"]),
}
CONJUNTOS["+compra"] = (CONJUNTOS["base"][0] + ["log_valor_compra", "peso_item", "dias_propostas", "pct_margem"],
                        CONJUNTOS["base"][1] + ["modo_disputa", "poder", "amparo", "margem"])
CONJUNTOS["+historico"] = (V.VARS_NUM, V.VARS_CAT)
assert CONJUNTOS["+historico"][0][:11] == CONJUNTOS["+compra"][0] and CONJUNTOS["+historico"][1] == CONJUNTOS["+compra"][1]
for _n, _c in CONJUNTOS.values():
    assert not PROIBIDAS & set(_n + _c)

ALVOS = {"y_falha": "falha", "y_deserto": "deserto"}
HIST = {"hist_orgao": "orgao_entidade_cnpj", "hist_produto": "produto"}


def preparar():
    d = pd.read_parquet(ENTRADA).assign(fonte="repo")
    if ENTRADA_API.exists():  # itens de julho baixados da API (outros portais além do Compras.gov.br)
        d = pd.concat([d, pd.read_parquet(ENTRADA_API)], ignore_index=True)
    # conhecidos na publicação; contam todos os itens antes de qualquer filtro
    d["n_itens_compra"] = d.groupby("id_compra").id_compra.transform("size")
    d["soma_itens"] = d.groupby("id_compra").valor_total.transform("sum")

    d = d[d.situacao_compra_item.isin([2, 4, 5])]
    d = d[~d.orcamento_sigiloso.fillna(False).astype(bool)]
    d = d[d.valor_total > 0]

    d = V.variaveis_sem_historico(d)
    d["y_falha"] = d.situacao_compra_item.isin([4, 5]).astype(int)
    d["y_deserto"] = (d.situacao_compra_item == 4).astype(int)  # só vale na base com situação 2 ou 4

    grupo = pd.Series("fora", index=d.index)
    grupo[d.mes.isin([3, 4, 5])] = "treino"
    grupo[d.mes == 6] = "validacao"
    grupo[d.mes == 7] = "teste"
    grupo[d.mes.isin([8, 9])] = "extra"
    # API: só julho, e só para teste (nunca entra no treino nem na validação)
    grupo[d.fonte == "api"] = np.where(d.loc[d.fonte == "api", "mes"] == 7, "teste_api", "fora")
    d["grupo"] = grupo
    # uma compra nunca em dois grupos (o mês vem da publicação da compra, igual para todos os itens)
    assert d.groupby("id_compra").grupo.nunique().max() == 1

    # unidade: top 20 do treino; preço mediano por produto+unidade no treino (não usa o alvo)
    tr = d.grupo == "treino"
    unidades_top = list(d.loc[tr, "unidade"].value_counts().head(20).index)
    d["unidade"] = d.unidade.where(d.unidade.isin(unidades_top), "OUTRA")
    chave = d.produto + "|" + d.unidade
    lp = np.log(d.valor_unitario_estimado.clip(lower=1e-6))
    g = lp[tr].groupby(chave[tr]).agg(["median", "size"])
    g = g[g["size"] >= V.MIN_ITENS_PRECO]
    d = V.aplica_unidade_e_preco(d, unidades_top, g["median"])
    num = [c for c in V.VARS_NUM if c not in {"hist_orgao", "n_hist_orgao", "hist_produto", "n_hist_produto"}]
    d[num] = d[num].astype(float)
    preco = g.rename(columns={"median": "mediana_log_preco", "size": "n_itens"}).rename_axis("chave").reset_index()
    return d, unidades_top, preco


def historico(d, alvo, chave):
    """Taxa suavizada do alvo por chave, só com o treino. No treino, fora da dobra (5 dobras por compra).
    Devolve (taxa, log1p(n)) para todas as linhas e as somas do treino inteiro (para o prever.py)."""
    tr = d.grupo == "treino"
    prior = float(d.loc[tr, alvo].mean())
    taxa = pd.Series(np.nan, index=d.index)
    n = pd.Series(0.0, index=d.index)

    def aplica(fonte, destino):
        g = d.loc[fonte].groupby(chave)[alvo].agg(["sum", "count"])
        t, k = V.taxa_historico(d.loc[destino, chave], g["sum"], g["count"], prior)
        taxa.loc[destino], n.loc[destino] = t.to_numpy(), k.to_numpy()
        return g

    idx_tr = d.index[tr]
    for a, b in GroupKFold(n_splits=5).split(idx_tr, groups=d.loc[idx_tr, "id_compra"]):
        aplica(idx_tr[a], idx_tr[b])
    somas = aplica(idx_tr, d.index[~tr])
    return taxa, n, somas, prior


def metricas(y, p):
    y, p = np.asarray(y), np.asarray(p)
    m = {"n": int(len(y)), "taxa_base": float(y.mean()) if len(y) else None}
    if len(y) == 0 or y.min() == y.max():
        return m
    alto, baixo = p >= np.quantile(p, 0.9), p <= np.quantile(p, 0.1)
    m.update(roc_auc=float(roc_auc_score(y, p)), pr_auc=float(average_precision_score(y, p)),
             pos_top10=float(y[alto].mean()), pos_bottom10=float(y[baixo].mean()))
    return m


def treina_logistica(tr, va, alvo, num, cat):
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("esc", StandardScaler())]), num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
    ])
    melhor = None
    for c in [0.01, 0.1, 1.0, 10.0]:
        m = Pipeline([("pre", pre), ("lr", LogisticRegression(C=c, max_iter=5000))])
        m.fit(tr[num + cat], tr[alvo])
        auc = roc_auc_score(va[alvo], m.predict_proba(va[num + cat])[:, 1])
        if melhor is None or auc > melhor[0]:
            melhor = (auc, c, m)
    m = melhor[2]
    return (lambda x: m.predict_proba(x[num + cat])[:, 1]), {"C": melhor[1], "roc_auc_validacao": float(melhor[0])}


def treina_lgbm(tr, va, alvo, num, cat):
    cats = {c: sorted(tr[c].astype(str).unique()) for c in cat}

    def x(df):
        out = df[num + cat].copy()
        for c in cat:
            v = out[c].astype(str)
            out[c] = pd.Categorical(v.where(v.isin(cats[c])), categories=cats[c])  # categoria nova vira NaN
        return out

    m = lgb.LGBMClassifier(n_estimators=3000, learning_rate=0.03, num_leaves=31, min_child_samples=50,
                           subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
                           random_state=42, verbose=-1)
    m.fit(x(tr), tr[alvo], eval_set=[(x(va), va[alvo])], eval_metric="auc",
          callbacks=[lgb.early_stopping(100, verbose=False)])
    info = {"best_iteration": int(m.best_iteration_), "roc_auc_validacao": float(m.best_score_["valid_0"]["auc"])}
    imp = pd.Series(m.booster_.feature_importance("gain"), index=num + cat)
    info["importancia_gain_pct"] = (100 * imp / imp.sum()).sort_values(ascending=False).round(1).to_dict()
    return (lambda df: m.predict_proba(x(df), num_iteration=m.best_iteration_)[:, 1]), info, m, cats


def main():
    d, unidades_top, preco = preparar()
    print(f"Base: {len(d):,} itens de {d.id_compra.nunique():,} compras (situação 2/4/5, sem sigiloso, valor>0)")
    print(pd.crosstab(d.grupo, d.y_falha, margins=True).rename(columns={0: "homologado", 1: "falha"}).to_string())
    for g_ in ["teste", "teste_api"]:
        s = d[d.grupo == g_]
        print(f"Cobertura {g_}: princípio ativo {100 * s.principio.notna().mean():.0f}% | preço relativo "
              f"{100 * s.preco_rel.notna().mean():.0f}% | órgão com histórico no treino "
              f"{100 * s.orgao_entidade_cnpj.isin(d.loc[d.grupo == 'treino', 'orgao_entidade_cnpj']).mean():.0f}%")
    print()

    resultado = {"proibidas": sorted(PROIBIDAS), "conjuntos": {k: v[0] + v[1] for k, v in CONJUNTOS.items()},
                 "modelos": {}}
    artef = {"versao": date.today().isoformat(), "treino": "mar-mai/2026 (repositório Compras.gov.br)",
             "validacao": "jun/2026", "teste": "jul/2026", "vars_num": V.VARS_NUM, "vars_cat": V.VARS_CAT,
             "unidades_top": unidades_top, "suavizacao": V.SUAVIZACAO, "min_itens_preco": V.MIN_ITENS_PRECO,
             "categorias": {}, "taxa_geral": {}, "faixas": {}, "teste_julho": {}}
    somas_hist = {k: {} for k in HIST}
    linhas = []
    for alvo, arq in [("y_falha", "modelo_falha.txt"), ("y_deserto", "modelo_deserto.txt")]:
        nome_alvo = ALVOS[alvo]
        base = d if alvo == "y_falha" else d[d.situacao_compra_item.isin([2, 4])].copy()
        for h, chave in HIST.items():
            base[h], base["n_" + h], somas, prior = historico(base, alvo, chave)
            somas_hist[h][nome_alvo] = somas
        artef["taxa_geral"][nome_alvo] = prior
        tr, va = base[base.grupo == "treino"], base[base.grupo == "validacao"]
        resultado["modelos"][alvo] = {}
        for nome_conj, (num, cat) in CONJUNTOS.items():
            f_lr, info_lr = treina_logistica(tr, va, alvo, num, cat)
            f_gb, info_gb, gb, cats = treina_lgbm(tr, va, alvo, num, cat)
            if nome_conj == "+historico":
                gb.booster_.save_model(str(PACOTE / arq), num_iteration=gb.best_iteration_)
                artef["categorias"][nome_alvo] = cats
                pv = f_gb(va)
                artef["faixas"][nome_alvo] = {"p50_validacao": float(np.quantile(pv, 0.5)),
                                              "p90_validacao": float(np.quantile(pv, 0.9))}
                artef["teste_julho"][nome_alvo] = metricas(base.loc[base.grupo == "teste", alvo],
                                                           f_gb(base[base.grupo == "teste"]))
                print(f"{alvo} +historico: LightGBM parou em {info_gb['best_iteration']} árvores | "
                      f"importância (gain %): {dict(list(info_gb['importancia_gain_pct'].items())[:10])}")
            res = {"LogReg": {"ajuste": info_lr}, "LightGBM": {"ajuste": info_gb}}
            for nome, f in [("LogReg", f_lr), ("LightGBM", f_gb)]:
                for rotulo, sub in [("teste jul", base[base.grupo == "teste"]),
                                    ("jul API", base[base.grupo == "teste_api"]),
                                    ("extra ago-set*", base[base.grupo == "extra"])]:
                    m = metricas(sub[alvo], f(sub)) if len(sub) else {}
                    res[nome][rotulo] = m
                    linhas.append((alvo, nome_conj, nome, rotulo, "todas", m))
                    if rotulo == "teste jul":
                        for esf in ["M", "E", "F"]:
                            s = sub[sub.esfera == esf]
                            me = metricas(s[alvo], f(s))
                            res[nome][f"{rotulo} esfera {esf}"] = me
                            linhas.append((alvo, nome_conj, nome, rotulo, esf, me))
            resultado["modelos"][alvo][nome_conj] = res

    # artefatos para o prever.py
    for h, nome_csv in [("hist_orgao", "historico_orgao.csv"), ("hist_produto", "historico_produto.csv")]:
        tab = pd.concat({f"{c}_{a}": s[c] for a, s in somas_hist[h].items() for c in ["sum", "count"]}, axis=1)
        tab = tab.rename(columns=lambda c: c.replace("sum_", "soma_").replace("count_", "n_")).fillna(0)
        tab.rename_axis("chave").reset_index().to_csv(PACOTE / nome_csv, index=False, encoding="utf-8")
    preco.to_csv(PACOTE / "preco_mediano.csv", index=False, encoding="utf-8")
    (PACOTE / "artefatos.json").write_text(json.dumps(artef, ensure_ascii=False, indent=2), encoding="utf-8")

    t = pd.DataFrame([{"alvo": a.replace("y_", ""), "variaveis": c, "modelo": mo, "periodo": p, "esfera": e,
                       "n": m.get("n"), "taxa_base": m.get("taxa_base"), "ROC_AUC": m.get("roc_auc"),
                       "PR_AUC": m.get("pr_auc"), "top10": m.get("pos_top10"),
                       "bottom10": m.get("pos_bottom10")} for a, c, mo, p, e, m in linhas])
    for c in ["taxa_base", "top10", "bottom10"]:
        t[c] = (100 * t[c].astype(float)).round(1)
    t[["ROC_AUC", "PR_AUC"]] = t[["ROC_AUC", "PR_AUC"]].astype(float).round(3)
    resultado["tabela"] = t.to_dict(orient="records")
    (RAIZ / "metricas.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=str),
                                        encoding="utf-8")

    pd.set_option("display.width", 220)
    print("\n" + t[t.esfera == "todas"].drop(columns="esfera").to_string(index=False))
    print("\nPor esfera, teste jul, LightGBM:")
    print(t[(t.esfera != "todas") & (t.modelo == "LightGBM")].to_string(index=False))
    print("\n* ago-set ainda têm 17-27% dos itens em andamento (excluídos): taxas e métricas são provisórias.")
    print("taxa_base, top10 e bottom10 em % de falha (ou de deserto, no alvo deserto).")


if __name__ == "__main__":
    main()
