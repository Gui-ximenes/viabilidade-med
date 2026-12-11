"""Monta dados_api/itens_med_api.parquet com os itens já baixados da API (coleta/bruto/).

Mesmo formato de dados_repo/itens_med.parquet, mais a coluna fonte='api'. Pode rodar com a coleta em andamento:
usa só os arquivos de itens já completos (.json). Exclui veterinários pela descrição, como o preparar.py.
A API não traz valor_unitario_resultado nem descrição detalhada separada (fica vazia).
"""
import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent
BRUTO = RAIZ / "coleta" / "bruto"
SAIDA = RAIZ / "dados_api" / "itens_med_api.parquet"


def norm(s):
    return s.fillna("").str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii").str.lower()


def main():
    # compras: das páginas de lista
    compras = {}
    for arq in sorted((BRUTO / "lista").glob("*.json")):
        for c in json.loads(arq.read_text(encoding="utf-8")).get("data", []):
            o, u = c["orgaoEntidade"], c.get("unidadeOrgao") or {}
            k = f"{o['cnpj']}_{c['anoCompra']}_{c['sequencialCompra']}"
            compras[k] = dict(
                id_compra="API" + k, orgao_entidade_cnpj=o["cnpj"], orgao_entidade_esfera_id=o.get("esferaId"),
                unidade_orgao_uf_sigla=u.get("ufSigla"), unidade_orgao_codigo_ibge=u.get("codigoIbge"),
                objeto_compra=c.get("objetoCompra"), srp=c.get("srp"),
                data_publicacao_pncp=c.get("dataPublicacaoPncp"), data_abertura_proposta_pncp=c.get("dataAberturaProposta"),
                data_encerramento_proposta_pncp=c.get("dataEncerramentoProposta"),
                usuario_nome=c.get("usuarioNome"), modo_disputa_nome_pncp=c.get("modoDisputaNome"),
                amparo_legal_codigo_pncp=str((c.get("amparoLegal") or {}).get("codigo")),
                orgao_entidade_poder_id=o.get("poderId"), valor_total_estimado=c.get("valorTotalEstimado"))

    linhas = []
    for arq in sorted((BRUTO / "itens").glob("*.json")):
        k = arq.stem
        if k not in compras:
            continue
        for x in json.loads(arq.read_text(encoding="utf-8")):
            linhas.append(dict(
                compras[k], numero_item_compra=x.get("numeroItem"), descricao_resumida=x.get("descricao"),
                descricao_detalhada="", material_ou_servico=x.get("materialOuServico"),
                valor_unitario_estimado=x.get("valorUnitarioEstimado"), valor_total=x.get("valorTotal"),
                quantidade=x.get("quantidade"), unidade_medida=x.get("unidadeMedida"),
                orcamento_sigiloso=x.get("orcamentoSigiloso"), criterio_julgamento_nome=x.get("criterioJulgamentoNome"),
                situacao_compra_item=x.get("situacaoCompraItem"), tipo_beneficio_nome=x.get("tipoBeneficioNome"),
                tem_resultado=x.get("temResultado"), valor_unitario_resultado=None,
                cod_item_catalogo=x.get("catalogoCodigoItem"), codigo_classe=None,
                incentivo_produtivo_basico=x.get("incentivoProdutivoBasico"),
                margem_preferencia_normal=x.get("aplicabilidadeMargemPreferenciaNormal"),
                percentual_margem_preferencia_normal=x.get("percentualMargemPreferenciaNormal")))
    df = pd.DataFrame(linhas)
    n_compras = df.id_compra.nunique()
    df = df[~norm(df.descricao_resumida).str.contains("veterin")].copy()

    for c in ["valor_unitario_estimado", "valor_total", "quantidade", "valor_unitario_resultado",
              "valor_total_estimado", "percentual_margem_preferencia_normal"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ["numero_item_compra", "situacao_compra_item"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    for c in ["data_publicacao_pncp", "data_abertura_proposta_pncp", "data_encerramento_proposta_pncp"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in ["srp", "orcamento_sigiloso", "tem_resultado", "incentivo_produtivo_basico", "margem_preferencia_normal"]:
        df[c] = df[c].astype("boolean")
    for c in ["cod_item_catalogo", "codigo_classe"]:
        df[c] = df[c].astype("string")
    df["fonte"] = "api"
    SAIDA.parent.mkdir(exist_ok=True)
    df.to_parquet(SAIDA, index=False)

    sit = (100 * df.situacao_compra_item.value_counts(normalize=True)).round(1).sort_index()
    print(f"API: {n_compras:,} compras com itens baixados, {len(df):,} itens (sem veterinários) -> {SAIDA}")
    print("situação (% itens):", sit.to_dict())
    print("esfera (% compras):", (100 * df.drop_duplicates('id_compra').orgao_entidade_esfera_id
                                  .value_counts(normalize=True)).round(1).to_dict())


if __name__ == "__main__":
    main()
