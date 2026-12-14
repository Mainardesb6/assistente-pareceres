"""Experimento comparativo entre os bracos de recuperacao.

Tres configuracoes, mesma pipeline, mesmo conjunto dourado:

* ``lexical``   - so BM25;
* ``semantico`` - so TF-IDF com cosseno;
* ``hibrido``   - fusao reciproca dos dois.

A hipotese do trabalho e que o hibrido supera cada braco isolado. O experimento
confirma ou refuta - e mede tambem o que nenhum dos tres resolve sozinho: a
abstencao diante de pergunta fora do corpus, e a validacao das citacoes.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from parecer.avaliacao import metricas
from parecer.avaliacao.conjunto import ConjuntoDourado, ItemDourado
from parecer.geracao.extrativo import relevancia
from parecer.geracao.validador import Validador, reprovadas
from parecer.indice.hibrido import fundir_rrf, normalizar_escores
from parecer.indice.indice import Indice

log = logging.getLogger(__name__)

BRACOS = ("lexical", "semantico", "hibrido")
# Bracos que exigem o recuperador de vetores pre-treinados (extra "vetores").
BRACOS_VETORIAIS = ("vetores", "hibrido_vetores")


@dataclass
class ResultadoBraco:
    braco: str
    por_pergunta: list[dict[str, float]] = field(default_factory=list)

    def agregado(self) -> dict[str, float]:
        if not self.por_pergunta:
            return {}
        chaves = self.por_pergunta[0].keys()
        return {
            chave: metricas.media([linha[chave] for linha in self.por_pergunta])
            for chave in chaves
        }


@dataclass
class ResultadoExperimento:
    bracos: dict[str, ResultadoBraco]
    abstencao: dict[str, float]
    citacoes: dict[str, float]
    n_perguntas: int
    n_negativos: int
    sobreposicao: dict[str, float] = field(default_factory=dict)

    def tabela(self) -> str:
        nomes = list(self.bracos)
        cabecalho = (
            f"{'braço':<18}{'recall@1':>10}{'recall@5':>10}{'recall@10':>11}"
            f"{'MRR':>8}{'nDCG@10':>10}{'acerto@5':>10}"
        )
        linhas = [cabecalho, "-" * len(cabecalho)]
        for nome in nomes:
            a = self.bracos[nome].agregado()
            linhas.append(
                f"{nome:<18}{a['recall@1']:>10.3f}{a['recall@5']:>10.3f}"
                f"{a['recall@10']:>11.3f}{a['mrr']:>8.3f}{a['ndcg@10']:>10.3f}"
                f"{a['acerto@5']:>10.3f}"
            )
        return "\n".join(linhas)


def _recuperar(indice: Indice, braco: str, pergunta: str, k: int) -> list[str]:
    if braco == "lexical":
        return [i for i, _ in indice.lexical.buscar(pergunta, k)]
    if braco == "semantico":
        return [i for i, _ in indice.semantico.buscar(pergunta, k)]
    if braco == "vetores":
        if indice.vetorial is None:
            return []
        return [i for i, _ in indice.vetorial.buscar(pergunta, k)]  # type: ignore[attr-defined]

    lexical = indice.lexical.buscar(pergunta, k)
    if braco == "hibrido_vetores":
        if indice.vetorial is None:
            return []
        outro = indice.vetorial.buscar(pergunta, k)  # type: ignore[attr-defined]
    else:
        outro = indice.semantico.buscar(pergunta, k)

    fundidos = normalizar_escores(fundir_rrf(lexical, outro, k_rrf=indice.k_rrf))
    return [r.id_documento for r in fundidos[:k]]


def _avaliar_abstencao(
    indice: Indice, conjunto: ConjuntoDourado, limiar: float
) -> dict[str, float]:
    """Mede os dois erros: responder o que nao deveria e calar o que deveria."""
    def _relevancia(item: ItemDourado) -> float:
        passagens = indice.buscar(item.pergunta, top_k=1)
        return relevancia(indice.lexical.cobertura(item.pergunta), passagens)

    validos = [_relevancia(i) for i in conjunto.respondiveis]
    negativos = [_relevancia(i) for i in conjunto.negativos]

    falsas_abstencoes = sum(1 for v in validos if v < limiar)
    abstencoes_corretas = sum(1 for v in negativos if v < limiar)

    margem = (min(validos) - max(negativos)) if validos and negativos else float("nan")
    return {
        "limiar": limiar,
        "falsas_abstencoes": float(falsas_abstencoes),
        "taxa_falsa_abstencao": falsas_abstencoes / len(validos) if validos else float("nan"),
        "abstencoes_corretas": float(abstencoes_corretas),
        "taxa_abstencao_correta": (
            abstencoes_corretas / len(negativos) if negativos else float("nan")
        ),
        "margem_separacao": margem,
        "relevancia_minima_valida": min(validos) if validos else float("nan"),
        "relevancia_maxima_invalida": max(negativos) if negativos else float("nan"),
    }


def _avaliar_citacoes(indice: Indice, conjunto: ConjuntoDourado, k: int) -> dict[str, float]:
    """Mede o validador contra respostas adulteradas de proposito.

    Para cada pergunta sao montadas uma resposta fundamentada e tres sabotadas:
    identificador inventado, dispositivo real porem nao recuperado, e trecho
    atribuido a um dispositivo que nao o contem. O validador precisa aprovar a
    primeira e reprovar as outras tres.
    """
    validador = Validador(indice.dispositivos)
    todos = list(indice.dispositivos)
    aprovou_boa = reprovou_inventada = reprovou_nao_recuperada = reprovou_trecho = 0
    total = 0

    for item in conjunto.respondiveis:
        passagens = indice.buscar(item.pergunta, top_k=k)
        if not passagens:
            continue
        total += 1
        alvo = passagens[0].dispositivo

        boa = f"[[cit:{alvo.id_dispositivo}]]: «{alvo.texto}»"
        if not reprovadas(validador.validar(boa, passagens)):
            aprovou_boa += 1

        inventada = "[[cit:norma-inexistente-0000:art_1]]: fundamento inventado."
        if reprovadas(validador.validar(inventada, passagens)):
            reprovou_inventada += 1

        recuperados = {p.dispositivo.id_dispositivo for p in passagens}
        externos = [i for i in todos if i not in recuperados]
        if externos:
            fora = f"[[cit:{externos[0]}]]: dispositivo que nao foi recuperado."
            if reprovadas(validador.validar(fora, passagens)):
                reprovou_nao_recuperada += 1

        falso = f"[[cit:{alvo.id_dispositivo}]]: «o prazo sera de quarenta e oito horas corridas»"
        if reprovadas(validador.validar(falso, passagens)):
            reprovou_trecho += 1

    denominador = total or 1
    return {
        "n": float(total),
        "aprovacao_de_resposta_fundamentada": aprovou_boa / denominador,
        "bloqueio_de_id_inventado": reprovou_inventada / denominador,
        "bloqueio_de_dispositivo_nao_recuperado": reprovou_nao_recuperada / denominador,
        "bloqueio_de_trecho_falso": reprovou_trecho / denominador,
    }


def sobreposicao_lexical(indice: Indice, conjunto: ConjuntoDourado) -> dict[str, float]:
    """Quanto do vocabulario da pergunta ja esta no dispositivo-alvo.

    E a medida do vies do conjunto. Uma pergunta escrita lendo a norma reusa as
    palavras dela, e um recuperador lexical acerta por casamento de termo, nao
    por entender a duvida. Sem este numero ao lado, comparar BM25 com busca
    semantica diz mais sobre quem escreveu as perguntas do que sobre os
    metodos.
    """
    from parecer.indice.texto import tokenizar

    fracoes: list[float] = []
    for item in conjunto.respondiveis:
        tokens = set(tokenizar(item.pergunta))
        if not tokens:
            continue
        alvo: set[str] = set()
        for identificador in item.dispositivos:
            dispositivo = indice.dispositivos.get(identificador)
            if dispositivo is not None:
                alvo |= set(tokenizar(dispositivo.texto_com_contexto))
        fracoes.append(len(tokens & alvo) / len(tokens))

    return {
        "sobreposicao_media": metricas.media(fracoes),
        "sobreposicao_minima": min(fracoes) if fracoes else float("nan"),
        "sobreposicao_maxima": max(fracoes) if fracoes else float("nan"),
    }


def rodar_experimento(
    indice: Indice,
    conjunto: ConjuntoDourado,
    *,
    k: int = 10,
    limiar: float = 0.25,
    bracos: Sequence[str] | None = None,
) -> ResultadoExperimento:
    nomes = tuple(bracos) if bracos else BRACOS
    resultados = {nome: ResultadoBraco(braco=nome) for nome in nomes}

    for item in conjunto.respondiveis:
        for nome in nomes:
            recuperados = _recuperar(indice, nome, item.pergunta, k)
            resultados[nome].por_pergunta.append(
                metricas.resumo_recuperacao(recuperados, item.dispositivos)
            )

    return ResultadoExperimento(
        bracos=resultados,
        abstencao=_avaliar_abstencao(indice, conjunto, limiar),
        citacoes=_avaliar_citacoes(indice, conjunto, k=8),
        n_perguntas=len(conjunto.respondiveis),
        n_negativos=len(conjunto.negativos),
        sobreposicao=sobreposicao_lexical(indice, conjunto),
    )
