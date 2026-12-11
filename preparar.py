"""Monta dados_repo/itens_med.parquet: itens de pregões eletrônicos de medicamentos, mar-set/2026.

Lê só os zips de dados_repo/ (não chama a API). Ver dados_repo/LEIAME.md.

Deduplicação: o arquivo de itens traz versões antigas do mesmo item (ex.: uma linha "em andamento"
de maio e outra "homologado" de junho). Fica só a versão mais recente de cada (id_compra, numero_item_compra),
pela maior data_atualizacao_pncp e, em empate, pelo maior srk_pncp_item_compra e pela data_resultado mais recente.
"""
import re
import zipfile
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).resolve().parent / "dados_repo"
MESES = ["03", "04", "05", "06", "07", "08", "09"]

COLS_COMPRA = ["id_compra", "modalidade_nome", "orgao_entidade_cnpj", "orgao_entidade_esfera_id",
               "unidade_orgao_uf_sigla", "unidade_orgao_codigo_ibge", "objeto_compra", "srp",
               "data_publicacao_pncp", "data_abertura_proposta_pncp",
               # campos extras conhecidos na publicação
               "usuario_nome", "modo_disputa_nome_pncp", "amparo_legal_codigo_pncp", "orgao_entidade_poder_id",
               "valor_total_estimado", "data_encerramento_proposta_pncp"]
COLS_ITEM = ["id_compra", "numero_item_compra", "descricao_resumida", "descricao_detalhada", "material_ou_servico",
             "valor_unitario_estimado", "valor_total", "quantidade", "unidade_medida", "orcamento_sigiloso",
             "criterio_julgamento_nome", "situacao_compra_item", "tipo_beneficio_nome", "tem_resultado",
             "valor_unitario_resultado",
             # campos extras conhecidos na publicação
             "cod_item_catalogo", "codigo_classe", "incentivo_produtivo_basico",
             "margem_preferencia_normal", "percentual_margem_preferencia_normal"]
# usadas só para escolher a versão mais recente do item; descartadas depois
COLS_VERSAO = ["data_atualizacao_pncp", "srk_pncp_item_compra", "data_resultado"]
# cod_fornecedor e nome_fornecedor nunca são lidos (usecols)

RX_MED = re.compile(r"medicament|farmac|remedio|psicotropic|comprimid|ampola|mg/ml|xarope|injetave")
NUMS = ["valor_unitario_estimado", "valor_total", "quantidade", "valor_unitario_resultado"]
SIT = {1: "andamento", 2: "homologado", 3: "cancelado", 4: "deserto", 5: "fracassado"}


def norm(s):
    s = s.fillna("").str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii")
    return s.str.lower()


def ler(nome, cols):
    with zipfile.ZipFile(PASTA / nome) as z:
        with z.open(z.namelist()[0]) as f:
            return pd.read_csv(f, sep=";", encoding="utf-8", quotechar='"', dtype=str, usecols=cols)


def pct(s):
    return (100 * s / s.sum()).round(1)


def main():
    # 1-2. compras: pregões eletrônicos de medicamentos
    compras = pd.concat([ler(f"compra_2026_{m}.csv.zip", COLS_COMPRA) for m in MESES], ignore_index=True)
    compras = compras[compras.modalidade_nome == "Pregão - Eletrônico"].drop(columns="modalidade_nome")
    compras = compras.drop_duplicates("id_compra", keep="last")
    obj = norm(compras.objeto_compra)
    compras = compras[obj.str.contains(RX_MED) & ~obj.str.contains("veterin")]
    ids = set(compras.id_compra)
    print(f"Pregões eletrônicos de medicamentos: {len(compras):,} compras")

    # 3. itens dessas compras (filtra por id já na leitura de cada mês)
    partes = []
    linhas_brutas = 0
    for m in MESES:
        it = ler(f"compra_item_2026_{m}.csv.zip", COLS_ITEM + COLS_VERSAO)
        it = it[it.id_compra.isin(ids)]
        linhas_brutas += len(it)
        partes.append(it)
    itens = pd.concat(partes, ignore_index=True)

    # deduplicação: versão mais recente de cada item
    itens["_srk"] = pd.to_numeric(itens.srk_pncp_item_compra, errors="coerce")
    itens = itens.sort_values(["data_atualizacao_pncp", "_srk", "data_resultado"], na_position="first")
    andamento_bruto = (itens.situacao_compra_item == "1").mean()
    itens = itens.drop_duplicates(["id_compra", "numero_item_compra"], keep="last")
    itens = itens.drop(columns=COLS_VERSAO + ["_srk"])

    # 4. junta e exclui veterinários pela descrição do item
    df = itens.merge(compras, on="id_compra", how="inner", validate="many_to_one")
    desc = norm(df.descricao_resumida) + " " + norm(df.descricao_detalhada)
    vet = desc.str.contains("veterin")
    df = df[~vet].copy()

    # 5. tipos
    for c in NUMS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["numero_item_compra"] = pd.to_numeric(df.numero_item_compra, errors="coerce").astype("Int64")
    df["situacao_compra_item"] = pd.to_numeric(df.situacao_compra_item, errors="coerce").astype("Int64")
    for c in ["valor_total_estimado", "percentual_margem_preferencia_normal"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ["data_publicacao_pncp", "data_abertura_proposta_pncp", "data_encerramento_proposta_pncp"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in ["srp", "orcamento_sigiloso", "tem_resultado", "incentivo_produtivo_basico", "margem_preferencia_normal"]:
        df[c] = df[c].map({"True": True, "False": False}).astype("boolean")
    saida = PASTA / "itens_med.parquet"
    df.to_parquet(saida, index=False)

    # 6. resumo
    print(f"Itens: {linhas_brutas:,} linhas no arquivo -> {len(itens):,} após deduplicar "
          f"-> {len(df):,} após excluir {int(vet.sum()):,} itens veterinários")
    print(f"Compras com pelo menos 1 item: {df.id_compra.nunique():,}")
    print(f"% em andamento antes de deduplicar: {100 * andamento_bruto:.1f}% | depois: "
          f"{100 * (df.situacao_compra_item == 1).mean():.1f}%")
    print(f"Salvo em {saida} ({saida.stat().st_size / 1e6:.1f} MB)\n")

    mes = df.data_publicacao_pncp.dt.strftime("%Y-%m")
    t = pd.crosstab(mes, df.situacao_compra_item.map(SIT), normalize="index").mul(100).round(1)
    t = t.reindex(columns=list(SIT.values()), fill_value=0.0)
    t.insert(0, "itens", mes.value_counts().sort_index())
    t.insert(1, "compras", df.groupby(mes).id_compra.nunique())
    t.index.name = "mes_publicacao"
    print("% de cada situação por mês de publicação (itens):")
    print(t.to_string(), "\n")

    esf = pd.DataFrame({
        "% compras": pct(df.drop_duplicates("id_compra").orgao_entidade_esfera_id.value_counts()),
        "% itens": pct(df.orgao_entidade_esfera_id.value_counts()),
    })
    esf.index.name = "esfera"
    print("% por esfera (F federal, E estadual, M municipal, D distrital, N não informada):")
    print(esf.to_string())


if __name__ == "__main__":
    main()
