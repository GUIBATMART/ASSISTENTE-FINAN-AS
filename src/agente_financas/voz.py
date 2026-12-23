"""Conversa por voz com o Solzinho.

- transcrever(): a pergunta falada (áudio do microfone) vira texto pelo Whisper da Groq,
  com as mesmas chaves do .env. O áudio não é gravado em disco.
- resumo_falado(): versão curta da resposta para o Solzinho falar (2 ou 3 frases, sem
  citações, links nem tabela). O texto completo, com as fontes, continua na tela.
"""
from __future__ import annotations

import re

import groq

MODELO_TRANSCRICAO = "whisper-large-v3-turbo"
# Ajuda o Whisper a acertar termos da área (não é instrução, é vocabulário).
VOCABULARIO = ("Solzinho, CASSI, Finanças, INSS, Verificação INSS, retroativo, aporte, aporte extraordinário, "
               "FOPAG, normativo, regulamento, coparticipação, carência, contribuição, "
               "associado, Plano de Associados, Cassi Família, estorno, reembolso, fatura, boleto.")
MAX_CARACTERES_FALA = 280
FECHO = "Os detalhes e as fontes estão na tela."


def transcrever(chaves: list[str], audio: bytes, nome: str = "pergunta.wav") -> str:
    """Áudio -> texto (português). Tenta a próxima chave se uma estiver no limite."""
    if not chaves:
        raise ValueError("Sem chave da Groq configurada (GROQ_API_KEY no .env).")
    ultimo_erro: Exception | None = None
    for chave in chaves:
        cliente = groq.Groq(api_key=chave, max_retries=1)
        try:
            r = cliente.audio.transcriptions.create(
                file=(nome, audio), model=MODELO_TRANSCRICAO, language="pt",
                prompt=VOCABULARIO, temperature=0, response_format="json")
            return (getattr(r, "text", None) or str(r)).strip()
        except groq.RateLimitError as e:
            ultimo_erro = e
    raise ultimo_erro  # type: ignore[misc]


# (DE-07.0003 – Regulamento..., Art. 5º, p. 3) / ([site](url)) / (p. 3): citações não são faladas.
_CITACAO = re.compile(r"\s*\((?=[^()]*(?:\bp\.\s*\d|\bArt\.|\bart\.|https?://|\]\(|[A-Z]{2,}-\d|–))[^()]*\)")
_LINK_ENTRE_PARENTESES = re.compile(r"\s*\(\s*\[[^\]]*\]\([^)]*\)\s*\)")
_LINK = re.compile(r"\[([^\]]+)\]\((?:https?://)?[^)]+\)")
_FRASE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9\"“])")


def resumo_falado(texto: str, maximo: int = MAX_CARACTERES_FALA) -> str:
    """As primeiras frases da resposta, limpas para leitura em voz alta."""
    partes = re.split(r"\n\s*(?:#+\s*)?\**\s*Fontes\b", texto, maxsplit=1)  # sem a seção Fontes
    texto, tem_mais = partes[0], len(partes) > 1
    linhas = []
    for linha in texto.splitlines():
        s = linha.strip()
        if not s or s.startswith(("|", ">", "---", "```")):  # tabela, citação literal, separador
            tem_mais = tem_mais or bool(s)
            continue
        s = re.sub(r"^(?:#+|[-*•]|\d+[.)])\s+", "", s)  # título e marcadores de lista
        if s and s[-1] not in ".!?:;":
            s += "."
        linhas.append(s)
    t = " ".join(linhas)
    sem_citacao = _CITACAO.sub("", _LINK_ENTRE_PARENTESES.sub("", t))
    tem_mais = tem_mais or sem_citacao != t
    t = sem_citacao
    t = _LINK.sub(r"\1", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_`#]+", "", t)
    t = re.sub(r"\s+([.,;:!?])", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if not t:
        return ""
    frases = _FRASE.split(t)
    fala = frases[0]
    for f in frases[1:]:
        if len(fala) + 1 + len(f) > maximo:
            break
        fala += " " + f
    if len(fala) > maximo + 120:  # uma frase só, enorme: corta numa vírgula
        corte = fala.rfind(",", 0, maximo)
        fala = fala[:corte if corte > 80 else maximo].rstrip(" ,;:") + "."
    if fala.endswith(":"):
        fala = fala[:-1] + "."
    if len(fala) < len(t) or tem_mais:  # cortou, ou havia citação, tabela ou fontes
        fala += " " + FECHO
    return fala
