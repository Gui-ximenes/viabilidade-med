"""Teste do pacote: roda o exemplo.json e confere com exemplo_saida.json (gerado e conferido contra o treino).

Rodar a partir da pasta acima de modelo_risco/:
    python -m modelo_risco.teste_prever
"""
import json
from pathlib import Path

from modelo_risco import prever

PASTA = Path(__file__).resolve().parent


def main():
    entrada = json.loads((PASTA / "exemplo.json").read_text(encoding="utf-8"))
    esperado = json.loads((PASTA / "exemplo_saida.json").read_text(encoding="utf-8"))
    obtido = prever(entrada["compra"], entrada["itens"])
    assert len(obtido) == len(esperado), "nº de itens diferente"
    for o, e in zip(obtido, esperado):
        for campo in ["risco_falha", "risco_deserto"]:
            assert abs(o[campo] - e[campo]) < 1e-4, f"item {o['item']}: {campo} {o[campo]} != {e[campo]}"
        for campo in ["faixa_falha", "faixa_deserto", "produto"]:
            assert o[campo] == e[campo], f"item {o['item']}: {campo} {o[campo]} != {e[campo]}"

    # casos em que o modelo não se aplica
    sig = prever({**entrada["compra"], "orcamento_sigiloso": True}, entrada["itens"][:1])
    assert sig[0]["aplica"] is False
    zero = prever(entrada["compra"], [{**entrada["itens"][0], "valor_total": 0, "valor_unitario_estimado": 0}])
    assert zero[0]["aplica"] is False
    # órgão desconhecido: ainda dá nota, com aviso
    novo = prever({**entrada["compra"], "cnpj_orgao": "00000000000000"}, entrada["itens"][:1])
    assert novo[0]["aplica"] and any("órgão sem histórico" in a for a in novo[0]["avisos"])
    print(f"OK: {len(obtido)} itens do exemplo batem com a saída esperada; casos especiais OK.")


if __name__ == "__main__":
    main()
