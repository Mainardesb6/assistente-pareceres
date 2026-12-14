# Assistente de consulta normativa

Localiza os dispositivos aplicáveis a uma dúvida administrativa e responde
**apenas com o texto da norma**, filtrando o que não estava vigente na data-base
e **verificando cada citação contra o corpus indexado** antes de exibi-la.

**Hipótese que o projeto testa:** recuperação híbrida sobre corpus segmentado
por dispositivo, com validação posterior das citações, produz respostas
verificáveis e elimina a alucinação de citação — a falha mais perigosa deste
tipo de sistema, porque quem lê confere a referência, encontra o artigo, e a
aparência de rigor sobrevive ao erro.

**Resultado no corpus de demonstração.** O projeto é avaliado em dois conjuntos
de perguntas sobre o mesmo corpus. O primeiro foi escrito lendo as normas; o
segundo, em linguagem de quem tem a dúvida e não leu o texto legal. A diferença
entre os dois é o achado principal do trabalho.

| | perguntas | sobreposição de vocabulário com o alvo |
| --- | --- | --- |
| conjunto original | 22 + 2 negativas | **0,629** |
| conjunto parafraseado | 23 + 4 negativas | **0,092** |

| recall@10 | original | parafraseado | variação |
| --- | --- | --- | --- |
| lexical (BM25) | 0,955 | 0,446 | −0,509 |
| semântico (TF-IDF) | 0,955 | **0,489** | −0,465 |
| híbrido (RRF) | 0,955 | **0,489** | −0,465 |
| vetores de palavra | 0,691 | 0,283 | −0,408 |
| híbrido com vetores | 0,980 | 0,404 | −0,575 |

| validador de citações | taxa |
| --- | --- |
| aprova resposta corretamente fundamentada | 1,000 |
| bloqueia identificador inventado | 1,000 |
| bloqueia dispositivo real porém não recuperado | 1,000 |
| bloqueia trecho atribuído que o artigo não contém | 1,000 |

> **Subsídio técnico.** O sistema localiza e transcreve dispositivos. Não é
> parecer jurídico, não vincula ninguém e não dispensa a leitura integral das
> normas citadas. O corpus é escolhido por quem instala: nada é buscado na
> internet.

---

## Começando

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

python scripts/indexar.py                      # corpus/ -> dados/indice/
python scripts/perguntar.py "cabe repactuação quando sai uma CCT nova?"
python scripts/avaliar.py                      # experimento nos três braços
python scripts/comparar_conjuntos.py           # original x parafraseado
uvicorn parecer.api.main:app --reload --port 8000
```

Ou em contêiner:

```bash
docker compose up -d --build                   # http://localhost:8000
```

O repositório traz apenas um **corpus fictício** de demonstração, em
`corpus/exemplos/`. Para usar normas reais, coloque os arquivos em `corpus/` no
formato descrito em [`corpus/README.md`](corpus/README.md) e reindexe. Enquanto
o corpus indexado for inteiramente fictício, a interface exibe um aviso.

## Arquitetura

Hexagonal, igual ao padrão do projeto de estimativa de preços.

```
scripts/           CLI: indexar, perguntar, avaliar
  │
  ├── corpus/      carregadores + parser estrutural  ─┐
  │                                                   │  Norma
  ├── indice/      BM25, TF-IDF, fusão RRF, vigência ─┤  Dispositivo    dominio/
  │                                                   │  Passagem       (modelos
  ├── geracao/     extrativo | LLM + validador       ─┤  Resposta        e portas)
  │                                                   │
  ├── avaliacao/   conjunto dourado, métricas        ─┘
  └── api/         FastAPI + interface web

corpus/            normas de entrada (suas)
dados/indice/      índice gerado
```

Portas: `Recuperador`, `Gerador`, `ValidadorCitacoes`. Trocar TF-IDF por
embeddings, ou o gerador extrativo por um LLM, não toca o núcleo — é o que
permite comparar as alternativas em vez de defendê-las.

## As quatro decisões que definem o resultado

**1. A unidade de recuperação é o dispositivo, não um bloco de N tokens.** O
padrão em RAG é fatiar o texto a cada 512 tokens com sobreposição. Em norma
jurídica isso é destrutivo: corta o inciso ao meio, mistura o fim de um artigo
com o início do seguinte e perde a hierarquia sem a qual "II" não significa
nada. Texto normativo já vem segmentado pelo legislador; o parser respeita essa
segmentação e **anexa o caput ao texto indexado** — o inciso isolado é
ininteligível, mas a citação aponta o inciso exato.

**2. O filtro de vigência acontece na recuperação, nunca na geração.** Um
dispositivo revogado que chega ao gerador acaba citado. A data-base é
parâmetro da consulta: com `--data 2022-01-01` o sistema recupera o que valia
naquela data, inclusive o que foi revogado depois — que é o comportamento
correto para analisar fato pretérito.

**3. Validação depois da geração, sempre.** Toda citação sai como marcador
`[[cit:id]]` e é conferida contra o índice: o identificador existe, o
dispositivo estava entre os recuperados, e o trecho entre « » é de fato dele.
Citação reprovada **bloqueia a resposta inteira**. O ponto é que isso não
depende de o gerador se comportar bem — o teste
`test_resposta_com_citacao_invalida_e_bloqueada` injeta um gerador mentiroso de
propósito e verifica que a resposta é barrada.

**4. Abstenção exige dois sinais independentes.** O cosseno sozinho não separa
pergunta dentro e fora do corpus: "alíquota do ISS na nota fiscal" pontuou
**0,248** contra 0,151 de uma pergunta legítima, só por compartilhar palavras
genéricas como "serviço" e "fiscal". A cobertura de termos ponderada por IDF
também não separa sozinha. A **média geométrica das duas** separa, com margem
estreita (0,291 contra 0,233) — e exigir os dois sinais é o que torna isso
defensável: o vocabulário distintivo tem de existir no corpus **e** algum
dispositivo tem de estar semanticamente próximo.

## O que a medição refutou

**Primeiro resultado: o benchmark estava medindo o redator, não o método.** O
conjunto original foi escrito por mim lendo as normas, e 62,9% do vocabulário
de cada pergunta já estava no dispositivo que a responde. Com esse vazamento,
BM25 aparecia na frente (recall@1 de 0,532 contra 0,439) — e a conclusão
"busca lexical basta" era um artefato.

**Segundo: sem o vazamento, o desempenho desaba.** No conjunto parafraseado, a
sobreposição cai para 9,2% e o recall@10 vai de 0,955 para **0,489**. Os
números otimistas da primeira avaliação não diziam nada sobre o uso real. A
vantagem do BM25 some junto: o braço semântico passa a empatar ou ganhar
(recall@5 0,383 contra 0,339; recall@10 0,489 contra 0,446), o que confirma
que o TF-IDF estava sendo penalizado pelo viés, não por ser pior.

**Terceiro, e mais grave: a abstenção não sobrevive à linguagem natural.** O
limiar de 0,25 foi calibrado no conjunto original, onde separava perfeitamente
(margem de 0,058). No parafraseado as distribuições se sobrepõem — perguntas
válidas têm mediana de relevância 0,195, e a pergunta inválida mais forte
chega a 0,207. **Nenhum limiar separa as duas:**

| limiar | abstém em pergunta válida (erro) | abstém em pergunta inválida (acerto) |
| --- | --- | --- |
| 0,12 | 4 / 23 | 0 / 4 |
| 0,18 | 9 / 23 | 3 / 4 |
| **0,25 (padrão)** | **17 / 23** | **4 / 4** |
| 0,30 | 22 / 23 | 4 / 4 |

O padrão continua em 0,25 por uma escolha de domínio, não por desempenho:
responder sem fundamento é pior do que calar, então o sistema erra para o lado
seguro. Mas calar em 74% das perguntas legítimas é inútil na prática, e isso
está dito aqui em vez de escondido atrás da primeira tabela.

**Quarto: representação mais densa, sozinha, não resolve.** A hipótese seguinte
era que o gargalo fosse o braço semântico — TF-IDF casa palavra radicalizada,
não sentido, e "segurar o dinheiro da nota" não alcança "retenção do pagamento
da fatura" por via lexical nenhuma. Testei com vetores de palavra
pré-treinados (spaCy `pt_core_news_md`, 300 dimensões, agregados por média
ponderada por IDF), que trazem semântica de fora do corpus.

**Recuperaram pior que o TF-IDF em quase tudo**: recall@10 de 0,283 contra
0,489 no conjunto parafraseado, e nDCG@10 de 0,208 contra 0,309. A única
vantagem apareceu na fusão com BM25, que teve o melhor recall@1 do
parafraseado (0,183 contra 0,139 dos demais) — acerta o primeiro lugar um
pouco mais, perde no resto.

A conclusão é mais específica do que a hipótese anterior: **não é "qualquer
representação mais densa ajuda"**. Média de vetores de palavra perde ordem,
negação e composição — e no vocabulário administrativo, onde quase tudo fala de
contrato, prazo e pagamento, as frases ficam todas parecidas entre si. O que
falta é um modelo de **sentença**, com contexto.

**O experimento que decide ainda está em aberto.** O `RecuperadorEmbeddings`
(sentence-transformers) já existe atrás da mesma porta; falta rodá-lo, o que
exige baixar o modelo. Até lá, o sistema está demonstrado para consulta com
termos próximos aos da norma, e **não** para pergunta livre.

Reproduza com `python scripts/comparar_conjuntos.py`, ou
`--com-vetores` para incluir os braços vetoriais. Sete testes em
`tests/test_avaliacao.py` travam esses achados, incluindo um que falha
deliberadamente no dia em que a abstenção for corrigida — para que a correção
seja notada em vez de o problema sumir em silêncio.

## Avaliação

`scripts/avaliar.py` roda os três braços sobre o mesmo conjunto dourado e mede
também o que nenhum deles resolve sozinho:

- **recuperação**: recall@k, acerto@k, MRR, nDCG@10, precisão@5. Recall pesa
  mais que precisão aqui: quem redige descarta rápido um dispositivo
  irrelevante na lista, mas não adivinha o que ficou de fora.
- **abstenção**: falsas abstenções, abstenções corretas e a margem de separação
  entre a pergunta válida mais fraca e a inválida mais forte. Sem perguntas
  negativas mede-se metade do problema — um sistema que sempre responde pontua
  bem em recall e é inútil.
- **validador**: para cada pergunta são montadas uma resposta fundamentada e
  três sabotadas de propósito (id inventado, dispositivo não recuperado, trecho
  falso). O validador precisa aprovar a primeira e reprovar as três.

**A métrica de sobreposição lexical é parte do resultado, não um detalhe.** Ela
mede quanto do vocabulário da pergunta já está no dispositivo-alvo. Sem esse
número ao lado, comparar BM25 com busca semântica diz mais sobre quem escreveu
as perguntas do que sobre os métodos — foi exatamente o que aconteceu na
primeira rodada.

Limitações a declarar na defesa: os conjuntos somam 45 perguntas respondíveis e
6 negativas, o corpus é fictício e pequeno, e as paráfrases também foram
escritas por mim, conhecendo as respostas — é outro viés, menor, mas presente.
O que os números sustentam é que o arcabouço de medição existe e que ele foi
capaz de derrubar a própria conclusão anterior. Não sustentam afirmação de
desempenho em corpus real.

## Geração

O padrão é **extrativo**: a resposta é montada com o texto dos próprios
dispositivos. Roda offline, sem chave de API, é fundamentado por construção e
não alucina citação — o que isola a variável na hora de avaliar o validador.
A limitação é real: não sintetiza nem concilia dispositivos de normas
diferentes, apenas apresenta o que encontrou.

Para síntese há o adaptador de LLM (`PARECER_GERADOR=llm` e
`ANTHROPIC_API_KEY`), que atende à mesma porta. O prompt impõe citação por
marcador, transcrição literal e abstenção — e **nenhuma das três é confiada ao
modelo**: todas passam pelo validador depois. Confiar na instrução é o erro
clássico de RAG jurídico; a instrução reduz a frequência do problema, o
validador é que o elimina.

## Colocando no ar

```bash
docker compose up -d --build          # http://localhost:8000
```

Dois volumes, de propósito: o **corpus** é entrada e precisa de backup; o
**índice** é saída e se reconstrói sozinho. Configurações prontas para Fly.io
(`fly.toml`) e Render (`deploy/`), com CI e deploy automático em
`.github/workflows/`.

O guia completo está em [`docs/implantacao.md`](docs/implantacao.md).

## Desenvolvimento

```bash
make test     # pytest com cobertura
make lint     # ruff + mypy
make limpar   # zera o índice
```

83 testes, 91% de cobertura. Tudo roda offline; os dois testes dos braços
vetoriais são pulados automaticamente quando o extra `vetores` não está
instalado.

Para habilitar os braços vetoriais:

```bash
pip install -e ".[vetores]"
pip install https://github.com/explosion/spacy-models/releases/download/pt_core_news_md-3.8.0/pt_core_news_md-3.8.0-py3-none-any.whl
python scripts/comparar_conjuntos.py --com-vetores
```

## Próximos passos

- [x] Conjunto parafraseado — feito, e derrubou a conclusão anterior
- [x] Vetores de palavra pré-treinados — feito, e **pioraram**: o problema não
      é densidade de representação
- [ ] `RecuperadorEmbeddings` (sentence-transformers) nas duas avaliações: é o
      único braço que ainda pode confirmar ou enterrar a hipótese semântica
- [ ] Repensar o sinal de abstenção: relevância agregada não separa em
      linguagem natural. Alternativas a testar — concordância entre os dois
      recuperadores, dispersão dos escores do top-k, e um classificador
      treinado sobre perguntas negativas
- [ ] Reranking por cross-encoder sobre os 50 primeiros
- [ ] Corpus real, com amostra de 100 pares validada manualmente
- [ ] Persistir em Postgres + pgvector quando passar de algumas dezenas de
      milhares de dispositivos

## Licença

Defina antes de publicar. Textos de leis e atos normativos não são protegidos
por direito autoral no Brasil; o código é seu.
