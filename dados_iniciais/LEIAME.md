# Dados iniciais (coletados em 11/12/2026 da API pública do PNCP)

Amostra: pregões eletrônicos (modalidade 6) publicados de 01/08/2026 a 30/09/2026, 2 páginas sorteadas por dia (3.417 compras).
Separador `;`, decimal com vírgula, UTF-8.

## compras_setor.csv (1 linha por compra)
cnpj, ano, seq, data (AAAAMMDD de publicação), uf, esfera (M/E/F/D/N), orgao, objeto,
hom/des/fra/and/can = nº de itens homologados/desertos/fracassados/em andamento/cancelados,
vhom/vdes/vfra = soma de valorTotal por situação (valores com erros de digitação: não usar em R$ absolutos),
mat/srv = nº de itens material/serviço, setor = classificação por palavras-chave no objeto.

## itens_todos.csv (1 linha por item, 96.269 itens, todos os setores)
cnpj, seq, data, uf, esfera, setor, item (numeroItem), unidade, qtd, vunit (valorUnitarioEstimado), vtotal (valorTotal),
ms (M=material/S=serviço), situacao (1 andamento, 2 homologado, 3 cancelado, 4 deserto, 5 fracassado),
beneficio (tipoBeneficioNome), criterio, sigiloso (orcamentoSigiloso), descricao.
Chave da compra = cnpj + seq (não tem anoCompra). Não tem campos da compra como srp e data de abertura.

## itens_med.csv (itens só das compras de medicamentos)
cnpj, ano, seq, uf, esfera, item, descricao, unidade, qtd, vunit, vtotal, situacao, beneficio, criterio, sigiloso. Não tem data.

## previsibilidade_por_setor.csv
ROC-AUC de um Naive Bayes simples por setor (treino até 10/09, teste 11–30/09). Só exploratório.

## Cuidados conhecidos
- Itens de medicamentos ainda "em andamento": 54% (ago) e 71% (set). O teste deve usar meses mais antigos.
- orcamentoSigiloso=True vem sempre com valor 0: descartar.
- Há itens veterinários: excluir descrições com "veterin".
- Valores em R$ têm erros grosseiros (ex.: compras de bilhões): usar log e não somar em R$.
