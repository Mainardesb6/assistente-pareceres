# Registro de decisões técnicas

Formato enxuto de ADR: contexto, decisão, consequência. Rascunho do capítulo de
metodologia.

## 1. Segmentação por dispositivo, não por janela de tokens

**Contexto.** O padrão em RAG é fatiar o texto a cada N tokens com
sobreposição. Norma jurídica já vem segmentada pelo legislador.

**Decisão.** Parser estrutural que reconhece artigo, parágrafo, inciso e
alínea, emite cada um como unidade e anexa ao texto indexado o caput que o
rege.

**Consequência.** A citação passa a apontar o dispositivo exato e o trecho
isolado continua inteligível. O custo é um parser com formato próprio de
entrada e sensível à formatação do arquivo — daí a bateria de 20 testes só
sobre ele, incluindo ordem de leitura, herança de rótulo e continuação de
linha.

## 2. Vigência filtrada na recuperação

**Contexto.** Dispositivo revogado recuperado como vigente é erro grave em
parecer, e corrigir depois não adianta: se chega ao gerador, acaba citado.

**Decisão.** `vigente_em(data)` no domínio, filtro aplicado dentro da busca,
com margem maior de candidatos antes do corte em top-k. Revogação com data
conhecida preserva a vigência anterior.

**Consequência.** Consulta com data-base antiga analisa fato pretérito
corretamente. O corpus precisa anotar as revogações — o parser reconhece
`(Revogado)` e `[[revogado em AAAA-MM-DD]]`.

## 3. Citação por marcador, validada depois da geração

**Contexto.** Instrução de prompt reduz a alucinação de citação, não a elimina.

**Decisão.** Toda citação sai como `[[cit:id]]`; o validador confere existência,
presença entre os recuperados e fidelidade do trecho transcrito. Reprovação
bloqueia a resposta.

**Consequência.** A garantia deixa de depender do modelo. O teste com gerador
mentiroso é o que sustenta a afirmação. Custo: o gerador precisa cooperar com o
formato, e citação escrita em prosa é rejeitada mesmo quando correta — decisão
deliberada, porque prosa não é rastreável até a fonte.

## 4. Remissões internas não contam como citação livre

**Contexto.** A primeira versão do validador reprovava respostas corretas: o
texto transcrito da norma contém "observado o disposto no § 3º do art. 11", e o
detector de citação em prosa disparava.

**Decisão.** Excluir da varredura o conteúdo entre « », que é texto normativo
já atribuído a um dispositivo verificado.

**Consequência.** Some o falso positivo sem abrir brecha: citação de memória
fora de transcrição continua reprovada. Achado registrado porque é o tipo de
erro que só aparece rodando contra corpus real.

## 5. Abstenção por dois sinais independentes — e o limite dela

**Contexto.** Cosseno sozinho não separa pergunta fora do corpus (0,248 de uma
pergunta tributária contra 0,151 de uma legítima). Cobertura de termos sozinha
também não (0,309 contra 0,293).

**Decisão.** Média geométrica entre cobertura ponderada por IDF e cosseno do
topo, com limiar em 0,25.

**Consequência, revista.** No conjunto original a separação era perfeita, com
margem de 0,058. **No conjunto parafraseado não há separação alguma**: as
perguntas válidas têm mediana de relevância 0,195 e a inválida mais forte
chega a 0,207. Nenhum limiar separa — a 0,25 o sistema abstém em 17 de 23
perguntas legítimas; a 0,12 deixa passar todas as inválidas.

O limiar fica em 0,25 por escolha de domínio: responder sem fundamento é pior
do que calar. Mas isso é escolher o erro menos grave, não resolver o problema,
e o README diz isso com todas as letras. O sinal precisa ser repensado —
concordância entre recuperadores, dispersão do top-k, ou um classificador
treinado com negativos de verdade.

## 5b. Um teste que trava uma limitação conhecida

**Contexto.** A falha de abstenção é fácil de esquecer: ela não quebra nada,
só degrada a utilidade.

**Decisão.** `test_abstencao_ainda_nao_separa_em_pergunta_natural` afirma que a
margem de separação é menor ou igual a zero.

**Consequência.** O teste **falha no dia em que o problema for corrigido** — de
propósito. A correção passa a exigir uma atualização consciente do teste e da
documentação, em vez de o problema desaparecer em silêncio junto com o registro
de que ele existiu.

## 6. Hipótese do híbrido refutada — e a refutação, refutada

**Contexto.** Na primeira avaliação, BM25 sozinho superou o híbrido em
recall@1, MRR e nDCG. A conclusão aparente era "busca lexical basta".

**Decisão inicial.** Manter o híbrido como padrão, declarar o resultado
contrário no README, tornar o braço configurável e escrever um conjunto
parafraseado antes de decidir.

**O que o conjunto parafraseado mostrou.** O resultado anterior era artefato do
benchmark. A sobreposição de vocabulário entre pergunta e dispositivo-alvo era
de 0,629 no conjunto original e é de 0,092 no parafraseado. Sem o vazamento, a
vantagem do BM25 desaparece: o braço semântico empata ou ganha em todas as
métricas de recall.

**Consequência.** Duas lições, e a segunda vale mais que a primeira. Primeira:
o híbrido continua sendo o padrão, agora com evidência. Segunda: **uma medição
pode estar inteiramente correta e mesmo assim responder à pergunta errada.**
Os números da primeira rodada não tinham erro de cálculo; o problema era o
conjunto. Por isso a sobreposição lexical passou a ser reportada ao lado de
toda métrica de recuperação.

## 7b. Desempenho real é muito pior do que a primeira avaliação sugeria

**Contexto.** recall@10 de 0,955 no conjunto original; 0,489 no parafraseado.

**Decisão.** Reportar os dois números lado a lado, com o parafraseado como o
que descreve o uso real, e não escolher o mais favorável.

**Consequência.** O trabalho afirma menos do que poderia, e o que afirma se
sustenta. O gargalo fica identificado — TF-IDF é proxy fraco de semântica — e
o próximo experimento, definido: trocar pelo adaptador de embeddings, que já
existe atrás da mesma porta, e repetir as duas avaliações.

## 7. Gerador extrativo como padrão

**Contexto.** Depender de chave de API tornaria a avaliação não reproduzível e
a suíte de testes não determinística.

**Decisão.** Gerador extrativo offline como padrão; LLM como adaptador
opcional atrás da mesma porta.

**Consequência.** O projeto roda inteiro sem rede, e qualquer ganho do LLM
passa a ser medido contra um piso explícito. A limitação — não sintetiza entre
normas diferentes — fica declarada em vez de disfarçada.

## 8. Empate de fusão resolvido por identificador

**Contexto.** Dois documentos com o mesmo escore RRF saíam em ordem dependente
da iteração de um `set`: a mesma consulta devolvia ordens diferentes entre
execuções.

**Decisão.** Desempate determinístico pelo identificador.

**Consequência.** Avaliação reproduzível. Encontrado por um teste que rodava a
mesma fusão cinco vezes e comparava a ordem.

## 9. Vetores de palavra pré-treinados: hipótese testada e descartada

**Contexto.** Depois que o conjunto parafraseado mostrou o desempenho real, a
hipótese natural era que o gargalo fosse a representação semântica: TF-IDF casa
palavra, não sentido.

**Decisão.** Implementar um terceiro recuperador com vetores de palavra do
spaCy (`pt_core_news_md`, 300 dimensões), agregados por média ponderada por
IDF, atrás da mesma porta `Recuperador`, e medir nos dois conjuntos.

**Consequência.** Recuperou **pior** que o TF-IDF: recall@10 de 0,283 contra
0,489 no parafraseado. A única vantagem foi na fusão com BM25, no recall@1.

A ponderação por IDF foi incluída desde o início porque a média simples é
dominada por palavras comuns — e, mesmo assim, não bastou. A explicação é a
agregação: média de vetores perde ordem, negação e composição, e em um corpus
onde quase tudo fala de contrato, prazo e pagamento, todas as frases ficam
parecidas entre si. Medido diretamente, "retenção do pagamento da fatura"
ficou **mais** próximo de "alíquota do imposto sobre serviços" (0,665) do que
do seu próprio sinônimo "segurar o dinheiro da nota" (0,529).

A hipótese fica mais estreita, que é o ganho real: não é densidade de
representação que falta, é composição. Só um modelo de sentença pode confirmar
ou enterrar a hipótese semântica — e esse braço continua em aberto.

**Nota de método.** O braço ficou no repositório, configurável e coberto por
teste, em vez de ser apagado por ter dado resultado ruim. Experimento
descartado sem registro é experimento que alguém vai repetir.
