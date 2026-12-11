# modelo_risco: nota de risco de itens de pregões de medicamentos

Dá, para cada item de um pregão eletrônico de medicamentos, a probabilidade de **falha** (deserto ou fracassado)
e de **deserto** (ninguém fez proposta), usando só dados conhecidos na publicação do edital.

Modelo LightGBM treinado com pregões do Compras.gov.br publicados no PNCP em mar-mai/2026,
validado em jun/2026 e testado em jul/2026.

## Instalação

Python 3.12:

```
pip install -r modelo_risco/requirements.txt
```

## Uso

```python
from modelo_risco import prever
from modelo_risco.prever import taxa_geral

resultado = prever(compra, itens)   # compra: dict, itens: lista de dicts
taxa_geral()                        # {'falha': 0.20, 'deserto': 0.087}: médias do treino, para comparar
```

Pela linha de comando, a partir da pasta acima de `modelo_risco/`:

```
python -m modelo_risco.prever modelo_risco/exemplo.json
python -m modelo_risco.teste_prever          # confere que a instalação dá as notas esperadas
```

Os modelos são carregados uma vez, na primeira chamada. Uma chamada com algumas dezenas de itens leva milissegundos.
Para um site que não seja em Python, coloque `prever()` atrás de uma API (por exemplo, FastAPI com `POST /risco`).

## Entrada

Exemplo completo em `exemplo.json`.

### `compra` (uma vez por pregão)

| Campo | Tipo | Opções / formato |
|---|---|---|
| `cnpj_orgao` | texto | 14 dígitos (pontuação é ignorada) |
| `uf` | texto | sigla: AC, AL, ..., TO |
| `esfera` | texto | `M` municipal, `E` estadual, `F` federal, `D` distrital |
| `poder` | texto | `E` executivo, `J` judiciário, `L` legislativo, `N` não se aplica (legislativo não aparece no treino) |
| `srp` | booleano | registro de preços: `true` / `false` |
| `modo_disputa` | texto | `Aberto` ou `Aberto-Fechado` |
| `amparo_legal_codigo` | texto | `"1"` = Lei 14.133, art. 28, I (pregão); qualquer outro código = "outro" |
| `valor_total_estimado` | número | R$ da compra inteira |
| `data_publicacao` | data ISO | ex. `2026-07-02T18:39:23` |
| `data_abertura_propostas` | data ISO | início do recebimento de propostas |
| `data_encerramento_propostas` | data ISO | fim do recebimento (sessão) |
| `n_itens` | inteiro | opcional; padrão = nº de itens enviados. Informe se mandar só parte dos itens |
| `soma_valor_itens` | número | opcional; padrão = soma de `valor_total` dos itens enviados |
| `orcamento_sigiloso` | booleano | se `true`, o modelo não se aplica |

### `itens` (lista)

| Campo | Tipo | Opções / formato |
|---|---|---|
| `descricao` | texto | ex. "Dipirona sódica 500 mg comprimido". Daqui saem princípio ativo, forma farmacêutica e dose |
| `descricao_detalhada` | texto | opcional |
| `unidade_medida` | texto | Comprimido, Frasco, Ampola, Unidade, Frasco-ampola, Cápsula, Bisnaga, Seringa, Bolsa, Embalagem, Tubete, Sachê, Grama, Caixa, Mililitro, Drágea, Envelope, Rolo, Teste, Litro (outras viram OUTRA) |
| `quantidade` | número | |
| `valor_unitario_estimado` | número | R$ |
| `valor_total` | número | opcional; padrão = quantidade × valor unitário. Precisa ser > 0 |
| `beneficio` | texto | `Não se aplica`, `Participação exclusiva para ME/EPP`, `Cota reservada para ME/EPP` |
| `criterio_julgamento` | texto | `Menor preço` ou `Maior desconto` |
| `margem_preferencia` | booleano | |
| `percentual_margem` | número | 5 ou 10 quando há margem; `null` quando não há |

Textos são comparados exatamente como acima (com acento). Valor fora das opções vira "desconhecido": a nota sai,
mas com um aviso.

## Saída

Uma lista, na ordem dos itens:

```json
{
  "item": 1,
  "aplica": true,
  "risco_falha": 0.3078,
  "faixa_falha": "medio",
  "risco_deserto": 0.2243,
  "faixa_deserto": "alto",
  "produto": "clonazepam|COMPRIMIDO",
  "avisos": []
}
```

- `risco_falha`: probabilidade de deserto ou fracassado. Média do treino: 20%.
- `risco_deserto`: probabilidade de deserto entre itens que não fracassaram. Média do treino: 8,7%.
- `faixa_*`: `baixo` (abaixo da mediana da validação), `medio`, `alto` (entre os 10% de maior risco da validação).
  Cortes em `artefatos.json` → `faixas`.
- `aplica: false`: o modelo não se aplica (orçamento sigiloso ou valor total ≤ 0); vem só `avisos`.
- `avisos`: limitações da nota daquele item (órgão ou produto sem histórico, sem preço de referência,
  valor de campo desconhecido).

## Desempenho (teste de julho/2026, 7.724 itens do Compras.gov.br)

| Alvo | ROC-AUC | Taxa base | Nos 10% de maior risco | Nos 10% de menor risco |
|---|---|---|---|---|
| Falha | 0,757 | 22,5% | 59,1% falham | 3,0% falham |
| Deserto | 0,812 | 11,1% | 46,0% desertos | 1,2% desertos |

Na API do PNCP (outros portais, julho, 54.823 itens): ROC-AUC 0,676 (falha) e 0,806 (deserto).
Os rótulos desses portais são menos confiáveis: 47% dos itens ainda aparecem "em andamento".

## Limitações

- Só pregão eletrônico de medicamentos com orçamento não sigiloso.
- As variáveis mais importantes são o histórico do órgão e do produto. Só 205 órgãos têm histórico;
  os demais recebem a taxa geral e a nota fica menos precisa.
- A variável "mês" foi treinada com mar-mai; para outros meses ela não ajuda (retirar na próxima versão).
- Treinado com 3 meses de dados. Treinar de novo todo mês.

## Arquivos

| Arquivo | O que é |
|---|---|
| `prever.py` | função `prever(compra, itens)` |
| `variaveis.py` | cálculo das variáveis, o mesmo usado no treino |
| `modelo_falha.txt`, `modelo_deserto.txt` | modelos LightGBM |
| `artefatos.json` | categorias de cada campo, unidades, taxas gerais, cortes das faixas, métricas de julho |
| `historico_orgao.csv` | nº de itens e de falhas/desertos por CNPJ no treino |
| `historico_produto.csv` | idem, por produto (princípio ativo + forma) |
| `preco_mediano.csv` | log do preço mediano por produto + unidade no treino (5+ itens) |
| `regras_forma.json` | regras de forma farmacêutica |
| `exemplo.json`, `exemplo_saida.json` | compra real de julho e a saída esperada |
| `teste_prever.py` | teste do pacote |

## Treinar de novo (no repositório do projeto, não no site)

```
python preparar.py          # dados_repo/*.zip -> dados_repo/itens_med.parquet
python juntar_api.py        # opcional: itens da API -> dados_api/itens_med_api.parquet
python treino.py            # treina e regrava os arquivos deste pacote
python conferir_pacote.py   # confere prever() x treino e regrava exemplo.json/exemplo_saida.json
```
