# Painel Estatístico da Lotofácil

Painel Streamlit para análise do histórico da Lotofácil, com uma área dedicada aos concursos terminados em zero (10, 20, 30...).

## Funcionalidades

- Frequência histórica de cada dezena (01 a 25).
- Análise exclusiva dos concursos de final 0.
- Comparação entre frequência geral e frequência dos concursos final 0.
- Pares de dezenas mais recorrentes.
- Frequência nos últimos 20, 50, 100, 200 ou 500 concursos.
- Dezenas mais atrasadas.
- Gerador de apostas com nove perfis, filtro de padrões populares e de dezenas repetidas do último concurso.
- Conferidor: confere jogos de 15 a 20 dezenas em qualquer concurso e simula o desempenho nos últimos concursos, com gasto e prêmios em reais.
- Fechamentos: monta apostas dentro de um grupo de 16 a 19 dezenas com garantia verificada (ex.: 13 pontos se 14 das dezenas saírem).
- Comparador de estratégias com intervalo de confiança, teste contra a probabilidade teórica e saldo financeiro.
- Tabela de probabilidades e prêmios de uma aposta simples.
- Exportação de jogos e rankings em CSV e Excel.

## Orçamento mensal

Na barra lateral há o campo **Orçamento mensal** (padrão R$ 70,00 = 20 apostas simples). Ele limita:

- a quantidade de jogos do gerador;
- a simulação do Conferidor, que mostra quantos concursos por mês cabem no orçamento e o saldo mês a mês;
- os Fechamentos, que mostram quais garantias cabem no orçamento para o número de dezenas escolhido;
- o Comparador, que no modo padrão simula cada estratégia jogando só o que cabe por mês, com saldo mensal e acumulado.

O modo "Estudo amplo" do Comparador continua disponível para medir as estratégias com muitas apostas; nele os valores em reais ficam ocultos, porque não representam um gasto real.

## Atualização dos dados

O GitHub Actions executa diariamente às 07h15 (horário de Campo Grande, UTC-4). Ele tenta baixar a planilha histórica diretamente do serviço de Loterias da CAIXA. Se esse download estiver indisponível, usa como contingência um CSV público compilado a partir dos resultados da CAIXA, publicado pelo ValorFinal sob licença CC BY 4.0, com atribuição.

O histórico validado é salvo no arquivo dados/historico.csv. O painel lê esse arquivo versionado; se ainda não existir, utiliza as fontes de contingência.


## Estratégias do gerador

O gerador oferece oito perfis de seleção, além de uma referência totalmente aleatória:

1. **Quentes:** prioriza as dezenas mais frequentes no histórico completo.
2. **Frias:** prioriza as dezenas menos frequentes no histórico.
3. **Mista:** combina dezenas quentes, frias e intermediárias.
4. **Especial final 0:** usa somente o ranking dos concursos 10, 20, 30...
5. **Tendência recente:** considera os últimos 50, 100 ou 200 concursos.
6. **Mais atrasadas:** prioriza dezenas há mais concursos sem aparecer.
7. **Equilibrada:** aplica filtros amplos de paridade, faixa numérica e soma.
8. **Carteira diversificada:** reduz o peso de dezenas repetidas entre os jogos gerados, ampliando a cobertura da carteira.

Filtros opcionais:

- **Evitar padrões populares:** descarta jogos com sequências longas ou linhas/colunas inteiras do volante em nível raro nos sorteios reais (acima do percentil 99), com 13 ou mais dezenas do último resultado, ou iguais a um resultado já sorteado. Isso não muda a chance de acertar; reduz o risco de dividir o prêmio de 14 e 15 acertos com muitos apostadores.
- **Repetidas do último concurso:** limita quantas dezenas do último resultado cada jogo pode repetir (em média, 9 se repetem).

As opções quentes, frias, atrasadas e final 0 são formas de selecionar com base em estatísticas descritivas; elas não representam probabilidades futuras diferentes. Cada dezena tem probabilidade teórica de 60% de aparecer em um concurso e todas as combinações simples de 15 dezenas têm a mesma probabilidade.

## Backtest / Comparador de estratégias

A aba **Comparador de estratégias** executa uma simulação walk-forward sobre os últimos 100, 200, 500 ou 1.000 concursos. Para cada concurso avaliado, o gerador é recalculado usando apenas resultados anteriores ao concurso-alvo, evitando vazamento de informação.

O comparador mede:
- Quantidade de apostas com exatamente 11, 12, 13, 14 e 15 acertos.
- Taxas observadas de 11+ e 12+ acertos.
- Intervalo de confiança de 95% da taxa de 11+ (calculado por concurso, porque as apostas do mesmo concurso são correlacionadas).
- Teste contra a probabilidade teórica de 10,59% de 11+ acertos, com correção de Bonferroni para as 9 comparações.
- Gasto (R$ 3,50 por aposta), prêmios fixos (R$ 7, R$ 14 e R$ 35 para 11, 12 e 13 acertos) e saldo. Prêmios de 14 e 15 são por rateio e não entram no saldo.
- Média e máximo de acertos.
- Distribuição dos resultados por estratégia.
- Detalhamento por concurso e exportação em CSV/Excel.

São comparadas as oito estratégias estatísticas do gerador mais uma referência aleatória. Os resultados são retrospectivos, dependem da configuração e da aleatoriedade do gerador e não indicam maior probabilidade nos próximos concursos.

## Publicar no Streamlit Community Cloud

1. Acesse https://share.streamlit.io/
2. Entre com sua conta GitHub.
3. Clique em Create app.
4. Repositório: andersonsilvams-jpg/lotofacil-estatistica.
5. Branch: main.
6. Main file path: app.py.
7. Clique em Deploy.

## Executar localmente

    pip install -r requirements.txt
    streamlit run app.py

## Fontes e observação

Fonte primária dos resultados: serviço de Loterias da CAIXA. Fonte de contingência: ValorFinal, histórico aberto da Lotofácil (https://valorfinal.com.br/dados/loteria-lotofacil), licença CC BY 4.0. Confira os resultados no site oficial https://loterias.caixa.gov.br/Paginas/Lotofacil.aspx.

Os valores de aposta e prêmios fixos estão em `analise_utils.py` (`PRECO_APOSTA` e `PREMIOS_FIXOS`). Atualize-os se a CAIXA reajustar.

Frequências passadas descrevem apenas resultados históricos. Cada sorteio é independente e o painel não prevê resultados nem garante premiações.
