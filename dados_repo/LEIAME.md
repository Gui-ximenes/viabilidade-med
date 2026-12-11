# Dados do repositório oficial (baixados em 11/12/2026)

Fonte: https://repositorio.dados.gov.br/seges/comprasgov/pncp/2026/{MM}/
Conteúdo: compras, itens e resultados divulgados pelo Compras.gov.br no PNCP (cerca de 27% dos pregões do país).
Recorte: compras publicadas no PNCP de março a setembro de 2026 (partição pela data_publicacao_pncp da compra).
Arquivos de itens com data de geração 22/11/2026; arquivos de compras de 06/12/2026.

## Arquivos (zip com 1 CSV cada)
- compra_2026_MM.csv.zip: 1 linha por compra (todas as modalidades). Chave: id_compra.
  Colunas úteis: modalidade_nome, orgao_entidade_cnpj, orgao_entidade_esfera_id (NÃO usar orgao_subrogado_esfera_id),
  unidade_orgao_uf_sigla, unidade_orgao_codigo_ibge, objeto_compra, srp, data_publicacao_pncp,
  data_abertura_proposta_pncp, valor_total_estimado, existe_resultado.
- compra_item_2026_MM.csv.zip: 1 linha por item (~300 mil itens/mês). Liga com a compra por id_compra.
  Colunas úteis: numero_item_compra, descricao_resumida, descricao_detalhada, material_ou_servico,
  valor_unitario_estimado, valor_total, quantidade, unidade_medida, orcamento_sigiloso, criterio_julgamento_nome,
  situacao_compra_item (1 andamento, 2 homologado, 3 anulado/revogado/cancelado, 4 deserto, 5 fracassado),
  situacao_compra_item_nome, tipo_beneficio_nome, tem_resultado, valor_unitario_resultado.
- item_resultado_2026_MM.csv.zip: resultados dos itens (o preço homologado já vem no arquivo de itens).

## Formato
- UTF-8, separador `;`, todos os campos entre aspas, decimal com PONTO (ex.: "14257.13000000").
- Há QUEBRAS DE LINHA dentro das descrições: usar um leitor de CSV que respeite aspas (pandas com quotechar='"').

## Cuidados
- NÃO carregar cod_fornecedor nem nome_fornecedor (podem identificar pessoa física).
- nome_pdm/codigo_pdm vêm vazios: padronização de produto por regras.
- O arquivo de itens guarda VERSÕES ANTIGAS do mesmo item: deduplicar por id_compra + numero_item_compra mantendo a maior data_atualizacao_pncp. Sem isso, o "em andamento" fica inflado (36,8% contra 10,4% depois de deduplicar, em medicamentos).
- Medicamentos após deduplicar (preparar.py): 4.683 pregões, 115.415 itens; em andamento ≤10% de mar a jul, 17% em ago e 27% em set.
- Esfera nos pregões de medicamentos (preparar.py): 60% das compras estaduais, 21% municipais, 11% federais.
