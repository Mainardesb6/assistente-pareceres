# Corpus

Deposite aqui os arquivos das normas, em `.txt`, `.md` ou `.pdf`. A indexação
varre este diretório recursivamente. **Nada neste projeto busca norma na
internet**: o corpus é escolhido e colocado por você.

## Formato

Cabeçalho de metadados entre linhas de três hífens, seguido do texto da norma
como ele é publicado:

```
---
id: lei-14133-2021
tipo: lei
numero: 14.133
ano: 2021
esfera: federal
ementa: Lei de Licitações e Contratos Administrativos.
situacao: vigente
data_publicacao: 2021-04-01
---
Art. 1º Esta Lei estabelece normas gerais de licitação e contratação...
```

`tipo` aceita `lei`, `decreto`, `resolucao`, `instrucao_normativa`, `portaria`,
`acordao`, `orientacao` e `outro`. `situacao` aceita `vigente`, `revogada` e
`alterada`.

## Dispositivos revogados

O parser reconhece `(Revogado)` no texto e marca o dispositivo como fora de
vigência. Quando a data for conhecida, anote-a — assim uma consulta com
data-base anterior ainda o recupera, que é o comportamento correto para
analisar fato pretérito:

```
III - (Revogado) [[revogado em 2023-06-30]]
```

## O que vem no repositório

Apenas `exemplos/`, com normas **fictícias**, inventadas para exercitar o
pipeline. Elas usam a estrutura e o vocabulário de contratação pública, mas não
reproduzem nenhuma norma real e não têm valor jurídico algum. Quando o corpus
indexado é inteiramente fictício, a interface exibe um aviso — remova os
exemplos ao colocar normas de verdade.
