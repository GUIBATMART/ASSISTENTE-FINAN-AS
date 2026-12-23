"""Conversa por voz com o Solzinho.

- transcrever(): a pergunta falada (áudio do microfone) vira texto pelo Whisper da Groq,
  com as mesmas chaves do .env. O áudio não é gravado em disco.
- resumo_falado(): versão curta da resposta para o Solzinho falar (2 ou 3 frases, sem
  citações, links nem tabela). O texto completo, com as fontes, continua na tela.
- sintetizar()/fala_pronta(): só na versão hospedada, o áudio da fala na voz Antônio gerado no
  servidor (o mesmo do Edge), para Safari e celular não usarem a voz feminina do aparelho.
"""
from __future__ import annotations

import asyncio
import base64
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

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
                prompt=VOCABULARIO, temperature=0, response_format="verbose_json")
            return _so_fala(r)
        except groq.RateLimitError as e:
            ultimo_erro = e
    raise ultimo_erro  # type: ignore[misc]


# Com áudio mudo ou só barulho, o Whisper "inventa": repete o vocabulário do prompt ou frases de
# legenda de vídeo. Esses trechos são descartados (a tela pede para repetir a pergunta).
_INVENTADO = re.compile(r"amara\.org|legenda|inscreva-se|^\W*(obrigad[oa]|tchau|valeu|\.+)\W*$", re.I)


def _so_fala(r) -> str:
    segmentos = getattr(r, "segments", None)
    if segmentos is None and isinstance(r, dict):
        segmentos = r.get("segments")
    if segmentos:
        partes = []
        for seg in segmentos:
            g = seg if isinstance(seg, dict) else vars(seg)
            if g.get("no_speech_prob", 0) > 0.6 or (g.get("no_speech_prob", 0) > 0.3 and g.get("avg_logprob", 0) < -1):
                continue  # trecho sem fala
            partes.append(str(g.get("text", "")))
        texto = " ".join(p.strip() for p in partes).strip()
    else:
        texto = (getattr(r, "text", None) or (r.get("text") if isinstance(r, dict) else None) or "").strip()
    if not texto or _INVENTADO.search(texto):
        return ""
    termos = {t.strip(" .").lower() for t in VOCABULARIO.split(",")}
    pedacos = [t.strip(" .").lower() for t in re.split(r"[,.]", texto) if t.strip(" .")]
    if pedacos and sum(p in termos for p in pedacos) / len(pedacos) >= 0.6:
        return ""  # repetiu a lista de vocabulário
    return texto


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


# ---------------------------------------------------------------------------- voz gerada no servidor
# Versão hospedada (AGENTE_FINANCAS_VOZ_SERVIDOR=1): Safari, iPhone e Android não têm a voz Antônio
# do Edge e falavam com a voz feminina do aparelho. Aqui o servidor gera o áudio com a mesma voz
# (serviço de leitura em voz alta da Microsoft, pelo pacote edge-tts) e manda pronto para o navegador,
# com o tempo de cada palavra (a boca e a legenda acompanham). Sem o pacote ou sem resposta do
# serviço, devolve None e o navegador usa a voz dele.
VOZ_SERVIDOR = "pt-BR-AntonioNeural"
TOM_SERVIDOR = os.getenv("AGENTE_FINANCAS_VOZ_TOM", "+45Hz")             # tom 2 do Edge (mais jovem)
VELOCIDADE_SERVIDOR = os.getenv("AGENTE_FINANCAS_VOZ_VELOCIDADE", "+40%")  # velocidade 1,4 do Edge


def sintetizar(texto: str, tom: str | None = None, velocidade: str | None = None) -> tuple[bytes, list] | None:
    """Texto -> (mp3, [[início_ms, duração_ms, palavra], ...]) na voz Antônio; None se falhar."""
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        import edge_tts
    except ImportError:
        return None

    async def gerar() -> tuple[bytes, list]:
        c = edge_tts.Communicate(texto, VOZ_SERVIDOR, rate=velocidade or VELOCIDADE_SERVIDOR,
                                 pitch=tom or TOM_SERVIDOR, boundary="WordBoundary")
        audio, palavras = bytearray(), []
        async for parte in c.stream():
            if parte["type"] == "audio":
                audio += parte["data"]
            elif parte["type"] == "WordBoundary":
                palavras.append([parte["offset"] // 10_000, parte["duration"] // 10_000, parte["text"]])
        return bytes(audio), palavras

    try:  # numa thread própria: funciona com ou sem um loop asyncio rodando nesta
        with ThreadPoolExecutor(1) as ex:
            audio, palavras = ex.submit(asyncio.run, gerar()).result(timeout=30)
    except Exception:
        return None
    return (audio, palavras) if audio else None


@lru_cache(maxsize=64)
def fala_pronta(texto: str) -> dict | None:
    """Para mandar ao navegador: {"audio": data URL do mp3, "palavras": [...]} (guarda as últimas 64)."""
    r = sintetizar(texto)
    if not r:
        return None
    audio, palavras = r
    return {"audio": "data:audio/mpeg;base64," + base64.b64encode(audio).decode(), "palavras": palavras}
