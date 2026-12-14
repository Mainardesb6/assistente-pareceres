# Como colocar no ar

A aplicação tem **duas cargas diferentes**, e tratá-las como uma só é a origem
de quase todo erro de implantação:

| | o que é | como roda |
| --- | --- | --- |
| **API de consulta** | processo longo, somente leitura | contêiner sempre ligado |
| **Indexação** | lote, segundos a minutos, escreve o índice | executada quando o corpus muda |

Dois volumes, de propósito. O **corpus** é entrada — as normas que você
escolheu, e o que precisa de backup. O **índice** é saída — reconstruível a
qualquer momento com `scripts/indexar.py`. Separá-los deixa claro o que é
insubstituível.

## O que já está pronto

```
Dockerfile                        imagem multi-stage, usuário não-root, healthcheck
docker/entrypoint.sh              api | indexar | avaliar
docker-compose.yml                 API + volumes de corpus e dados
fly.toml                           Fly.io, região gru, dois volumes
render.yaml                        Render (Blueprint, plano gratuito)
.github/workflows/ci.yml           lint, testes, pipeline e build da imagem
.github/workflows/deploy-fly.yml   deploy automático na main
```

## Local, em um comando

```bash
docker compose up -d --build        # http://localhost:8000
```

Com `PARECER_SEED_EXEMPLOS=1` (o padrão do compose), o corpus fictício é
copiado para o volume vazio e indexado na primeira subida, então o serviço
responde de imediato — exibindo o aviso de corpus de demonstração.

Para usar normas reais, monte a sua pasta no lugar do volume:

```yaml
    volumes:
      - ./minhas-normas:/corpus
      - dados:/dados
```

e reindexe: `docker compose run --rm indexar`.

## Fly.io

```bash
fly launch --no-deploy --copy-config
fly volumes create corpus --size 1 --region gru
fly volumes create dados --size 1 --region gru
fly deploy
fly open
```

Trocando para corpus real:

```bash
# copie as normas para o volume (uma vez)
fly sftp shell          # put arquivo.txt /corpus/arquivo.txt
fly ssh console -C "/usr/local/bin/entrypoint.sh indexar"
fly secrets set PARECER_SEED_EXEMPLOS=0
```

Deploys seguintes são automáticos: gere o token com
`fly tokens create deploy --name github-actions --expiry 8760h` e salve como
`FLY_API_TOKEN` em *Settings → Secrets and variables → Actions*.

## Render, em três cliques

Caminho mais curto que o Fly.io: *New → Blueprint*, conecta o repositório,
*Apply*. O `render.yaml` já está na raiz e o `Dockerfile` já existe, então não
há nada a configurar. Cada push na `main` redistribui sozinho — sem token e sem
workflow.

O arquivo vem com a configuração **gratuita**, e isso tem consequências que
valem saber antes de mandar o link para alguém:

| | Grátis | Starter (US$ 7/mês) |
| --- | --- | --- |
| Hiberna sem uso | sim, após 15 min sem tráfego | não |
| Primeira consulta depois | cerca de 1 min acordando | imediata |
| Disco persistente | não aceita | sim, US$ 0,25/GB ao mês |
| Arquivos gravados | somem a cada reinício | ficam no disco |

Serviço hibernado não consome as horas gratuitas do mês, então o link de
demonstração sai de graça mesmo. O incômodo é só o primeiro acesso depois de
horas parado: quem abrir espera o minuto de partida achando que travou.

A configuração gratuita **não usa disco de propósito**, e não por limitação:
o índice é reconstruído na carga a partir do corpus que vem no próprio
repositório, então não há o que persistir. Disco passa a importar quando entram normas reais, que você carrega uma vez e não
pode perder no reinício — e aí
já é caso de plano pago, que está comentado no fim do `render.yaml`.

## Dimensionamento

O índice é reconstruído na carga em vez de ser persistido como artefato
binário: para um corpus normativo — dezenas de milhares de dispositivos no
máximo — isso custa menos de um segundo e evita versionar um arquivo que
envelhece mal. 512 MB de memória bastam com folga.

Dois gatilhos para mudar isso: mais de uma instância da API (cada uma
reindexaria por conta própria) ou corpus acima de algumas centenas de milhares
de dispositivos. Nos dois casos o caminho é Postgres com `pgvector`, e só
`indice/indice.py` ganha um adaptador novo — o domínio não muda.

## Antes de expor publicamente

A API não tem autenticação, e isso é proposital: ela só lê o corpus que você
mesmo colocou e não escreve nada. O cuidado que importa é sobre quem lê:

- **Deixe claro o que a ferramenta é.** A interface precisa dizer que o
  resultado é subsídio técnico, que não é parecer jurídico e que não dispensa a
  leitura integral das normas. O rodapé e o relatório já trazem isso — não
  remova nenhum dos dois.
- **Não publique corpus que você não pode distribuir.** Leis e atos normativos
  não são protegidos por direito autoral no Brasil, mas documentos internos,
  pareceres e material de terceiros podem ser outra história.
- **O aviso de corpus fictício é automático** e some sozinho quando entram
  normas reais. Enquanto ele aparecer, ninguém vai confundir a demonstração com
  uma consulta de verdade.

## Checklist de primeira subida

- [ ] `curl /saude` retornando `"status": "ok"` com contagem de dispositivos > 0
- [ ] Uma consulta conhecida respondendo com confiança alta ou média
- [ ] Uma pergunta fora do corpus retornando abstenção
- [ ] `PARECER_SEED_EXEMPLOS=0` depois de carregar o corpus real
- [ ] Backup do volume de corpus (o de índice não precisa)
