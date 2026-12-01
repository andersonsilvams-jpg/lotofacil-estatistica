"""Funções de apoio: probabilidades teóricas, prêmios, conferência, fechamentos e padrões.

Valores de aposta e prêmios fixos vigentes em 2026 (Loterias CAIXA):
aposta simples de 15 dezenas R$ 3,50; 11 acertos R$ 7,00; 12 acertos R$ 14,00;
13 acertos R$ 35,00. As faixas de 14 e 15 acertos são pagas por rateio e variam
a cada concurso, por isso não entram nas somas em reais.
"""
from itertools import combinations
from math import comb, sqrt

import numpy as np
import pandas as pd

PRECO_APOSTA = 3.50
PREMIOS_FIXOS = {11: 7.00, 12: 14.00, 13: 35.00}
TOTAL_COMBINACOES = comb(25, 15)

# ---------------------------------------------------------------------------
# Probabilidades teóricas
# ---------------------------------------------------------------------------

def prob_acertos(k):
    """Probabilidade de uma aposta simples fazer exatamente k acertos."""
    if k < 5 or k > 15:
        return 0.0
    return comb(15, k) * comb(10, 15 - k) / TOTAL_COMBINACOES

PROB_11_MAIS = sum(prob_acertos(k) for k in range(11, 16))
PROB_12_MAIS = sum(prob_acertos(k) for k in range(12, 16))
MEDIA_TEORICA = 15 * 15 / 25  # 9 acertos
RETORNO_FIXO_ESPERADO = sum(prob_acertos(k) * v for k, v in PREMIOS_FIXOS.items())


def tabela_probabilidades():
    rows = []
    for k in range(15, 10, -1):
        p = prob_acertos(k)
        rows.append({
            "Acertos": k,
            "Probabilidade (%)": round(p * 100, 4),
            "Chance (1 em)": f"{round(1 / p):,}".replace(",", "."),
            "Prêmio": f"R$ {PREMIOS_FIXOS[k]:.2f}".replace(".", ",") if k in PREMIOS_FIXOS else "Rateio",
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Apostas com 15 a 20 dezenas
# ---------------------------------------------------------------------------

def custo_aposta(n_dezenas):
    return comb(n_dezenas, 15) * PRECO_APOSTA


def desdobrar_acertos(n_dezenas, acertos_no_jogo):
    """Quantas apostas simples de cada faixa uma aposta de N dezenas gera.

    acertos_no_jogo: quantas das N dezenas marcadas foram sorteadas.
    Retorna {k: quantidade} para k de 11 a 15.
    """
    h = acertos_no_jogo
    return {
        k: comb(h, k) * comb(n_dezenas - h, 15 - k)
        for k in range(11, 16)
        if k <= h and 15 - k <= n_dezenas - h
    }


def valor_premios_fixos(contagem):
    return sum(PREMIOS_FIXOS.get(k, 0) * q for k, q in contagem.items())


# ---------------------------------------------------------------------------
# Conferidor
# ---------------------------------------------------------------------------

def ler_jogos(texto):
    """Converte texto (um jogo por linha) em lista de jogos válidos e lista de erros."""
    jogos, erros = [], []
    for numero_linha, linha in enumerate(texto.splitlines(), start=1):
        linha = linha.strip()
        if not linha:
            continue
        partes = linha.replace(",", " ").replace(";", " ").replace("-", " ").split()
        try:
            nums = [int(p) for p in partes]
        except ValueError:
            erros.append(f"Linha {numero_linha}: contém caracteres que não são números.")
            continue
        if len(set(nums)) != len(nums):
            erros.append(f"Linha {numero_linha}: há dezenas repetidas.")
            continue
        if any(n < 1 or n > 25 for n in nums):
            erros.append(f"Linha {numero_linha}: as dezenas devem ficar entre 01 e 25.")
            continue
        if not 15 <= len(nums) <= 20:
            erros.append(f"Linha {numero_linha}: {len(nums)} dezenas (o permitido é de 15 a 20).")
            continue
        jogos.append(tuple(sorted(nums)))
    return jogos, erros


def conferir_jogo(jogo, sorteadas):
    acertadas = sorted(set(jogo) & set(sorteadas))
    contagem = desdobrar_acertos(len(jogo), len(acertadas))
    return acertadas, contagem


def conferir_historico(jogos, history):
    """Confere cada jogo contra cada concurso do recorte informado."""
    rows = []
    for idx, jogo in enumerate(jogos, start=1):
        n = len(jogo)
        total = {k: 0 for k in range(11, 16)}
        for nums in history["dezenas"]:
            h = len(set(jogo) & set(nums))
            for k, q in desdobrar_acertos(n, h).items():
                total[k] += q
        gasto = custo_aposta(n) * len(history)
        retorno = valor_premios_fixos(total)
        rows.append({
            "Jogo": idx,
            "Dezenas": " ".join(f"{d:02d}" for d in jogo),
            "Qtd. dezenas": n,
            "Concursos": len(history),
            **{f"{k} acertos": total[k] for k in range(11, 16)},
            "Gasto (R$)": round(gasto, 2),
            "Prêmios fixos (R$)": round(retorno, 2),
            "Saldo sem 14/15 (R$)": round(retorno - gasto, 2),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Padrões de jogo
# ---------------------------------------------------------------------------

def maior_sequencia(jogo):
    nums = sorted(jogo)
    maior = atual = 1
    for a, b in zip(nums, nums[1:]):
        atual = atual + 1 if b == a + 1 else 1
        maior = max(maior, atual)
    return maior


def linhas_completas(jogo):
    """Linhas inteiras marcadas no volante 5x5 (01-05, 06-10, ...)."""
    s = set(jogo)
    return sum(all(n in s for n in range(i, i + 5)) for i in (1, 6, 11, 16, 21))


def colunas_completas(jogo):
    s = set(jogo)
    return sum(all(n in s for n in range(c, 26, 5)) for c in range(1, 6))


def perfil_padroes(history):
    """Limites (percentil 99) dos padrões visuais nos sorteios reais."""
    seq = [maior_sequencia(j) for j in history["dezenas"]]
    lin = [linhas_completas(j) for j in history["dezenas"]]
    col = [colunas_completas(j) for j in history["dezenas"]]
    return {
        "seq": int(np.percentile(seq, 99)),
        "linhas": int(np.percentile(lin, 99)),
        "colunas": int(np.percentile(col, 99)),
    }


def alertas_padrao(jogo, perfil, ultimo=None, sorteados=None):
    """Lista de motivos pelos quais o jogo tende a ser escolhido por muita gente."""
    alertas = []
    if maior_sequencia(jogo) > perfil["seq"]:
        alertas.append(f"sequência de {maior_sequencia(jogo)} números seguidos")
    if linhas_completas(jogo) > perfil["linhas"]:
        alertas.append(f"{linhas_completas(jogo)} linhas inteiras do volante")
    if colunas_completas(jogo) > perfil["colunas"]:
        alertas.append(f"{colunas_completas(jogo)} colunas inteiras do volante")
    if ultimo is not None and len(set(jogo) & set(ultimo)) >= 13:
        alertas.append(f"repete {len(set(jogo) & set(ultimo))} dezenas do último resultado")
    if sorteados is not None and tuple(sorted(jogo)) in sorteados:
        alertas.append("igual a um resultado já sorteado")
    return alertas


# ---------------------------------------------------------------------------
# Comparador de estratégias: estatística com agrupamento por concurso
# ---------------------------------------------------------------------------

Z_BONFERRONI = 2.77  # 5% dividido entre 9 estratégias, teste bilateral


def avaliar_estrategia(subset):
    """Taxa 11+, intervalo de 95% e teste contra a probabilidade teórica.

    As apostas de uma mesma estratégia no mesmo concurso são correlacionadas,
    então o erro padrão é calculado sobre as médias por concurso.
    """
    ind = (subset["Acertos"] >= 11).astype(float)
    por_concurso = ind.groupby(subset["Concurso testado"]).mean()
    n = len(por_concurso)
    taxa = float(ind.mean())
    if n > 1:
        se = float(por_concurso.std(ddof=1)) / sqrt(n)
    else:
        se = 0.0
    if se == 0:
        se = sqrt(PROB_11_MAIS * (1 - PROB_11_MAIS) / max(len(ind), 1))
    z = (taxa - PROB_11_MAIS) / se
    return {
        "taxa": taxa,
        "ic_inf": max(0.0, taxa - 1.96 * se),
        "ic_sup": taxa + 1.96 * se,
        "z": z,
        "significativo": abs(z) > Z_BONFERRONI,
    }


# ---------------------------------------------------------------------------
# Fechamentos (redução com garantia)
# ---------------------------------------------------------------------------

def _popcount(arr):
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(arr)
    arr = arr.astype(np.uint64)
    count = np.zeros(arr.shape, dtype=np.uint8)
    while arr.any():
        count += (arr & np.uint64(1)).astype(np.uint8)
        arr >>= np.uint64(1)
    return count


def _mask(indices):
    m = 0
    for i in indices:
        m |= 1 << i
    return m


def gerar_fechamento(dezenas, garantia, condicao, seed=0):
    """Gera apostas de 15 dezenas dentro do grupo escolhido com garantia.

    Garante pelo menos `garantia` acertos em alguma aposta sempre que pelo
    menos `condicao` das dezenas escolhidas forem sorteadas.
    Algoritmo guloso: não é o mínimo absoluto, mas a garantia é verificada.
    """
    dezenas = sorted(dezenas)
    n = len(dezenas)
    if not 16 <= n <= 19:
        raise ValueError("Escolha entre 16 e 19 dezenas.")
    if not 11 <= garantia <= condicao <= 15:
        raise ValueError("A garantia deve ser de 11 a 15 e não pode ser maior que a condição.")

    candidatos = np.array([_mask(c) for c in combinations(range(n), 15)], dtype=np.uint64)
    alvos = np.array([_mask(c) for c in combinations(range(n), condicao)], dtype=np.uint64)

    rng = np.random.default_rng(seed)
    ordem = rng.permutation(len(candidatos))
    candidatos = candidatos[ordem]

    cobre = np.empty((len(candidatos), len(alvos)), dtype=bool)
    for inicio in range(0, len(candidatos), 256):  # em blocos para poupar memória
        bloco = candidatos[inicio:inicio + 256]
        cobre[inicio:inicio + 256] = _popcount(bloco[:, None] & alvos[None, :]) >= garantia

    descoberto = np.ones(len(alvos), dtype=bool)
    ganhos = cobre.sum(axis=1).astype(np.int64)
    escolhidos = []
    while descoberto.any():
        melhor = int(np.argmax(ganhos))
        if ganhos[melhor] == 0:
            break
        escolhidos.append(melhor)
        novos = cobre[melhor] & descoberto
        ganhos -= cobre[:, novos].sum(axis=1)
        descoberto &= ~novos

    jogos = []
    for idx in escolhidos:
        m = int(candidatos[idx])
        jogos.append(tuple(dezenas[i] for i in range(n) if m >> i & 1))
    return jogos, not descoberto.any()


def verificar_fechamento(jogos, dezenas, garantia, condicao):
    """Confere, por força bruta, se a garantia vale para todos os casos."""
    for sorteadas in combinations(sorted(dezenas), condicao):
        s = set(sorteadas)
        if not any(len(s & set(j)) >= garantia for j in jogos):
            return False
    return True
