/* Interface do assistente de consulta normativa.
 *
 * Sem framework e sem build: servida pela própria API, então não há CORS nem
 * etapa de compilação, e o contêiner continua sendo um só.
 */
"use strict";

const SELOS = {
  alta: "Confiança alta",
  media: "Confiança média",
  baixa: "Confiança baixa",
  abstencao: "Sem fundamento no corpus",
};

const form = document.getElementById("busca");
const campoPergunta = document.getElementById("pergunta");
const campoData = document.getElementById("data");
const campoK = document.getElementById("k");
const botao = document.getElementById("enviar");
const painel = document.getElementById("resultado");

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    campoPergunta.value = chip.textContent.trim();
    form.requestSubmit();
  });
}

function elemento(tag, classe, texto) {
  const no = document.createElement(tag);
  if (classe) no.className = classe;
  if (texto !== undefined) no.textContent = texto;
  return no;
}

function data(iso) {
  if (!iso) return "—";
  const [ano, mes, dia] = String(iso).slice(0, 10).split("-");
  return `${dia}/${mes}/${ano}`;
}

/* A resposta chega com a citação já renderizada em texto. Montamos o nó com
   textContent (nunca innerHTML) e só então destacamos os trechos entre « »:
   o conteúdo vem do corpus, mas tratá-lo como markup seria abrir a porta para
   um arquivo de norma com HTML dentro. */
function corpoDaResposta(texto, passagens) {
  const caixa = elemento("div", "resposta-texto");
  /* Da citação mais longa para a mais curta: "art. 11, § 2º" contém
     "art. 11", e casar a curta primeiro deixaria o resto fora do destaque. */
  const citacoes = [...new Set(passagens.map((p) => `${p.norma_rotulo}, ${p.caminho}`))]
    .sort((a, b) => b.length - a.length);

  for (const linha of texto.split("\n")) {
    const paragrafo = document.createElement("div");
    let resto = linha;

    for (const citacao of citacoes) {
      const posicao = resto.indexOf(citacao);
      if (posicao === -1) continue;
      paragrafo.append(document.createTextNode(resto.slice(0, posicao)));
      paragrafo.append(elemento("span", "cit", citacao));
      resto = resto.slice(posicao + citacao.length);
    }

    const aspas = resto.match(/«([^»]*)»/);
    if (aspas) {
      const posicao = resto.indexOf(aspas[0]);
      paragrafo.append(document.createTextNode(resto.slice(0, posicao)));
      paragrafo.append(elemento("span", "trecho", aspas[0]));
      resto = resto.slice(posicao + aspas[0].length);
    }

    paragrafo.append(document.createTextNode(resto));
    caixa.append(paragrafo);
  }
  return caixa;
}

function painelVerificacao(citacoes) {
  const verificadas = citacoes.filter((c) => c.verificada).length;
  const reprovadas = citacoes.filter((c) => !c.verificada);

  const caixa = elemento("div", "verificacao");
  const ok = elemento("span");
  ok.append(elemento("strong", null, String(verificadas)));
  ok.append(document.createTextNode(" citação(ões) conferida(s) contra o corpus"));
  caixa.append(ok);

  if (reprovadas.length > 0) {
    const falha = elemento("span", "falha");
    falha.append(elemento("strong", null, String(reprovadas.length)));
    falha.append(document.createTextNode(" reprovada(s): " + reprovadas
      .map((c) => `${c.id_dispositivo || c.texto_citado} — ${c.motivo}`)
      .join(" · ")));
    caixa.append(falha);
  }
  return caixa;
}

function cartaoDispositivos(passagens) {
  const cartao = elemento("div", "cartao");
  cartao.append(elemento("h2", null, `Dispositivos recuperados (${passagens.length})`));
  cartao.append(
    elemento(
      "p",
      "rotulo-cluster",
      "Texto integral, para conferência direta. A citação só vale depois de " +
        "lida na fonte oficial."
    )
  );

  for (const passagem of passagens) {
    const bloco = elemento("div", "dispositivo");
    const topo = elemento("header");
    topo.append(elemento("h3", null, `${passagem.norma_rotulo}, ${passagem.caminho}`));
    topo.append(elemento("span", "escore", `relevância ${passagem.escore.toFixed(2)}`));
    if (passagem.revogado) topo.append(elemento("span", "revogado", "revogado"));
    bloco.append(topo);
    bloco.append(elemento("p", null, passagem.texto));
    bloco.append(elemento("div", "ident", passagem.id_dispositivo));
    cartao.append(bloco);
  }
  return cartao;
}

function achatar(resposta) {
  return resposta.passagens.map((p) => ({
    id_dispositivo: p.dispositivo.id_dispositivo,
    caminho: p.dispositivo.caminho,
    texto: p.dispositivo.texto,
    revogado: p.dispositivo.revogado,
    norma_rotulo: rotuloDaNorma(p.norma),
    escore: p.escore,
  }));
}

function rotuloDaNorma(norma) {
  const nomes = {
    lei: "Lei",
    decreto: "Decreto",
    resolucao: "Resolução",
    instrucao_normativa: "Instrução Normativa",
    portaria: "Portaria",
    acordao: "Acórdão",
    orientacao: "Orientação",
    outro: "Ato",
  };
  return `${nomes[norma.tipo] || "Ato"} nº ${norma.numero}/${norma.ano}`;
}

function enderecoRelatorio(parametros) {
  const consulta = new URLSearchParams(parametros);
  consulta.delete("k");
  consulta.set("download", "1");
  return `/consulta/relatorio?${consulta.toString()}`;
}

function desenhar(resposta, parametros) {
  painel.replaceChildren();
  const passagens = achatar(resposta);

  const cartao = elemento("div", "cartao");
  const titulo = elemento("h2");
  titulo.append(document.createTextNode(resposta.pergunta + " "));
  titulo.append(
    elemento("span", `selo selo-${resposta.confianca}`, SELOS[resposta.confianca])
  );
  cartao.append(titulo);
  cartao.append(
    elemento(
      "p",
      "rotulo-cluster",
      `Vigência apurada em ${data(resposta.data_referencia)} · geração: ${resposta.gerador}`
    )
  );

  cartao.append(corpoDaResposta(resposta.texto, passagens));
  if (resposta.citacoes.length > 0) cartao.append(painelVerificacao(resposta.citacoes));

  if (resposta.alertas.length > 0) {
    const alertas = elemento("div", "alertas");
    alertas.append(elemento("h3", null, "Ressalvas"));
    const lista = elemento("ul");
    for (const alerta of resposta.alertas) lista.append(elemento("li", null, alerta));
    alertas.append(lista);
    cartao.append(alertas);
  }

  const acoes = elemento("div", "acoes");
  const baixar = elemento("a", null, "Baixar relatório (.md)");
  baixar.href = enderecoRelatorio(parametros);
  acoes.append(baixar);
  cartao.append(acoes);

  painel.append(cartao);
  if (passagens.length > 0) painel.append(cartaoDispositivos(passagens));
}

function erro(mensagem) {
  painel.replaceChildren();
  const cartao = elemento("div", "cartao");
  cartao.append(elemento("h2", null, "Não foi possível consultar"));
  cartao.append(elemento("p", "vazio", mensagem));
  painel.append(cartao);
}

form.addEventListener("submit", async (evento) => {
  evento.preventDefault();

  const pergunta = campoPergunta.value.trim();
  if (pergunta.length < 8) {
    erro("Escreva a dúvida com pelo menos 8 caracteres.");
    return;
  }

  const parametros = { pergunta, k: campoK.value };
  if (campoData.value) parametros.data_referencia = campoData.value;

  botao.disabled = true;
  painel.setAttribute("aria-busy", "true");
  painel.replaceChildren(elemento("p", "vazio", "Consultando o corpus normativo…"));

  try {
    const resposta = await fetch(`/consulta?${new URLSearchParams(parametros)}`);
    if (resposta.status === 503) {
      erro("O corpus ainda não foi indexado neste servidor. Rode a indexação primeiro.");
      return;
    }
    if (!resposta.ok) {
      const corpo = await resposta.json().catch(() => ({}));
      erro(corpo.detail ? JSON.stringify(corpo.detail) : `Erro ${resposta.status}.`);
      return;
    }
    desenhar(await resposta.json(), parametros);
  } catch (falha) {
    erro(`Falha de rede: ${falha.message}`);
  } finally {
    botao.disabled = false;
    painel.setAttribute("aria-busy", "false");
  }
});

fetch("/saude")
  .then((r) => (r.ok ? r.json() : null))
  .then((saude) => {
    if (saude && saude.corpus_ficticio) {
      document.getElementById("aviso-demo").hidden = false;
    }
  })
  .catch(() => {});

const inicial = new URLSearchParams(location.search);
if (inicial.get("pergunta")) {
  campoPergunta.value = inicial.get("pergunta");
  if (inicial.get("data_referencia")) campoData.value = inicial.get("data_referencia");
  form.requestSubmit();
}
