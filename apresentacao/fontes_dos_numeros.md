# Radar ETP: de onde vem cada número da apresentação (radar_etp_v2.html)

Tipos de origem:
- **Medido:** calculado com dados oficiais; dá para refazer a conta.
- **Estimativa:** conta feita a partir de números medidos e de premissas.
- **Estudo externo:** veio de pesquisa publicada.
- **Deck do time:** veio da versão anterior da apresentação; não foi conferido aqui.

## Bases de dados

**A. Dados abertos Compras.gov.br/PNCP** (repositório oficial do governo)
- Arquivos `compra`, `compra_item` e `item_resultado` de mar–set/2026.
- O Kiro tratou os dados com o `preparar.py`: só pregões eletrônicos de medicamentos, cada item na versão mais recente, sem veterinária e sem as colunas de fornecedor. Resultado: `dados_repo/itens_med.parquet`, com 115.415 itens.
- **Item que falhou:** situação 4 (deserto) ou 5 (fracassado).
- **Item concluído:** situação 2 (homologado), 4 ou 5. Os itens "em andamento" ficam fora da conta.
- Usado só **mar–jul**, porque ago–set ainda tinham de 17% a 27% dos itens em andamento.

**B. Amostra da API pública do PNCP**
- Pregões publicados de 01/08 a 30/09/2026, com 2 páginas sorteadas por dia: 3.417 pregões e 96.269 itens, cobrindo todos os portais.
- O setor de cada pregão foi definido por palavras-chave no objeto da compra.

## Slide 2: o problema

| Número | Como chegamos | Tipo |
|---|---|---|
| 71% dos pregões de prefeitura têm item que falha | Base A, esfera municipal, mar–jul: dos 720 pregões com itens concluídos, 509 têm ao menos 1 item deserto ou fracassado (70,7%) | Medido |
| 1 em 7 itens de prefeitura falham (15,5%) | Base A, municipal: itens desertos ou fracassados ÷ 31.230 itens concluídos | Medido |
| 1 em 3 nos estados (32,7%) | Mesma conta, esfera estadual: 16.199 itens concluídos | Medido |
| 12,9% na amostra (nas notas) | 303 pregões e 9.784 itens | Deck do time |
| 98 dias para recontratar | Mediana entre a falha e a nova compra do mesmo item | Deck do time |

## Slide 3: quanto custa

| Número | Como chegamos | Tipo |
|---|---|---|
| ~1.960 pregões de remédio por mês no país | API do PNCP de julho/2026: 35.735 pregões, dos quais 1.957 de medicamentos. O repositório tinha 646 deles, cerca de 1/3 | Medido (1 mês) |
| 52–68% com falha | 52% = API de julho, todos os portais (51,5%, provavelmente subestimado: 47% dos itens ainda "em andamento"); 68% = Base A, todas as esferas, mar–jul (2.133 de 3.305 pregões) | Medido |
| 12–16 mil pregões por ano com falha | 1.957 × 12 = 23.484 por ano; × 51,5% = 12,1 mil; × 68% = 16,0 mil. Premissa: julho representa o ano | Estimativa |
| R$ 7,6–12,8 mil por processo refeito | R$ 12,8 mil = custo médio de uma dispensa (CGU). R$ 7,6 mil = 11,4% de R$ 66,3 mil, a parte do pregão que não é planejamento (o planejamento é 88,6% e pode ser reaproveitado). Lido no resumo da Zênite, não no relatório original | Estudo externo + conta |
| R$ 90–200 mi por ano para refazer | 12,1 mil × R$ 7,6 mil = R$ 92 mi; 16,0 mil × R$ 12,8 mil = R$ 205 mi | Estimativa |
| R$ 0,9–1,7 bi por ano em itens que falharam | Base A, mar–jul, todas as esferas, sem orçamento sigiloso e com valor maior que zero. Soma do `valor_total` estimado dos itens que falharam, limitando cada item no percentil 95 (R$ 367 mil) ou 99 (R$ 2,24 mi) para cortar erros de digitação. Deu R$ 368 mi e R$ 720 mi em 5 meses; × 12/5 = R$ 0,88 bi e R$ 1,73 bi. Sem o limite, a soma seria R$ 961 mi em 5 meses, inflada pelos erros | Medido + anualizado |
| 18% do valor licitado (nas notas) | Valor que falhou ÷ valor total dos itens concluídos, com o mesmo limite: 17,5% a 17,9% | Medido |
| INCA: 46% fracassados | Trabalho do INCA, pregões de 2018–2022, 1.713 itens | Estudo externo |
| HC-UFPE: 24% × 55% | 23,56% na ampla concorrência contra 54,55% na exclusiva ME/EPP. O trecho veio cortado na busca: conferir na dissertação | Estudo externo |
| HCPA: 75% mais caras | De 20 itens comprados por dispensa depois do fracasso, 75% saíram acima do preço previsto | Estudo externo |
| CNM: 65% dos municípios | Pesquisa de ago/2022 com 3.178 municípios: falta de remédio básico em 65,2% | Estudo externo |

Atenção: os R$ 0,9–1,7 bi são valor planejado que não virou compra naquele pregão. Não é prejuízo direto, porque parte é comprada depois.

## Slide 5: saúde falha quase o dobro

Base B: % de itens desertos ou fracassados entre os 51.591 itens concluídos, por setor. Material médico 21,2% (6.967 itens), serviços de saúde 19,7% (574), medicamentos 18,3% (6.009), média 11,7%, alimentação 6,9%, veículos 2,6%, eventos 1,6%. Medido.

## Slide 6: três sinais de risco

| Número | Como chegamos | Tipo |
|---|---|---|
| Preço baixo: 12,2% × 6,1% (2,0x) | 5.544 itens com 5 ou mais registros do mesmo remédio | Deck do time |
| Item pequeno: 26,0% × 1,7% (15x) | Base B, só medicamentos, sem as 10 compras com mais falhas (para uma compra só não dominar o resultado). Itens até R$ 1 mil: 684; acima de R$ 100 mil: 935. 26,0 ÷ 1,7 = 15,3 | Medido |
| ME/EPP: 13,0% × 3,2% (4x) | Mesma base, faixa de R$ 1–10 mil: 246 itens exclusivos ME/EPP contra 1.387 abertos. Na faixa de R$ 10–100 mil a diferença é maior: 19,2% × 3,2% | Medido |

## Slides 9 a 12: demonstração, mercado e preço

| Número | Origem | Tipo |
|---|---|---|
| Vera Cruz: 276 itens, 46 falhas, 32% × 17%, 1,91x, R$ 204,2 mil de R$ 277,6 mil | — | Deck do time |
| TAM R$ 10,2 mi, SAM R$ 2,9 mi, SOM R$ 87.530 e as premissas | — | Deck do time |
| Preços das fases (R$ 1–3 mil, 8–15 mil, 40–100 mil) | São hipóteses | Deck do time |
| R$ 136.377 por ano na maior prefeitura | — | Deck do time |
| Banco de Preços R$ 12,3–12,75 mil por ano | Pesquisa de mercado num processo de 2026 do TJMG (versão Plus, 5 usuários): Parauapebas e Ariquemes a R$ 12.300; Santa Cruz e Panelas a R$ 12.750. A PF-MT também contratou por inexigibilidade | Documento público |
| Lift mediano 1,04x em 24 compras | — | Deck do time |

## Slides 13 e 15: dados e apêndice

| Número | Origem | Tipo |
|---|---|---|
| AUC 0,604 e a tabela do apêndice (0,62 / 0,59 / 0,56) | — | Deck do time |
| 303 pregões, 9.784 itens, 149 órgãos | — | Deck do time |
| 4.683 pregões no repositório | Número do LEIAME do Kiro. Na contagem direta no parquet deu 4.670: diferença pequena, conferir | Medido (divergente) |

## Fontes

**Dados oficiais**
- Dados abertos Compras.gov.br/PNCP: https://repositorio.dados.gov.br/seges/comprasgov/pncp/2026/
- API de consultas do PNCP: https://pncp.gov.br/api/consulta

**Custo do processo (CGU)**
- Relatório de Consultoria CGU nº 2028007 (16/10/2026), lido só no resumo do Blog da Zênite: https://zenite.blog.br/cgu-divulga-estudo-sobre-os-custos-operacionais-do-pregao-eletronico-e-da-dispensa-de-licitacao/

**Estudos sobre falhas em compras de medicamentos**
- INCA, licitações fracassadas de medicamentos (2018–2022): https://ninho.inca.gov.br/jspui/bitstream/123456789/15712/1/Licita%c3%a7%c3%b5es%20fracassadas%20de%20medicamentos%20do%20Instituto%20Nacional%20de%20C%c3%a2ncer.pdf
- UFRGS, motivos de fracasso nas compras de medicamentos do HCPA: https://lume.ufrgs.br/handle/10183/230644
- UFPE, dissertação sobre o HC-UFPE: https://repositorio.ufpe.br/bitstream/123456789/46146/1/DISSERTA%c3%87%c3%83O%20Jo%c3%a3o%20Luiz%20Cavalcanti%20Maranh%c3%a3o%20de%20Albuquerque.pdf
- CNM, pesquisa de desabastecimento de medicamentos, 2ª edição (2022): https://cnm.org.br/storage/biblioteca/2022/Estudos_tecnicos/202209_ET_SAU_Pesquisa_desabastecimento_medicamentos_2_edicao.pdf

**Preço do Banco de Preços**
- TJMG, Contratação Direta 26/2026: https://tjmg.jus.br/data/files/CA/C0/9B/5F/E21FF9105C87BEF99128CCA8/Contratacao%20Direta%2026%202026.pdf
- PF-MT, processo SEI 08320.008635/2026: https://www.gov.br/pf/pt-br/assuntos/licitacoes/2026/mato-grosso/dispensa-de-licitacao/banco-de-precos-sei_08320-008635_2026_91.pdf
