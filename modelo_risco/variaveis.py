"""Cálculo das variáveis do modelo de risco. Usado pelo treino (treino.py) e pela previsão (prever.py),
para que os dois calculem exatamente a mesma coisa.

As colunas de entrada usam os nomes do repositório do PNCP (ver LEIAME.md).
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

PASTA = Path(__file__).resolve().parent
REGRAS = json.loads((PASTA / "regras_forma.json").read_text(encoding="utf-8"))

# Variáveis do modelo final (conjunto "+historico" do treino.py)
VARS_NUM = ["log_valor_total", "log_valor_unit", "log_qtd", "n_itens_compra", "dias_ate_abertura", "mes", "tem_dose",
            "log_valor_compra", "peso_item", "dias_propostas", "pct_margem",
            "hist_orgao", "n_hist_orgao", "hist_produto", "n_hist_produto", "preco_rel"]
VARS_CAT = ["unidade", "beneficio", "criterio", "forma", "srp", "esfera", "regiao",
            "modo_disputa", "poder", "amparo", "margem"]

SUAVIZACAO = 20  # nº de itens "fictícios" com a taxa geral, para órgãos/produtos com pouco histórico
MIN_ITENS_PRECO = 5  # mínimo de itens do produto no treino para calcular o preço mediano

REGIAO = {**dict.fromkeys(["AC", "AM", "AP", "PA", "RO", "RR", "TO"], "N"),
          **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "NE"),
          **dict.fromkeys(["DF", "GO", "MS", "MT"], "CO"),
          **dict.fromkeys(["ES", "MG", "RJ", "SP"], "SE"),
          **dict.fromkeys(["PR", "RS", "SC"], "S")}

RX_DOSE = re.compile(r"\d+ ?(?:mg|mcg|g|ui|ml|%)")
RX_FORMA = [(f, re.compile(REGRAS["regras"][f])) for f in REGRAS["ordem"]]

IGNORAR = set("""lote cota item itens grupo medicamento medicamentos de da do das dos com para sem e em ou
acido cloridrato cloreto sulfato carbonato fosfato acetato citrato maleato succinato besilato bromidrato
hemifumarato fumarato tartarato mesilato sodico sodica potassico potassica calcico monoidratado diidratado
butilbrometo bromidrato valerato propionato dipropionato pamoato oxido hidroxido solucao injetavel comprimido
comprimidos capsula ampola frasco""".split())


def norm(s):
    return s.fillna("").str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii").str.lower()


def forma_texto(t):
    for f, rx in RX_FORMA:
        if rx.search(t):
            return f
    return REGRAS["padrao"]


def forma(unid, res, det):
    """Unidade de medida primeiro (mais confiável), depois descrição resumida, depois detalhada."""
    out = []
    for u, r, d in zip(unid, res, det):
        f = REGRAS["padrao"]
        for t in (u, r, d):
            f = forma_texto(t)
            if f != REGRAS["padrao"]:
                break
        out.append(f)
    return out


def padroniza_unidade(s):
    """'AMPOLA 1,00 ML' -> 'AMPOLA'; 'CÁPSULA' -> 'CAPSULA'; 'UN'/'UND' -> 'UNIDADE'."""
    u = norm(s).str.upper().str.replace(r"\d.*$", "", regex=True).str.strip(" .-/")
    return u.replace({"UN": "UNIDADE", "UND": "UNIDADE", "UNID": "UNIDADE", "CP": "COMPRIMIDO",
                      "COMP": "COMPRIMIDO", "CPR": "COMPRIMIDO", "AMP": "AMPOLA", "FR": "FRASCO",
                      "FRS": "FRASCO", "CAPS": "CAPSULA", "": "VAZIA"})


def principio(desc_norm):
    """1ª palavra com 4+ letras que não seja sal, forma ou palavra genérica. Vazio vira NaN."""
    def um(t):
        for w in re.findall(r"[a-z]{4,}", t):
            if w not in IGNORAR:
                return w
        return None
    return desc_norm.map(um).astype("string")


def variaveis_sem_historico(d):
    """Calcula as variáveis que não dependem do treino. Exige as colunas n_itens_compra e soma_itens
    (nº de itens e soma de valor_total de TODOS os itens da compra). Devolve uma cópia com as variáveis,
    mais 'unidade' ainda sem o corte top-20 e 'produto' (princípio ativo + forma)."""
    d = d.copy()
    d["log_valor_total"] = np.log1p(d.valor_total)
    d["log_valor_unit"] = np.log1p(d.valor_unitario_estimado.clip(lower=0))
    d["log_qtd"] = np.log1p(d.quantidade.clip(lower=0))
    dias = (d.data_abertura_proposta_pncp - d.data_publicacao_pncp).dt.total_seconds() / 86400
    d["dias_ate_abertura"] = dias.clip(-5, 120)
    d["mes"] = d.data_publicacao_pncp.dt.month
    res, det = norm(d.descricao_resumida), norm(d.descricao_detalhada)
    d["tem_dose"] = (res + " " + det).str.contains(RX_DOSE).astype(int)
    d["forma"] = forma(norm(d.unidade_medida), res, det)
    d["unidade"] = padroniza_unidade(d.unidade_medida)
    d["beneficio"] = d.tipo_beneficio_nome.fillna("NA")
    d["criterio"] = d.criterio_julgamento_nome.fillna("NA")
    d["srp"] = d.srp.astype("boolean").astype(str)
    d["esfera"] = d.orgao_entidade_esfera_id.fillna("NA")
    d["regiao"] = d.unidade_orgao_uf_sigla.map(REGIAO).fillna("NA")

    vc = d.valor_total_estimado.where(d.valor_total_estimado > 0, d.soma_itens)
    d["log_valor_compra"] = np.log1p(vc)
    d["peso_item"] = (d.valor_total / vc).clip(0, 1)
    dp = (d.data_encerramento_proposta_pncp - d.data_abertura_proposta_pncp).dt.total_seconds() / 86400
    d["dias_propostas"] = dp.clip(-5, 120)
    d["pct_margem"] = d.percentual_margem_preferencia_normal.fillna(0)
    d["modo_disputa"] = d.modo_disputa_nome_pncp.fillna("NA")
    d["poder"] = d.orgao_entidade_poder_id.fillna("NA")
    d["amparo"] = np.where(d.amparo_legal_codigo_pncp.astype(str) == "1", "art28_I", "outro")
    d["margem"] = d.margem_preferencia_normal.astype("boolean").astype(str)
    d["principio"] = principio(res)
    d["produto"] = d.principio + "|" + d.forma
    return d


def aplica_unidade_e_preco(d, unidades_top, preco_mediano):
    """Corta a unidade nas 20 do treino (resto vira OUTRA) e calcula o preço relativo ao produto+unidade."""
    d["unidade"] = d.unidade.where(d.unidade.isin(unidades_top), "OUTRA")
    chave = d.produto + "|" + d.unidade
    lp = np.log(d.valor_unitario_estimado.clip(lower=1e-6))
    d["preco_rel"] = (lp - chave.map(preco_mediano)).astype(float)
    return d


def taxa_historico(chave, soma, contagem, prior):
    """Taxa suavizada a partir das somas do treino. Chave ausente -> taxa geral; chave vazia -> NaN."""
    s, c = chave.map(soma).fillna(0), chave.map(contagem).fillna(0)
    taxa = ((s + SUAVIZACAO * prior) / (c + SUAVIZACAO)).astype(float)
    n = np.log1p(c.astype(float))
    vazia = chave.isna().to_numpy()
    return taxa.where(~vazia), n.where(~vazia, 0.0)


def matriz_lgbm(d, categorias):
    """Monta a tabela de entrada do LightGBM com as categorias do treino (categoria nova vira NaN)."""
    x = d[VARS_NUM + VARS_CAT].copy()
    x[VARS_NUM] = x[VARS_NUM].astype(float)
    for c in VARS_CAT:
        v = x[c].astype(str)
        x[c] = pd.Categorical(v.where(v.isin(categorias[c])), categories=categorias[c])
    return x
