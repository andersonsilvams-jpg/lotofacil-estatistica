import io
import random

import numpy as np
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from analise_utils import (
    MEDIA_TEORICA,
    PRECO_APOSTA,
    PREMIOS_FIXOS,
    PROB_11_MAIS,
    PROB_12_MAIS,
    RETORNO_FIXO_ESPERADO,
    Z_BONFERRONI,
    alertas_padrao,
    avaliar_estrategia,
    conferir_historico,
    conferir_jogo,
    custo_aposta,
    gerar_fechamento,
    ler_jogos,
    perfil_padroes,
    tabela_probabilidades,
    valor_premios_fixos,
)

st.set_page_config(page_title="Lotofácil Estatística", page_icon="🍀", layout="wide")

HISTORICO_URL = "https://raw.githubusercontent.com/andersonsilvams-jpg/lotofacil-estatistica/main/dados/historico.csv"

CAIXA_URL = "https://servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Origin": "https://loterias.caixa.gov.br",
    "Referer": "https://loterias.caixa.gov.br/",
}

st.markdown("""
<style>
.block-container {padding-top: 1.5rem; padding-bottom: 2rem;}
div[data-testid="stMetric"] {background: rgba(120,120,120,.08); padding: 14px; border-radius: 12px;}
.ball {display:inline-flex; width:39px; height:39px; margin:3px; border-radius:50%; background:#6b36a8;
color:white; align-items:center; justify-content:center; font-weight:700;}
.small-note {color:#888; font-size:.85rem;}
</style>
""", unsafe_allow_html=True)

def brl(valor):
    """Formata em reais: 1234.5 -> 'R$ 1.234,50'."""
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {texto}" if valor < 0 else f"R$ {texto}"


@st.cache_data(ttl=3600, show_spinner=False)
def get_json(url):
    response = requests.get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    return response.json()

def montar_historico(csv_df):
    required = {"concurso", "data", "dezenas"}
    if not required.issubset(set(csv_df.columns)):
        raise ValueError("O CSV não contém as colunas esperadas.")
    rows = []
    for _, row in csv_df.iterrows():
        nums = [int(x) for x in str(row["dezenas"]).replace(",", " ").split()]
        if len(nums) != 15 or len(set(nums)) != 15 or any(n < 1 or n > 25 for n in nums):
            continue
        rows.append({
            "concurso": int(row["concurso"]),
            "data": pd.to_datetime(row["data"], errors="coerce"),
            "dezenas": sorted(nums),
            "dezenas_txt": " ".join(f"{n:02d}" for n in sorted(nums)),
        })
    if not rows:
        raise ValueError("O histórico CSV não contém concursos válidos.")
    return pd.DataFrame(rows).drop_duplicates("concurso").sort_values("concurso").reset_index(drop=True)

@st.cache_data(ttl=1800, show_spinner=False)
def load_history():
    # Prioriza o CSV versionado no próprio GitHub, atualizado diariamente pelo Actions.
    try:
        response = requests.get(HISTORICO_URL, timeout=30)
        response.raise_for_status()
        csv_df = pd.read_csv(io.StringIO(response.content.decode("utf-8-sig")), sep=";")
        return montar_historico(csv_df), "CSV do GitHub (atualização automática diária)"
    except Exception:
        pass

    # Contingência: CSV público compilado a partir dos resultados da CAIXA.
    try:
        from dados_utils import baixar_historico_publicado
        return baixar_historico_publicado(), "CSV do ValorFinal, compilado a partir dos resultados da CAIXA"
    except Exception:
        pass

    # Última contingência: planilha histórica oficial da CAIXA.
    from dados_utils import baixar_historico_caixa
    return baixar_historico_caixa(), "Planilha histórica oficial da CAIXA"


def completar_com_ultimo_concurso(history):
    """Consulta a API da CAIXA e acrescenta o último concurso se o CSV estiver um concurso atrás.

    Retorna (history, aviso). O aviso é None quando não há nada a informar.
    """
    try:
        data = get_json(CAIXA_URL)
        numero = int(data["numero"])
        dezenas = sorted(int(n) for n in data["listaDezenas"])
        data_sorteio = pd.to_datetime(data.get("dataApuracao"), dayfirst=True, errors="coerce")
    except Exception:
        return history, None

    ultimo_csv = int(history["concurso"].max())
    if numero <= ultimo_csv:
        return history, None
    if numero == ultimo_csv + 1 and len(dezenas) == 15 and len(set(dezenas)) == 15:
        novo = pd.DataFrame([{
            "concurso": numero,
            "data": data_sorteio,
            "dezenas": dezenas,
            "dezenas_txt": " ".join(f"{n:02d}" for n in dezenas),
        }])
        history = pd.concat([history, novo], ignore_index=True)
        return history, f"Concurso {numero} incluído agora a partir da API da CAIXA (ainda não estava no CSV do GitHub)."
    return history, (
        f"O CSV vai até o concurso {ultimo_csv}, mas a CAIXA já divulgou o {numero}. "
        "Os concursos faltantes entram na próxima atualização automática."
    )


def frequency_table(df):
    counts = {n: 0 for n in range(1, 26)}
    for nums in df["dezenas"]:
        for n in nums:
            counts[n] += 1
    total = len(df)
    return pd.DataFrame([
        {"Dezena": f"{n:02d}", "Número": n, "Ocorrências": counts[n],
         "Frequência (%)": round(counts[n] / total * 100, 2) if total else 0}
        for n in range(1, 26)
    ]).sort_values(["Ocorrências", "Número"], ascending=[False, True])

def pair_table(df, top=20):
    from collections import Counter
    pairs = Counter()
    for nums in df["dezenas"]:
        vals = sorted(nums)
        for i in range(len(vals)):
            for j in range(i + 1, len(vals)):
                pairs[(vals[i], vals[j])] += 1
    return pd.DataFrame([
        {"Par": f"{a:02d}–{b:02d}", "Ocorrências": count}
        for (a, b), count in pairs.most_common(top)
    ])

def pair_matrix(df):
    # Cada célula mostra em quantos concursos as duas dezenas apareceram juntas.
    matrix = [[0 for _ in range(25)] for _ in range(25)]
    for nums in df["dezenas"]:
        values = sorted(nums)
        for i in range(len(values)):
            for j in range(i + 1, len(values)):
                a, b = values[i] - 1, values[j] - 1
                matrix[a][b] += 1
                matrix[b][a] += 1

    labels = [f"{n:02d}" for n in range(1, 26)]
    result = pd.DataFrame(matrix, index=labels, columns=labels)
    for i in range(25):
        result.iat[i, i] = None
    return result


def weighted_pick(rng, candidates, quantity):
    """Seleciona sem reposição, favorecendo a ordem do ranking recebido."""
    pool = list(candidates)
    weights = [float(len(pool) - index) for index in range(len(pool))]
    selected = []
    for _ in range(min(quantity, len(pool))):
        total = sum(weights)
        point = rng.random() * total
        running = 0.0
        chosen_index = len(pool) - 1
        for index, weight in enumerate(weights):
            running += weight
            if point <= running:
                chosen_index = index
                break
        selected.append(pool.pop(chosen_index))
        weights.pop(chosen_index)
    return selected

def is_balanced_game(game):
    odd_count = sum(number % 2 for number in game)
    low_count = sum(number <= 13 for number in game)
    band_counts = [
        sum(start <= number <= start + 4 for number in game)
        for start in [1, 6, 11, 16, 21]
    ]
    total = sum(game)
    return (
        6 <= odd_count <= 9
        and 6 <= low_count <= 9
        and all(1 <= count <= 5 for count in band_counts)
        and 165 <= total <= 225
    )

def build_games(
    strategy,
    quantity,
    candidate_size,
    overall_rank,
    cold_rank,
    final0_rank,
    recent_rank,
    overdue_rank,
    seed=None,
    filtro=None,
):
    """Gera jogos únicos. `filtro`, se informado, recebe o jogo e devolve True para aceitá-lo."""
    rng = random.Random(seed)
    games = []
    seen = set()
    usage = {number: 0 for number in range(1, 26)}
    attempts = 0
    max_attempts = max(3000, quantity * 500)

    while len(games) < quantity and attempts < max_attempts:
        attempts += 1

        if strategy == "Quentes — mais sorteadas":
            candidates = overall_rank[:candidate_size]
            game = weighted_pick(rng, candidates, 15)

        elif strategy == "Frias — menos sorteadas":
            candidates = cold_rank[:candidate_size]
            game = weighted_pick(rng, candidates, 15)

        elif strategy == "Mista — quentes + frias":
            # O grupo candidato define o tamanho dos grupos quente e frio (18 → 8, 20 → 10, 25 → 15).
            group = max(8, candidate_size - 10)
            hot = rng.sample(overall_rank[:group], 6)
            cold_pool = [n for n in cold_rank[:group] if n not in hot]
            if len(cold_pool) < 6:
                cold_pool = [n for n in cold_rank if n not in hot]
            cold = rng.sample(cold_pool, 6)
            used = set(hot) | set(cold)
            middle = [n for n in range(1, 26) if n not in used]
            middle_pick = rng.sample(middle, 3)
            game = hot + cold + middle_pick

        elif strategy == "Especial — concursos final 0":
            candidates = final0_rank[:candidate_size]
            game = weighted_pick(rng, candidates, 15)

        elif strategy == "Tendência recente":
            candidates = recent_rank[:candidate_size]
            game = weighted_pick(rng, candidates, 15)

        elif strategy == "Mais atrasadas":
            candidates = overdue_rank[:candidate_size]
            game = weighted_pick(rng, candidates, 15)

        elif strategy == "Equilibrada":
            game = rng.sample(range(1, 26), 15)
            if not is_balanced_game(game):
                continue

        elif strategy == "Aleatória — referência":
            game = rng.sample(range(1, 26), 15)

        elif strategy == "Carteira diversificada":
            candidates = list(range(1, 26))
            weights = [1.0 / (1.0 + usage[n] * 0.7) for n in candidates]
            pool = candidates.copy()
            game = []
            for _ in range(15):
                total_weight = sum(weights)
                point = rng.random() * total_weight
                running = 0.0
                chosen_index = len(pool) - 1
                for index, weight in enumerate(weights):
                    running += weight
                    if point <= running:
                        chosen_index = index
                        break
                game.append(pool.pop(chosen_index))
                weights.pop(chosen_index)

        else:
            game = rng.sample(range(1, 26), 15)

        game = tuple(sorted(game))
        if len(game) != 15 or len(set(game)) != 15 or game in seen:
            continue
        if filtro is not None and not filtro(game):
            continue

        seen.add(game)
        games.append(game)
        for number in game:
            usage[number] += 1

    return games



BACKTEST_STRATEGIES = [
    "Quentes — mais sorteadas",
    "Frias — menos sorteadas",
    "Mista — quentes + frias",
    "Especial — concursos final 0",
    "Tendência recente",
    "Mais atrasadas",
    "Equilibrada",
    "Carteira diversificada",
    "Aleatória — referência",
]

def rankings_for_training(training, recent_window, candidate_size):
    """Calcula todos os rankings usando somente concursos anteriores ao alvo."""
    general_frequency = frequency_table(training)
    general_rank = general_frequency["Número"].tolist()
    cold_rank_local = general_frequency.sort_values(
        ["Ocorrências", "Número"], ascending=[True, True]
    )["Número"].tolist()

    zero_draws = training[training["concurso"] % 10 == 0]
    if len(zero_draws):
        zero_rank = frequency_table(zero_draws)["Número"].tolist()
    else:
        zero_rank = general_rank[:]

    recent_draws = training.tail(min(recent_window, len(training)))
    recent_rank = frequency_table(recent_draws)["Número"].tolist()

    last_seen_local = {n: 0 for n in range(1, 26)}
    for _, row in training.iloc[::-1].iterrows():
        for number in row["dezenas"]:
            if last_seen_local[number] == 0:
                last_seen_local[number] = int(row["concurso"])
        if all(last_seen_local.values()):
            break

    last_training_contest = int(training["concurso"].max())
    overdue_rank_local = sorted(
        range(1, 26),
        key=lambda n: (last_training_contest - last_seen_local[n], -n),
        reverse=True,
    )

    zero_frequency = frequency_table(zero_draws) if len(zero_draws) else None
    if zero_frequency is not None:
        zero_scores = {
            n: float(zero_frequency.loc[zero_frequency["Número"] == n, "Frequência (%)"].iloc[0])
            for n in range(1, 26)
        }
    else:
        zero_scores = {n: 0.0 for n in range(1, 26)}

    general_scores = {
        n: float(general_frequency.loc[general_frequency["Número"] == n, "Frequência (%)"].iloc[0])
        for n in range(1, 26)
    }
    combined_rank_local = sorted(
        range(1, 26),
        key=lambda n: (-(general_scores[n] + zero_scores[n]) / 2, n),
    )

    return {
        "overall_rank": general_rank,
        "cold_rank": cold_rank_local,
        "final0_rank": zero_rank,
        "recent_rank": recent_rank,
        "overdue_rank": overdue_rank_local,
        "combined_rank": combined_rank_local,
        "candidate_size": candidate_size,
    }

def plano_orcamento_mensal(history, meses, apostas_mes, apostas_por_concurso):
    """Monta o plano {posição no histórico: apostas} respeitando o limite mensal.

    Usa os últimos `meses` meses com sorteio. Em cada mês, distribui `apostas_mes`
    apostas em concursos espaçados ao longo do mês, com até `apostas_por_concurso`
    por concurso (se o mês tiver poucos concursos, cada um recebe mais apostas).
    """
    datas = history["data"]
    meses_hist = datas.dt.to_period("M")
    ultimos = [m for m in meses_hist.dropna().unique()][-meses:]
    plano = {}
    for mes in ultimos:
        posicoes = [p for p in np.flatnonzero((meses_hist == mes).to_numpy()) if p >= 1]
        if not posicoes:
            continue
        k = min(len(posicoes), max(1, -(-apostas_mes // apostas_por_concurso)))
        escolhidas = sorted({posicoes[int(round(i))] for i in np.linspace(0, len(posicoes) - 1, k)})
        base, resto = divmod(apostas_mes, len(escolhidas))
        for i, pos in enumerate(escolhidas):
            plano[int(pos)] = base + (1 if i < resto else 0)
    return {pos: q for pos, q in plano.items() if q > 0}


def run_strategy_backtest(history, test_window, bets_per_draw, candidate_size, recent_window, progress=None, plan=None):
    """Walk-forward backtest: each target contest is scored using only earlier contests.

    Sem `plan`, joga `bets_per_draw` apostas em cada um dos últimos `test_window` concursos.
    Com `plan` ({posição: apostas}), joga apenas nos concursos e quantidades do plano.
    """
    if plan:
        target_positions = sorted(plan)
    else:
        start_position = max(1, len(history) - test_window)
        target_positions = list(range(start_position, len(history)))
    total_steps = max(1, len(target_positions) * len(BACKTEST_STRATEGIES))
    step = 0
    records = []

    for position in target_positions:
        training = history.iloc[:position].copy()
        target = history.iloc[position]
        actual_numbers = set(target["dezenas"])
        rankings = rankings_for_training(training, recent_window, candidate_size)

        for strategy_index, strategy_name in enumerate(BACKTEST_STRATEGIES):
            step += 1
            generated = build_games(
                strategy=strategy_name,
                quantity=plan[position] if plan else bets_per_draw,
                candidate_size=candidate_size,
                overall_rank=rankings["overall_rank"],
                cold_rank=rankings["cold_rank"],
                final0_rank=rankings["final0_rank"],
                recent_rank=rankings["recent_rank"],
                overdue_rank=rankings["overdue_rank"],
                seed=(int(target["concurso"]) * 1000 + strategy_index * 97 + recent_window),
            )

            for ticket_index, game in enumerate(generated, start=1):
                hits = len(set(game) & actual_numbers)
                records.append({
                    "Estratégia": strategy_name,
                    "Concurso testado": int(target["concurso"]),
                    "Data": target["data"].strftime("%d/%m/%Y") if pd.notna(target["data"]) else "",
                    "Mês": target["data"].strftime("%Y-%m") if pd.notna(target["data"]) else "",
                    "Aposta": ticket_index,
                    "Dezenas apostadas": " ".join(f"{n:02d}" for n in game),
                    "Acertos": hits,
                    "Dezenas acertadas": " ".join(f"{n:02d}" for n in sorted(set(game) & actual_numbers)),
                })

            if progress is not None and (step % 10 == 0 or step == total_steps):
                progress.progress(step / total_steps, text=f"Simulando estratégia {strategy_index + 1}/9 · concurso {int(target['concurso'])}")

    return pd.DataFrame(records), len(target_positions)

def summarize_backtest(backtest_df):
    rows = []
    for strategy_name in BACKTEST_STRATEGIES:
        subset = backtest_df[backtest_df["Estratégia"] == strategy_name]
        total = len(subset)
        if total == 0:
            continue
        hit_counts = {
            hits: int((subset["Acertos"] == hits).sum())
            for hits in range(11, 16)
        }
        teste = avaliar_estrategia(subset)
        gasto = total * PRECO_APOSTA
        retorno = valor_premios_fixos(hit_counts)
        diferenca = (teste["taxa"] - PROB_11_MAIS) * 100
        if teste["significativo"]:
            veredito = "Acima do acaso" if diferenca > 0 else "Abaixo do acaso"
        else:
            veredito = "Igual ao acaso"
        rows.append({
            "Estratégia": strategy_name,
            "Apostas": total,
            "Até 10 acertos": int((subset["Acertos"] <= 10).sum()),
            "11 acertos": hit_counts[11],
            "12 acertos": hit_counts[12],
            "13 acertos": hit_counts[13],
            "14 acertos": hit_counts[14],
            "15 acertos": hit_counts[15],
            "Apostas com 11+": int((subset["Acertos"] >= 11).sum()),
            "Taxa 11+ (%)": round(teste["taxa"] * 100, 2),
            "IC 95% (%)": f"{teste['ic_inf'] * 100:.1f} a {teste['ic_sup'] * 100:.1f}".replace(".", ","),
            "Diferença p/ teórico (p.p.)": round(diferenca, 2),
            "Resultado do teste": veredito,
            "Taxa 12+ (%)": round((subset["Acertos"] >= 12).mean() * 100, 2),
            "Média de acertos": round(float(subset["Acertos"].mean()), 3),
            "Máximo de acertos": int(subset["Acertos"].max()),
            "Gasto (R$)": round(gasto, 2),
            "Prêmios fixos (R$)": round(retorno, 2),
            "Saldo sem 14/15 (R$)": round(retorno - gasto, 2),
            "_ic_inf": teste["ic_inf"] * 100,
            "_ic_sup": teste["ic_sup"] * 100,
        })
    return pd.DataFrame(rows).sort_values(
        ["Taxa 11+ (%)", "Média de acertos"],
        ascending=[False, False],
    ).reset_index(drop=True)

@st.cache_data(show_spinner="Calculando opções de fechamento...")
def opcoes_fechamento(n_dezenas):
    rows = []
    for condicao in range(15, 10, -1):
        for garantia in range(condicao, 10, -1):
            jogos, _ = gerar_fechamento(list(range(1, n_dezenas + 1)), garantia, condicao)
            rows.append({
                "Se sair pelo menos": f"{condicao} das {n_dezenas}",
                "Garante": f"{garantia} pontos",
                "Apostas": len(jogos),
                "Custo": len(jogos) * PRECO_APOSTA,
            })
    return pd.DataFrame(rows).sort_values(["Apostas", "Se sair pelo menos"]).reset_index(drop=True)


def enviar_para_conferidor(jogos):
    """Callback: roda antes da página ser redesenhada, então pode alterar o campo do Conferidor."""
    st.session_state["conferidor_texto"] = "\n".join(
        " ".join(f"{n:02d}" for n in jogo) for jogo in jogos
    )


st.title("🍀 Painel Estatístico da Lotofácil")
st.caption("Histórico de resultados, análise especial dos concursos de final 0 e gerador de combinações.")
st.info("O painel utiliza o histórico de resultados das Loterias CAIXA, com cópia versionada no GitHub e fontes de contingência. Frequências históricas descrevem sorteios passados e não aumentam a chance de uma dezena no próximo concurso.")

with st.sidebar:
    st.header("Controles")
    if st.button("🔄 Atualizar dados agora", width="stretch"):
        load_history.clear()
        get_json.clear()
        st.rerun()
    st.caption("O histórico é atualizado diariamente pelo GitHub Actions; o botão limpa o cache e consulta novamente as fontes.")
    st.divider()
    orcamento_mensal = st.number_input(
        "💰 Orçamento mensal (R$)",
        min_value=PRECO_APOSTA,
        max_value=10000.0,
        value=70.0,
        step=PRECO_APOSTA,
        format="%.2f",
        help="Limite de gasto por mês. O gerador, o conferidor, os fechamentos e o comparador usam este valor.",
    )
    max_apostas_mes = int(orcamento_mensal // PRECO_APOSTA)
    st.caption(
        f"Cabem **{max_apostas_mes} apostas simples** por mês "
        f"(R$ {max_apostas_mes * PRECO_APOSTA:.2f}).".replace(".", ",", 1)
    )

try:
    with st.spinner("Verificando o último concurso..."):
        history, data_source = load_history()
except Exception as exc:
    st.error(f"Falha ao carregar os resultados: {exc}")
    st.markdown("[Consultar resultados oficiais na CAIXA](https://loterias.caixa.gov.br/Paginas/Lotofacil.aspx)")
    st.stop()

history, aviso_atualizacao = completar_com_ultimo_concurso(history)
if aviso_atualizacao:
    st.warning(aviso_atualizacao)

last_row = history.iloc[-1]
final0 = history[history["concurso"] % 10 == 0].copy()
overall_freq = frequency_table(history)
final0_freq = frequency_table(final0)
recent_n = min(100, len(history))
recent_freq = frequency_table(history.tail(recent_n))

overall_rank = overall_freq["Número"].tolist()
final0_rank = final0_freq["Número"].tolist()
combined_scores = {}
for n in range(1, 26):
    a = overall_freq.loc[overall_freq["Número"] == n, "Frequência (%)"].iloc[0]
    b = final0_freq.loc[final0_freq["Número"] == n, "Frequência (%)"].iloc[0] if len(final0) else 0
    combined_scores[n] = 0.5 * a + 0.5 * b
combined_rank = sorted(range(1,26), key=lambda n: (-combined_scores[n], n))

cold_freq = overall_freq.sort_values(["Ocorrências", "Número"], ascending=[True, True]).reset_index(drop=True)
cold_rank = cold_freq["Número"].tolist()

last_seen_by_number = {n: 0 for n in range(1, 26)}
for contest_number, numbers in zip(history["concurso"], history["dezenas"]):
    for n in numbers:
        last_seen_by_number[n] = int(contest_number)
latest_contest = int(history["concurso"].max())
overdue_rank = sorted(
    range(1, 26),
    key=lambda n: (latest_contest - last_seen_by_number[n], -n),
    reverse=True,
)

padroes_reais = perfil_padroes(history)
resultados_sorteados = set(tuple(nums) for nums in history["dezenas"])
ultimo_resultado = list(last_row["dezenas"])


c1, c2, c3, c4 = st.columns(4)
c1.metric("Concursos carregados", f"{len(history):,}".replace(",", "."))
c2.metric("Último concurso", f"#{int(last_row['concurso'])}")
c3.metric("Concursos final 0", f"{len(final0):,}".replace(",", "."))
c4.metric("Data do último resultado", last_row["data"].strftime("%d/%m/%Y") if pd.notna(last_row["data"]) else "—")

st.caption(f"Fonte dos dados: {data_source} · Último concurso disponível: {int(last_row['concurso'])}")
st.subheader(f"Último resultado · Concurso {int(last_row['concurso'])}")
st.markdown("".join([f'<span class="ball">{n:02d}</span>' for n in last_row["dezenas"]]), unsafe_allow_html=True)
st.caption(f"Data: {last_row['data'].strftime('%d/%m/%Y') if pd.notna(last_row['data']) else 'não informada'} · Fonte: Loterias CAIXA")

tab1, tab2, tab3, tab4, tab_conf, tab_fech, tab5, tab6 = st.tabs([
    "📊 Visão geral",
    "🔟 Concursos final 0",
    "📈 Frequência e atrasos",
    "🎲 Gerador de jogos",
    "✅ Conferidor",
    "🧮 Fechamentos",
    "🧪 Comparador de estratégias",
    "📚 Histórico",
])

with tab1:
    st.subheader("Frequência histórica — todos os concursos")
    fig = px.bar(overall_freq.sort_values("Número"), x="Dezena", y="Ocorrências",
                 hover_data=["Frequência (%)"], title="Ocorrências de cada dezena (01 a 25)")
    fig.update_layout(xaxis_title="Dezena", yaxis_title="Quantidade de concursos")
    st.plotly_chart(fig, width="stretch")
    left, right = st.columns(2)
    with left:
        st.markdown("**15 dezenas mais frequentes**")
        st.dataframe(overall_freq.head(15)[["Dezena","Ocorrências","Frequência (%)"]], hide_index=True, width="stretch")
    with right:
        st.markdown("**Pares mais recorrentes**")
        st.dataframe(pair_table(history, 15), hide_index=True, width="stretch")

    st.divider()
    st.subheader("Probabilidades e prêmios de uma aposta simples")
    prob_col, info_col = st.columns([1.3, 1])
    with prob_col:
        st.dataframe(tabela_probabilidades(), hide_index=True, width="stretch")
    with info_col:
        st.metric("Custo da aposta simples (15 dezenas)", f"R$ {PRECO_APOSTA:.2f}".replace(".", ","))
        st.metric(
            "Retorno médio em prêmios fixos por aposta",
            f"R$ {RETORNO_FIXO_ESPERADO:.2f}".replace(".", ","),
            help="Média de longo prazo das faixas de 11, 12 e 13 acertos. As faixas de 14 e 15 são pagas por rateio e não entram nesta conta.",
        )
        st.metric(
            f"Com o seu orçamento ({max_apostas_mes} apostas/mês)",
            f"{brl(max_apostas_mes * RETORNO_FIXO_ESPERADO)} de volta por mês",
            delta=f"saldo médio de {brl(max_apostas_mes * (RETORNO_FIXO_ESPERADO - PRECO_APOSTA))}",
            delta_color="off",
            help="Média de longo prazo só com os prêmios fixos. Na maioria dos meses o retorno é zero ou um prêmio de R$ 7.",
        )
        st.caption(
            "Valores de aposta e prêmios fixos vigentes em 2026. Confira sempre no site da CAIXA, "
            "porque podem ser reajustados."
        )

with tab2:
    st.subheader("Análise exclusiva dos concursos terminados em zero")
    st.write(
        f"Foram identificados {len(final0)} concursos: 10, 20, 30, 40... "
        f"até {int(final0['concurso'].max()) if len(final0) else 0}."
    )

    if len(final0):
        total_final0 = len(final0)
        expected_pct = 60.0  # Em cada sorteio, 15 das 25 dezenas são selecionadas.
        above = int((final0_freq["Frequência (%)"] > expected_pct).sum())
        below = int((final0_freq["Frequência (%)"] < expected_pct).sum())
        equal = int((final0_freq["Frequência (%)"] == expected_pct).sum())

        metric1, metric2, metric3, metric4 = st.columns(4)
        metric1.metric("Concursos analisados", f"{total_final0:,}".replace(",", "."))
        metric2.metric("Dezenas acima de 60%", str(above))
        metric3.metric("Dezenas abaixo de 60%", str(below))
        metric4.metric("Referência teórica", "60,00%")

        st.divider()
        st.markdown("### 🏆 Top 15 dezenas dos concursos final 0")
        top15 = final0_freq.head(15).copy().reset_index(drop=True)
        top15.insert(0, "Posição", range(1, len(top15) + 1))
        top15 = top15.rename(columns={
            "Dezena": "Dezena",
            "Ocorrências": "Aparições",
        })
        st.dataframe(
            top15[["Posição", "Dezena", "Aparições", "Frequência (%)"]],
            hide_index=True,
            width="stretch",
        )

        st.markdown("### 🤝 Pares que mais saem juntos")
        st.caption(
            "A tabela apresenta as duplas mais recorrentes. O mapa de calor permite "
            "comparar qualquer combinação entre as 25 dezenas."
        )
        pair_col, heat_col = st.columns([0.85, 1.5])
        with pair_col:
            st.markdown("**20 pares mais recorrentes**")
            st.dataframe(
                pair_table(final0, 20),
                hide_index=True,
                width="stretch",
            )
        with heat_col:
            st.markdown("**Mapa de calor — coocorrência das dezenas**")
            heatmap = px.imshow(
                pair_matrix(final0),
                aspect="auto",
                color_continuous_scale="Viridis",
                labels={
                    "x": "Dezena",
                    "y": "Dezena",
                    "color": "Concursos juntos",
                },
                title="Quantidade de concursos em que cada par apareceu",
            )
            heatmap.update_layout(
                xaxis_title="Dezena",
                yaxis_title="Dezena",
                coloraxis_colorbar_title="Concursos",
            )
            heatmap.update_traces(
                hovertemplate=(
                    "Dezena da coluna: %{x}<br>"
                    "Dezena da linha: %{y}<br>"
                    "Concursos juntos: %{z}<extra></extra>"
                )
            )
            st.plotly_chart(heatmap, width="stretch")

        st.divider()
        st.markdown("### 🎯 Frequência observada versus expectativa teórica de 60%")
        st.caption(
            "Como são sorteadas 15 dezenas entre 25, cada dezena tem probabilidade "
            "teórica de 15/25 = 60% em qualquer concurso. A diferença abaixo é "
            "expressa em pontos percentuais (p.p.), não em aumento de probabilidade futura."
        )

        comparison = final0_freq[[
            "Dezena", "Número", "Ocorrências", "Frequência (%)"
        ]].copy()
        comparison["Esperado (%)"] = expected_pct
        comparison["Diferença (p.p.)"] = (
            comparison["Frequência (%)"] - expected_pct
        ).round(2)
        comparison["Situação"] = comparison["Diferença (p.p.)"].apply(
            lambda value: (
                "Acima de 60%" if value > 0 else
                "Abaixo de 60%" if value < 0 else
                "Igual a 60%"
            )
        )

        deviation_fig = px.bar(
            comparison.sort_values("Número"),
            x="Dezena",
            y="Frequência (%)",
            color="Situação",
            hover_data=["Ocorrências", "Esperado (%)", "Diferença (p.p.)"],
            color_discrete_map={
                "Acima de 60%": "#16A36A",
                "Abaixo de 60%": "#E09B35",
                "Igual a 60%": "#8A8A8A",
            },
            title="Frequência observada de cada dezena nos concursos final 0",
        )
        deviation_fig.add_hline(
            y=expected_pct,
            line_dash="dash",
            line_color="#E05252",
            annotation_text="Referência teórica: 60%",
            annotation_position="top left",
        )
        deviation_fig.update_layout(
            xaxis_title="Dezena",
            yaxis_title="Frequência nos concursos final 0 (%)",
            legend_title="Comparação com 60%",
        )
        st.plotly_chart(deviation_fig, width="stretch")

        st.markdown("**Tabela completa — diferença em relação aos 60%**")
        st.dataframe(
            comparison[[
                "Dezena", "Ocorrências", "Frequência (%)",
                "Esperado (%)", "Diferença (p.p.)", "Situação"
            ]].sort_values("Frequência (%)", ascending=False),
            hide_index=True,
            width="stretch",
        )

        st.divider()
        st.markdown("### Comparação entre o histórico geral e os concursos final 0")
        compare = overall_freq[["Dezena", "Frequência (%)"]].merge(
            final0_freq[["Dezena", "Frequência (%)"]],
            on="Dezena",
            suffixes=(" geral", " final 0"),
        )
        compare = compare.rename(columns={
            "Frequência (%) geral": "Histórico geral (%)",
            "Frequência (%) final 0": "Concursos final 0 (%)",
        })
        compare_long = compare.melt(
            id_vars="Dezena",
            var_name="Recorte",
            value_name="Frequência (%)",
        )
        st.plotly_chart(
            px.bar(
                compare_long,
                x="Dezena",
                y="Frequência (%)",
                color="Recorte",
                barmode="group",
                title="Frequência por dezena: todos os concursos versus final 0",
            ),
            width="stretch",
        )
    else:
        st.warning("Ainda não há concursos final 0 na base.")

with tab3:
    st.subheader("Frequência e dezenas há mais tempo sem sair")
    period = st.selectbox("Janela de concursos para frequência recente", [20, 50, 100, 200, 500], index=2)
    recent = frequency_table(history.tail(min(period, len(history))))
    gap_rows = []
    last_draw = int(history["concurso"].max())
    for n in range(1, 26):
        seen = last_seen_by_number[n]
        gap_rows.append({"Dezena": f"{n:02d}", "Último concurso": seen, "Atraso atual": last_draw - seen})
    gaps = pd.DataFrame(gap_rows).sort_values("Atraso atual", ascending=False)
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**Frequência nos últimos {min(period,len(history))} concursos**")
        st.dataframe(recent, hide_index=True, width="stretch")
    with col2:
        st.markdown("**Atraso atual por dezena**")
        st.dataframe(gaps, hide_index=True, width="stretch")
    st.bar_chart(gaps.set_index("Dezena")["Atraso atual"])

with tab4:
    st.subheader("Gerador de combinações")
    st.caption(
        "Escolha um perfil estatístico, incluindo uma referência totalmente aleatória. Cada estratégia organiza os números de maneira diferente, "
        "mas não altera a probabilidade matemática de uma combinação."
    )

    strategy_options = [
        "Quentes — mais sorteadas",
        "Frias — menos sorteadas",
        "Mista — quentes + frias",
        "Especial — concursos final 0",
        "Tendência recente",
        "Mais atrasadas",
        "Equilibrada",
        "Carteira diversificada",
        "Aleatória — referência",
    ]

    gen_col1, gen_col2, gen_col3 = st.columns(3)
    with gen_col1:
        strategy = st.selectbox("Perfil de geração", strategy_options)
    with gen_col2:
        qty_options = sorted({q for q in [5, 10, 15, 20, 30] if q <= max_apostas_mes} | {max_apostas_mes})
        qty = st.selectbox(
            "Quantidade de jogos",
            qty_options,
            index=len(qty_options) - 1,
            help=f"Limitado ao orçamento mensal: até {max_apostas_mes} apostas (R$ {max_apostas_mes * PRECO_APOSTA:.2f}).",
        )
    with gen_col3:
        candidate_size = st.slider(
            "Tamanho do grupo candidato",
            min_value=18,
            max_value=25,
            value=20,
            help="Nas estratégias baseadas em ranking, o gerador seleciona 15 dezenas dentro deste grupo, favorecendo as primeiras posições.",
        )

    recent_window = st.selectbox(
        "Janela para tendência recente",
        [50, 100, 200],
        index=1,
        help="Usada quando o perfil Tendência recente está selecionado.",
    )

    strategy_descriptions = {
        "Quentes — mais sorteadas": "Dá maior peso às dezenas que mais apareceram em todo o histórico.",
        "Frias — menos sorteadas": "Dá maior peso às dezenas com menor frequência histórica. 'Frias' descreve o passado, não uma menor chance no próximo sorteio.",
        "Mista — quentes + frias": "Combina 6 dezenas do grupo mais frequente, 6 do menos frequente e 3 do grupo intermediário.",
        "Especial — concursos final 0": "Usa o ranking calculado somente com concursos 10, 20, 30, 40 e assim por diante.",
        "Tendência recente": f"Prioriza as dezenas mais frequentes nos últimos {recent_window} concursos.",
        "Mais atrasadas": "Prioriza as dezenas há mais concursos sem aparecer.",
        "Equilibrada": "Filtra combinações com distribuição de pares/ímpares, metade inferior/superior, faixas numéricas e soma dentro de intervalos amplos.",
        "Carteira diversificada": "Ao gerar vários jogos, reduz gradualmente o peso das dezenas já usadas para espalhar melhor a cobertura entre as apostas.",
        "Aleatória — referência": "Gera combinações sem usar ranking histórico. Serve como grupo de comparação para as outras estratégias.",
    }
    st.info(strategy_descriptions[strategy])

    with st.expander("Filtros opcionais", expanded=False):
        evitar_populares = st.checkbox(
            "Evitar jogos com padrões populares",
            value=True,
            help=(
                "Descarta jogos com sequências longas, linhas ou colunas inteiras do volante em nível raro "
                "nos sorteios reais, 13 ou mais dezenas do último resultado, ou iguais a um resultado já sorteado. "
                "Não muda a chance de acertar; reduz o risco de dividir o prêmio de 14 e 15 acertos com muita gente."
            ),
        )
        repetidas = st.slider(
            f"Dezenas repetidas do último concurso ({int(last_row['concurso'])})",
            min_value=0,
            max_value=15,
            value=(0, 15),
            help="Em média, 9 das 15 dezenas se repetem de um concurso para o outro. Use para limitar o intervalo.",
        )
        st.caption(
            f"Limites usados no filtro de padrões (percentil 99 dos sorteios reais): sequência até "
            f"{padroes_reais['seq']} números, até {padroes_reais['linhas']} linha(s) e "
            f"{padroes_reais['colunas']} coluna(s) inteiras do volante."
        )

    def filtro_gerador(game):
        rep_count = len(set(game) & set(ultimo_resultado))
        if not repetidas[0] <= rep_count <= repetidas[1]:
            return False
        if evitar_populares and alertas_padrao(game, padroes_reais, ultimo_resultado, resultados_sorteados):
            return False
        return True

    if st.button("🎯 Gerar jogos", type="primary"):
        recent_rank = frequency_table(history.tail(min(recent_window, len(history))))["Número"].tolist()
        generated_games = build_games(
            strategy=strategy,
            quantity=qty,
            candidate_size=candidate_size,
            overall_rank=overall_rank,
            cold_rank=cold_rank,
            final0_rank=final0_rank,
            recent_rank=recent_rank,
            overdue_rank=overdue_rank,
            seed=None,
            filtro=filtro_gerador,
        )
        if len(generated_games) < qty:
            st.warning(
                f"Só foi possível gerar {len(generated_games)} de {qty} jogos com os filtros escolhidos. "
                "Amplie o intervalo de repetidas ou o grupo candidato."
            )
        st.session_state["games"] = generated_games
        st.session_state["games_strategy"] = strategy
        st.session_state["games_recent_window"] = recent_window
        st.session_state["games_candidate_size"] = candidate_size

    if st.session_state.get("games"):
        current_games = st.session_state["games"]
        st.write(
            f"**{len(current_games)} jogos gerados · "
            f"Perfil: {st.session_state.get('games_strategy', '')}**"
        )

        used_numbers = sorted({n for game in current_games for n in game})
        avg_odd = sum(sum(n % 2 for n in game) for game in current_games) / len(current_games)
        avg_sum = sum(sum(game) for game in current_games) / len(current_games)
        summary1, summary2, summary3 = st.columns(3)
        summary1.metric("Dezenas diferentes utilizadas", f"{len(used_numbers)} de 25")
        summary2.metric("Média de ímpares por jogo", f"{avg_odd:.1f}".replace(".", ","))
        summary3.metric("Soma média das dezenas", f"{avg_sum:.1f}".replace(".", ","))

        for idx, game in enumerate(current_games, 1):
            balls = "".join([f'<span class="ball">{n:02d}</span>' for n in game])
            odd_count = sum(n % 2 for n in game)
            even_count = 15 - odd_count
            low_count = sum(n <= 13 for n in game)
            high_count = 15 - low_count
            number_sum = sum(game)
            repeated = len(set(game) & set(ultimo_resultado))
            st.markdown(f"**Jogo {idx:02d}**<br>{balls}", unsafe_allow_html=True)
            st.caption(
                f"Pares: {even_count} · Ímpares: {odd_count} · "
                f"01–13: {low_count} · 14–25: {high_count} · Soma: {number_sum} · "
                f"Repetidas do último concurso: {repeated}"
            )
            alerts = alertas_padrao(game, padroes_reais, ultimo_resultado, resultados_sorteados)
            if alerts:
                st.caption("⚠️ Padrão popular: " + "; ".join(alerts))

        if st.button(
            "✅ Enviar estes jogos para o Conferidor",
            on_click=enviar_para_conferidor,
            args=(current_games,),
        ):
            st.success("Jogos copiados. Abra a aba ✅ Conferidor.")

        games_df = pd.DataFrame([
            {
                "Jogo": i + 1,
                **{f"D{j + 1:02d}": f"{n:02d}" for j, n in enumerate(game)},
                "Pares": 15 - sum(n % 2 for n in game),
                "Ímpares": sum(n % 2 for n in game),
                "Soma": sum(game),
            }
            for i, game in enumerate(current_games)
        ])

        csv_data = games_df.to_csv(index=False, sep=";", encoding="utf-8-sig")
        st.download_button(
            "⬇️ Baixar jogos em CSV",
            csv_data,
            "jogos_lotofacil.csv",
            "text/csv",
        )

        excel_buffer = io.BytesIO()
        recent_export = frequency_table(
            history.tail(min(st.session_state.get("games_recent_window", 100), len(history)))
        )
        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
            games_df.to_excel(writer, sheet_name="Jogos", index=False)
            overall_freq.to_excel(writer, sheet_name="Ranking geral", index=False)
            cold_freq.to_excel(writer, sheet_name="Ranking frias", index=False)
            final0_freq.to_excel(writer, sheet_name="Ranking final 0", index=False)
            recent_export.to_excel(writer, sheet_name="Tendência recente", index=False)
        st.download_button(
            "📊 Baixar relatório Excel",
            excel_buffer.getvalue(),
            "relatorio_lotofacil.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


with tab_conf:
    st.subheader("✅ Conferidor de jogos")
    st.caption(
        "Cole um jogo por linha, com 15 a 20 dezenas separadas por espaço, vírgula ou ponto e vírgula. "
        "Você também pode enviar os jogos da aba Gerador com o botão no fim da lista."
    )
    texto_jogos = st.text_area(
        "Seus jogos",
        key="conferidor_texto",
        height=160,
        placeholder="01 02 03 05 07 08 10 11 13 14 17 19 20 22 25",
    )
    jogos_usuario, erros_jogos = ler_jogos(texto_jogos or "")
    for erro in erros_jogos:
        st.warning(erro)

    if jogos_usuario:
        contest_min = int(history["concurso"].min())
        contest_max = int(history["concurso"].max())
        conf_col1, conf_col2 = st.columns(2)
        with conf_col1:
            concurso_alvo = st.number_input(
                "Conferir no concurso",
                min_value=contest_min,
                max_value=contest_max,
                value=contest_max,
                step=1,
            )
        with conf_col2:
            meses_conf = st.selectbox(
                "Simular nos últimos",
                [6, 12, 24, 36, 60],
                index=1,
                format_func=lambda v: f"{v} meses",
            )

        custo_rodada = sum(custo_aposta(len(j)) for j in jogos_usuario)
        if custo_rodada > orcamento_mensal:
            st.warning(
                f"Estes {len(jogos_usuario)} jogos custam {brl(custo_rodada)} por concurso, acima do seu orçamento "
                f"de {brl(orcamento_mensal)} por mês. A simulação abaixo considera jogá-los uma vez por mês, "
                "mas isso estoura o orçamento."
            )
            rodadas_mes = 1
        else:
            rodadas_mes = int(orcamento_mensal // custo_rodada)
            st.info(
                f"Estes {len(jogos_usuario)} jogos custam {brl(custo_rodada)} por concurso. Com {brl(orcamento_mensal)} "
                f"por mês, dá para jogá-los em **{rodadas_mes} {'concurso' if rodadas_mes == 1 else 'concursos'} por mês** "
                f"({brl(rodadas_mes * custo_rodada)})."
            )

        alvo = history[history["concurso"] == concurso_alvo]
        if alvo.empty:
            st.info(f"O concurso {concurso_alvo} não está na base.")
        else:
            alvo_row = alvo.iloc[0]
            sorteadas = list(alvo_row["dezenas"])
            st.markdown(f"**Resultado do concurso {int(concurso_alvo)}**")
            st.markdown("".join(f'<span class="ball">{n:02d}</span>' for n in sorteadas), unsafe_allow_html=True)

            linhas_conf = []
            for idx, jogo in enumerate(jogos_usuario, start=1):
                acertadas, contagem = conferir_jogo(jogo, sorteadas)
                premio = valor_premios_fixos(contagem)
                faixas = ", ".join(f"{q}× {k} pts" for k, q in sorted(contagem.items(), reverse=True) if q)
                linhas_conf.append({
                    "Jogo": idx,
                    "Qtd. dezenas": len(jogo),
                    "Acertos": len(acertadas),
                    "Dezenas acertadas": " ".join(f"{n:02d}" for n in acertadas),
                    "Faixas premiadas": faixas or "—",
                    "Prêmios fixos (R$)": round(premio, 2),
                    "Custo (R$)": round(custo_aposta(len(jogo)), 2),
                })
            st.dataframe(pd.DataFrame(linhas_conf), hide_index=True, width="stretch")
            st.caption(
                "Apostas com 16 a 20 dezenas valem como todas as combinações de 15 dentro delas; a coluna de faixas "
                "mostra quantas dessas combinações premiaram. Prêmios de 14 e 15 acertos são por rateio e não entram na soma."
            )

        st.markdown(
            f"**Se você tivesse jogado estes jogos em {rodadas_mes} concurso(s) por mês, "
            f"nos últimos {meses_conf} meses**"
        )
        plano_conf = plano_orcamento_mensal(history, meses_conf, rodadas_mes, 1)
        concursos_sim = history.iloc[sorted(plano_conf)]
        linhas_mes = []
        for mes, grupo in concursos_sim.groupby(concursos_sim["data"].dt.to_period("M")):
            sim_mes = conferir_historico(jogos_usuario, grupo)
            linhas_mes.append({
                "Mês": mes.strftime("%m/%Y"),
                "Concursos jogados": len(grupo),
                "Gasto (R$)": round(float(sim_mes["Gasto (R$)"].sum()), 2),
                "Prêmios fixos (R$)": round(float(sim_mes["Prêmios fixos (R$)"].sum()), 2),
                "11 pts": int(sim_mes["11 acertos"].sum()),
                "12 pts": int(sim_mes["12 acertos"].sum()),
                "13 pts": int(sim_mes["13 acertos"].sum()),
                "14 pts": int(sim_mes["14 acertos"].sum()),
                "15 pts": int(sim_mes["15 acertos"].sum()),
            })
        por_mes = pd.DataFrame(linhas_mes)
        por_mes["Saldo (R$)"] = (por_mes["Prêmios fixos (R$)"] - por_mes["Gasto (R$)"]).round(2)
        por_mes["Saldo acumulado (R$)"] = por_mes["Saldo (R$)"].cumsum().round(2)

        gasto_total = float(por_mes["Gasto (R$)"].sum())
        retorno_total = float(por_mes["Prêmios fixos (R$)"].sum())
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Gasto no período", brl(gasto_total))
        s2.metric("Prêmios fixos", brl(retorno_total))
        s3.metric("Saldo", brl(retorno_total - gasto_total))
        s4.metric("Meses com algum prêmio", f"{int((por_mes['Prêmios fixos (R$)'] > 0).sum())} de {len(por_mes)}")

        saldo_fig = px.bar(
            por_mes,
            x="Mês",
            y="Saldo (R$)",
            color=np.where(por_mes["Saldo (R$)"] >= 0, "Mês positivo", "Mês negativo"),
            color_discrete_map={"Mês positivo": "#16A36A", "Mês negativo": "#E09B35"},
            title="Saldo de cada mês (prêmios fixos menos gasto)",
        )
        saldo_fig.update_layout(legend_title="", xaxis_title="Mês")
        st.plotly_chart(saldo_fig, width="stretch")
        st.dataframe(por_mes, hide_index=True, width="stretch")

        with st.expander("Detalhe por jogo no período"):
            st.dataframe(conferir_historico(jogos_usuario, concursos_sim), hide_index=True, width="stretch")
        st.caption(
            "Simulação retrospectiva: os mesmos jogos em concursos espaçados ao longo de cada mês. "
            "Prêmios de 14 e 15 acertos (rateio) aparecem na contagem mas não entram no saldo. "
            "Serve para conferir histórico, não para prever resultados."
        )

with tab_fech:
    st.subheader("🧮 Fechamentos e apostas com mais dezenas")
    st.caption(
        "Escolha um grupo de 16 a 19 dezenas. O app monta apostas simples de 15 dezenas dentro dele com uma garantia: "
        "se pelo menos X das suas dezenas forem sorteadas, pelo menos uma aposta faz Y pontos. "
        "Fechamentos não aumentam a chance por real apostado; eles organizam a cobertura e mostram o custo."
    )

    dezenas_fech = st.multiselect(
        "Dezenas do grupo (16 a 19)",
        options=list(range(1, 26)),
        default=sorted(overall_rank[:17]),
        format_func=lambda n: f"{n:02d}",
    )
    f_col1, f_col2 = st.columns(2)
    with f_col1:
        condicao = st.selectbox(
            "Condição: se forem sorteadas pelo menos",
            [15, 14, 13, 12, 11],
            index=1,
            format_func=lambda v: f"{v} das minhas dezenas",
        )
    with f_col2:
        opcoes_garantia = [g for g in [15, 14, 13, 12, 11] if g <= condicao]
        garantia = st.selectbox(
            "Garantia: pelo menos uma aposta faz",
            opcoes_garantia,
            index=min(1, len(opcoes_garantia) - 1),
            format_func=lambda v: f"{v} pontos",
        )

    n_grupo = len(dezenas_fech)
    if not 16 <= n_grupo <= 19:
        st.info(f"Selecionadas: {n_grupo}. Escolha entre 16 e 19 dezenas.")
    else:
        aposta_cheia = custo_aposta(n_grupo)
        cabe_cheia = "cabe" if aposta_cheia <= orcamento_mensal else "não cabe"
        st.caption(
            f"Para comparar: marcar as {n_grupo} dezenas numa única aposta custa {brl(aposta_cheia)} "
            f"({int(aposta_cheia / PRECO_APOSTA)} apostas simples), cobre todas as combinações e "
            f"{cabe_cheia} no seu orçamento de {brl(orcamento_mensal)}."
        )

        with st.expander(f"O que cabe em {brl(orcamento_mensal)} com {n_grupo} dezenas", expanded=True):
            opcoes = opcoes_fechamento(n_grupo)
            opcoes["Cabe no orçamento"] = np.where(opcoes["Custo"] <= orcamento_mensal, "✅ Sim", "❌ Não")
            opcoes["Custo"] = opcoes["Custo"].apply(brl)
            st.dataframe(opcoes, hide_index=True, width="stretch")
            st.caption("A quantidade de apostas não depende de quais dezenas você escolheu, só de quantas.")
        if st.button("🧮 Montar fechamento", type="primary"):
            with st.spinner("Calculando a menor quantidade de apostas que encontrei para essa garantia..."):
                jogos_fech, garantido = gerar_fechamento(dezenas_fech, garantia, condicao)
            st.session_state["fechamento"] = {
                "jogos": jogos_fech,
                "garantido": garantido,
                "dezenas": sorted(dezenas_fech),
                "garantia": garantia,
                "condicao": condicao,
            }

        fech = st.session_state.get("fechamento")
        if fech and fech["dezenas"] == sorted(dezenas_fech):
            jogos_fech = fech["jogos"]
            custo_fech = len(jogos_fech) * PRECO_APOSTA
            m1, m2, m3 = st.columns(3)
            m1.metric("Apostas simples", len(jogos_fech))
            m2.metric("Custo", brl(custo_fech))
            m3.metric("Economia vs. aposta cheia", f"{(1 - custo_fech / aposta_cheia) * 100:.1f}%".replace(".", ","))
            if custo_fech > orcamento_mensal:
                st.warning(
                    f"Este fechamento custa {brl(custo_fech)}, acima do seu orçamento de {brl(orcamento_mensal)}. "
                    "Veja na tabela acima uma combinação que cabe."
                )
            if fech["garantido"]:
                st.success(
                    f"Garantia verificada: se {fech['condicao']} ou mais das {len(fech['dezenas'])} dezenas forem "
                    f"sorteadas, pelo menos uma aposta faz {fech['garantia']} pontos."
                )
            fech_df = pd.DataFrame([
                {"Aposta": i + 1, "Dezenas": " ".join(f"{n:02d}" for n in jogo)}
                for i, jogo in enumerate(jogos_fech)
            ])
            st.dataframe(fech_df, hide_index=True, width="stretch")
            st.download_button(
                "⬇️ Baixar fechamento em CSV",
                fech_df.to_csv(index=False, sep=";", encoding="utf-8-sig"),
                "fechamento_lotofacil.csv",
                "text/csv",
            )
            if st.button(
                "✅ Enviar fechamento para o Conferidor",
                on_click=enviar_para_conferidor,
                args=(jogos_fech,),
            ):
                st.success("Apostas copiadas. Abra a aba ✅ Conferidor.")


with tab5:
    st.subheader("🧪 Comparador de estratégias — backtest histórico")
    st.caption(
        "O teste percorre concursos passados em sequência. Para cada concurso avaliado, "
        "os rankings são recalculados usando somente resultados anteriores àquele sorteio."
    )
    st.info(
        "Este é um teste retrospectivo, não uma previsão. O desempenho passado pode variar "
        "por acaso e não altera as probabilidades matemáticas dos próximos concursos."
    )

    bt_mode = st.radio(
        "Tipo de simulação",
        ["Com o meu orçamento mensal", "Estudo amplo (ignora o orçamento)"],
        horizontal=True,
        key="bt_mode",
        help=(
            "Com o orçamento: cada estratégia joga só as apostas que cabem no seu limite por mês, "
            "como você jogaria de verdade. Estudo amplo: simula muito mais apostas para medir as "
            "estratégias com precisão, sem relação com quanto você gastaria."
        ),
    )
    modo_orcamento = bt_mode == "Com o meu orçamento mensal"

    bt_col1, bt_col2, bt_col3 = st.columns(3)
    if modo_orcamento:
        with bt_col1:
            bt_months = st.selectbox(
                "Período simulado",
                [6, 12, 24, 36, 60],
                index=2,
                format_func=lambda v: f"Últimos {v} meses",
                key="bt_months",
            )
        with bt_col2:
            per_contest_options = sorted({q for q in [1, 2, 5, 10] if q <= max_apostas_mes} | {max_apostas_mes})
            bt_per_contest = st.selectbox(
                "Como distribuir as apostas do mês",
                per_contest_options,
                index=0,
                format_func=lambda q: (
                    f"Todas as {max_apostas_mes} num só concurso" if q == max_apostas_mes
                    else f"{q} por concurso, em {-(-max_apostas_mes // q)} concursos"
                ),
                key="bt_per_contest",
            )
        bt_window, bt_bets = None, None
    else:
        with bt_col1:
            bt_window = st.selectbox(
                "Concursos a testar",
                [100, 200, 500, 1000],
                index=2,
                key="bt_window",
                help="Janelas maiores dão resultados mais confiáveis. 1.000 concursos leva cerca de 20 a 40 segundos.",
            )
        with bt_col2:
            bt_bets = st.selectbox("Apostas por estratégia em cada concurso", [1, 3, 5, 10], index=2, key="bt_bets")
        bt_months, bt_per_contest = None, None
    with bt_col3:
        bt_candidate_size = st.slider(
            "Grupo candidato das estratégias por ranking",
            min_value=18,
            max_value=25,
            value=20,
            key="bt_candidate_size",
        )

    bt_recent_window = st.selectbox(
        "Janela da estratégia de tendência recente",
        [50, 100, 200],
        index=1,
        key="bt_recent_window",
    )

    if modo_orcamento:
        bt_plan = plano_orcamento_mensal(history, bt_months, max_apostas_mes, bt_per_contest)
        apostas_por_estrategia = sum(bt_plan.values())
        st.caption(
            f"Cada uma das {len(BACKTEST_STRATEGIES)} estratégias joga {max_apostas_mes} apostas por mês "
            f"({brl(max_apostas_mes * PRECO_APOSTA)}) durante {bt_months} meses: "
            f"{apostas_por_estrategia} apostas e {brl(apostas_por_estrategia * PRECO_APOSTA)} no total por estratégia."
        )
    else:
        bt_plan = None
        st.caption(
            f"Serão comparadas {len(BACKTEST_STRATEGIES)} estratégias, incluindo uma referência aleatória, com "
            f"{bt_window * bt_bets:,} apostas simuladas por estratégia. ".replace(",", ".")
            + "Este modo mede as estratégias; os valores em reais não representam um gasto real seu."
        )

    if st.button("▶️ Executar simulação", type="primary", key="run_backtest"):
        progress_bar = st.progress(0, text="Preparando simulação...")
        with st.spinner("Executando a simulação histórica sem vazamento de informação..."):
            bt_results, bt_draws_tested = run_strategy_backtest(
                history=history,
                test_window=bt_window or 0,
                bets_per_draw=bt_bets or 0,
                candidate_size=bt_candidate_size,
                recent_window=bt_recent_window,
                progress=progress_bar,
                plan=bt_plan,
            )
        progress_bar.empty()
        st.session_state["backtest_results"] = bt_results
        st.session_state["backtest_draws_tested"] = bt_draws_tested
        st.session_state["backtest_config"] = {
            "modo_orcamento": modo_orcamento,
            "window": bt_window,
            "bets": bt_bets,
            "months": bt_months,
            "per_contest": bt_per_contest,
            "apostas_mes": max_apostas_mes,
            "candidate_size": bt_candidate_size,
            "recent_window": bt_recent_window,
        }

    if "backtest_results" in st.session_state:
        results = st.session_state["backtest_results"]
        config = st.session_state.get("backtest_config", {})
        summary = summarize_backtest(results)

        if results.empty:
            st.warning("Nenhuma aposta foi gerada. Tente executar novamente.")
        else:
            contest_count = int(st.session_state.get("backtest_draws_tested", 0))
            total_bets = len(results)
            first_contest = int(results["Concurso testado"].min())
            last_contest = int(results["Concurso testado"].max())

            if config.get("modo_orcamento"):
                results = results.copy()
                results["Prêmio (R$)"] = results["Acertos"].map(PREMIOS_FIXOS).fillna(0.0)
                mensal = (
                    results.groupby(["Estratégia", "Mês"])
                    .agg(Apostas=("Acertos", "size"), Premios=("Prêmio (R$)", "sum"),
                         Quatorze=("Acertos", lambda x: int((x >= 14).sum())))
                    .reset_index()
                )
                mensal["Gasto"] = mensal["Apostas"] * PRECO_APOSTA
                mensal["Saldo"] = mensal["Premios"] - mensal["Gasto"]
                mensal = mensal.sort_values(["Estratégia", "Mês"])
                mensal["Saldo acumulado"] = mensal.groupby("Estratégia")["Saldo"].cumsum()
                n_meses = mensal["Mês"].nunique()

                resumo_mensal = (
                    mensal.groupby("Estratégia")
                    .agg(
                        Meses=("Mês", "size"),
                        Gasto=("Gasto", "sum"),
                        Premios=("Premios", "sum"),
                        Saldo=("Saldo", "sum"),
                        SaldoMedio=("Saldo", "mean"),
                        MesesComPremio=("Premios", lambda x: int((x > 0).sum())),
                        MesesNoLucro=("Saldo", lambda x: int((x > 0).sum())),
                        MelhorMes=("Premios", "max"),
                        Quatorze=("Quatorze", "sum"),
                    )
                    .reset_index()
                    .sort_values("Saldo", ascending=False)
                )
                esperado_mes = config["apostas_mes"] * (RETORNO_FIXO_ESPERADO - PRECO_APOSTA)

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Meses simulados", n_meses)
                m2.metric("Gasto por estratégia", brl(config["apostas_mes"] * PRECO_APOSTA * n_meses))
                m3.metric(
                    "Melhor saldo no período",
                    brl(float(resumo_mensal["Saldo"].max())),
                    help=f"Estratégia: {resumo_mensal.iloc[0]['Estratégia']}",
                )
                m4.metric("Saldo esperado pela matemática", brl(esperado_mes * n_meses))

                st.markdown(f"### Seu orçamento: {config['apostas_mes']} apostas por mês")
                tabela_mensal = pd.DataFrame({
                    "Estratégia": resumo_mensal["Estratégia"],
                    "Meses": resumo_mensal["Meses"],
                    "Gasto": resumo_mensal["Gasto"].apply(brl),
                    "Prêmios fixos": resumo_mensal["Premios"].apply(brl),
                    "Saldo": resumo_mensal["Saldo"].apply(brl),
                    "Saldo médio/mês": resumo_mensal["SaldoMedio"].apply(brl),
                    "Meses com prêmio": resumo_mensal["MesesComPremio"],
                    "Meses no lucro": resumo_mensal["MesesNoLucro"],
                    "Maior prêmio num mês": resumo_mensal["MelhorMes"].apply(brl),
                    "Apostas com 14+": resumo_mensal["Quatorze"],
                })
                st.dataframe(tabela_mensal, hide_index=True, width="stretch")
                st.caption(
                    f"Saldo médio esperado pela matemática: {brl(esperado_mes)} por mês para qualquer estratégia "
                    "(só prêmios fixos). Prêmios de 14 e 15 acertos são rateio: aparecem na contagem, mas não no saldo."
                )

                meses_ordem = sorted(mensal["Mês"].unique())
                referencia = pd.DataFrame({
                    "Estratégia": "Esperado pela matemática",
                    "Mês": meses_ordem,
                    "Saldo acumulado": [esperado_mes * (i + 1) for i in range(len(meses_ordem))],
                })
                linha_fig = px.line(
                    pd.concat([mensal[["Estratégia", "Mês", "Saldo acumulado"]], referencia], ignore_index=True),
                    x="Mês",
                    y="Saldo acumulado",
                    color="Estratégia",
                    title="Saldo acumulado mês a mês (prêmios fixos menos gasto)",
                )
                linha_fig.update_traces(
                    selector={"name": "Esperado pela matemática"},
                    line={"dash": "dash", "color": "#E05252", "width": 3},
                )
                linha_fig.update_layout(xaxis_title="Mês", yaxis_title="Saldo acumulado (R$)")
                st.plotly_chart(linha_fig, width="stretch")

            top_rate = float(summary.iloc[0]["Taxa 11+ (%)"])
            metric1, metric2, metric3, metric4 = st.columns(4)
            metric1.metric("Concursos jogados", f"{contest_count:,}".replace(",", "."))
            metric2.metric("Apostas simuladas", f"{total_bets:,}".replace(",", "."))
            metric3.metric("Faixa testada", f"{first_contest}–{last_contest}")
            metric4.metric(
                "Maior taxa 11+ observada",
                f"{top_rate:.2f}%".replace(".", ","),
                delta=f"{top_rate - PROB_11_MAIS * 100:+.2f}".replace(".", ",") + " p.p. vs. teórico",
                delta_color="off",
            )

            taxa_teorica_txt = f"{PROB_11_MAIS * 100:.2f}%".replace(".", ",")
            significant = summary[summary["Resultado do teste"] != "Igual ao acaso"]
            if significant.empty:
                pouco = (
                    " Com o número de apostas que cabe no orçamento, a margem de erro é grande: "
                    "use o Estudo amplo para medir as estratégias com mais precisão."
                    if config.get("modo_orcamento") else ""
                )
                st.success(
                    "**Conclusão:** nenhuma estratégia ficou diferente do acaso nesta simulação. "
                    f"A taxa teórica de 11+ acertos de qualquer aposta é {taxa_teorica_txt}; "
                    "as diferenças entre as estratégias cabem na variação natural." + pouco
                )
            else:
                nomes = ", ".join(
                    f"{row['Estratégia']} ({row['Resultado do teste'].lower()})"
                    for _, row in significant.iterrows()
                )
                st.warning(
                    f"**Diferença estatística detectada em:** {nomes}. Antes de confiar nisso, repita o teste "
                    "com outro período: um efeito real precisa se manter em períodos diferentes. "
                    "Mesmo uma taxa um pouco maior de 11+ não torna a aposta lucrativa — veja o saldo."
                )

            if config.get("modo_orcamento"):
                st.caption(
                    f"Configuração: últimos {config.get('months')} meses · {config.get('apostas_mes')} apostas/mês, "
                    f"{config.get('per_contest')} por concurso · grupo candidato de {config.get('candidate_size')} "
                    f"dezenas · tendência recente de {config.get('recent_window')} concursos."
                )
            else:
                st.caption(
                    f"Configuração: {config.get('window', '—')} concursos · "
                    f"{config.get('bets', '—')} apostas por estratégia/concurso · "
                    f"grupo candidato de {config.get('candidate_size', '—')} dezenas · "
                    f"tendência recente de {config.get('recent_window', '—')} concursos."
                )

            st.markdown("### Resultado por estratégia")
            st.caption(
                "As colunas de 11 a 15 mostram quantas apostas tiveram exatamente aquele número de acertos. "
                f"**IC 95%** é a faixa onde a taxa real da estratégia provavelmente está. "
                f"**Resultado do teste** compara com a probabilidade teórica ({PROB_11_MAIS * 100:.2f}% de 11+) "
                f"usando correção para 9 comparações (|z| > {Z_BONFERRONI}). "
                f"Gasto considera R$ {PRECO_APOSTA:.2f} por aposta e prêmios fixos de 11, 12 e 13 acertos; "
                "14 e 15 são rateio e não entram no saldo."
            )
            colunas_ocultas = ["_ic_inf", "_ic_sup"]
            if not config.get("modo_orcamento"):
                # No estudo amplo os valores em reais não representam um gasto real; evita confusão.
                colunas_ocultas += ["Gasto (R$)", "Prêmios fixos (R$)", "Saldo sem 14/15 (R$)"]
            summary_view = summary.drop(columns=colunas_ocultas)
            st.dataframe(summary_view, hide_index=True, width="stretch")

            distribution = []
            for strategy_name in BACKTEST_STRATEGIES:
                subset = results[results["Estratégia"] == strategy_name]
                total = len(subset)
                if not total:
                    continue
                distribution.append({
                    "Estratégia": strategy_name,
                    "Faixa de acertos": "0 a 10",
                    "Apostas": int((subset["Acertos"] <= 10).sum()),
                })
                for hits in range(11, 16):
                    distribution.append({
                        "Estratégia": strategy_name,
                        "Faixa de acertos": str(hits),
                        "Apostas": int((subset["Acertos"] == hits).sum()),
                    })

            st.markdown("### Distribuição de acertos")
            dist_fig = px.bar(
                pd.DataFrame(distribution),
                x="Estratégia",
                y="Apostas",
                color="Faixa de acertos",
                barmode="stack",
                category_orders={"Faixa de acertos": ["0 a 10", "11", "12", "13", "14", "15"]},
                title="Quantidade de apostas por faixa de acertos",
            )
            dist_fig.update_layout(xaxis_title="Estratégia", yaxis_title="Quantidade de apostas")
            st.plotly_chart(dist_fig, width="stretch")

            st.markdown("### Taxa de apostas com 11 ou mais acertos")
            rate_data = summary.sort_values("Taxa 11+ (%)", ascending=False).copy()
            rate_data["erro_sup"] = rate_data["_ic_sup"] - rate_data["Taxa 11+ (%)"]
            rate_data["erro_inf"] = rate_data["Taxa 11+ (%)"] - rate_data["_ic_inf"]
            rate_fig = px.bar(
                rate_data,
                x="Estratégia",
                y="Taxa 11+ (%)",
                error_y="erro_sup",
                error_y_minus="erro_inf",
                color="Resultado do teste",
                color_discrete_map={
                    "Igual ao acaso": "#8A8A8A",
                    "Acima do acaso": "#16A36A",
                    "Abaixo do acaso": "#E09B35",
                },
                hover_data=["Apostas", "Apostas com 11+", "IC 95% (%)", "Média de acertos"],
                title="Taxa observada de 11+ acertos, com intervalo de 95%",
            )
            rate_fig.add_hline(
                y=PROB_11_MAIS * 100,
                line_dash="dash",
                line_color="#E05252",
                annotation_text=f"Teórico: {PROB_11_MAIS * 100:.2f}%".replace(".", ","),
                annotation_position="top left",
            )
            rate_fig.update_layout(legend_title="Teste estatístico")
            st.plotly_chart(rate_fig, width="stretch")
            st.caption(
                "Barras cujo intervalo cruza a linha vermelha não se distinguem do acaso. "
                f"Média teórica de acertos por aposta: {MEDIA_TEORICA:.0f}. "
                f"Taxa teórica de 12+: {PROB_12_MAIS * 100:.2f}%."
            )

            st.markdown("### Detalhamento das apostas simuladas")
            filter_strategy = st.selectbox(
                "Filtrar estratégia",
                ["Todas"] + BACKTEST_STRATEGIES,
                key="bt_filter_strategy",
            )
            filtered = results if filter_strategy == "Todas" else results[results["Estratégia"] == filter_strategy]
            st.dataframe(
                filtered.sort_values(["Concurso testado", "Estratégia", "Aposta"]),
                hide_index=True,
                width="stretch",
            )

            csv_bt = results.to_csv(index=False, sep=";", encoding="utf-8-sig")
            st.download_button(
                "⬇️ Baixar resultados do backtest (CSV)",
                csv_bt,
                "backtest_lotofacil.csv",
                "text/csv",
            )
            excel_bt = io.BytesIO()
            with pd.ExcelWriter(excel_bt, engine="openpyxl") as writer:
                summary_view.to_excel(writer, sheet_name="Resumo", index=False)
                results.to_excel(writer, sheet_name="Apostas simuladas", index=False)
            st.download_button(
                "📊 Baixar relatório do backtest (Excel)",
                excel_bt.getvalue(),
                "backtest_lotofacil.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )


with tab6:
    st.subheader("Histórico de resultados")
    min_conc = int(history["concurso"].min())
    max_conc = int(history["concurso"].max())
    selected = st.slider("Filtrar concursos", min_value=min_conc, max_value=max_conc,
                         value=(max(min_conc, max_conc-49), max_conc))
    view = history[(history["concurso"] >= selected[0]) & (history["concurso"] <= selected[1])].copy()
    view["Data"] = view["data"].dt.strftime("%d/%m/%Y")
    view = view.rename(columns={"concurso":"Concurso", "dezenas_txt":"Dezenas"})
    st.dataframe(view[["Concurso","Data","Dezenas"]], hide_index=True, width="stretch")
    st.download_button("⬇️ Exportar histórico filtrado CSV",
                       view[["Concurso","Data","Dezenas"]].to_csv(index=False, sep=";", encoding="utf-8-sig"),
                       "historico_lotofacil.csv", "text/csv")

st.divider()
st.caption("Painel independente para fins estatísticos e recreativos. Fonte dos resultados: Loterias CAIXA. Confira sempre os resultados e regras no site oficial.")
