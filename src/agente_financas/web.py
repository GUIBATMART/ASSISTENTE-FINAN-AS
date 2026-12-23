"""Pesquisa na web (DuckDuckGo) para o modo "Pesquisa na web (multiagente)".

Sem biblioteca extra: usa a versão leve do DuckDuckGo (lite.duckduckgo.com), que
devolve HTML simples, e o httpx que já vem com o SDK da Groq. Só são abertas
páginas públicas (nada de endereço interno ou IP da rede).
"""
from __future__ import annotations

import html
import io
import ipaddress
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

URL_BUSCA = "https://lite.duckduckgo.com/lite/"
CABECALHOS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
              "Accept-Language": "pt-BR,pt;q=0.9"}
TEMPO_LIMITE = 15
MAX_BYTES = 3_000_000       # não baixa páginas/PDFs maiores que isso
MAX_PAGINAS_PDF = 6
MAX_REDIRECIONAMENTOS = 3


@dataclass
class Resultado:
    titulo: str
    url: str
    trecho: str


def _limpar(trecho_html: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", trecho_html))).strip()


def ler_resultados(pagina: str) -> list[Resultado]:
    """Extrai título, link e resumo do HTML da busca do DuckDuckGo lite."""
    resultados = []
    blocos = re.split(r"(?=<a[^>]*class=['\"]result-link['\"])", pagina)
    for bloco in blocos[1:]:
        link = re.match(r"<a[^>]*href=['\"]([^'\"]+)['\"][^>]*>(.*?)</a>", bloco, re.S)
        if not link:
            continue
        url = html.unescape(link.group(1))
        if url.startswith("//"):
            url = "https:" + url
        if "duckduckgo.com" in (urlparse(url).hostname or ""):  # anúncio ou link interno
            continue
        resumo = re.search(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", bloco, re.S)
        resultados.append(Resultado(_limpar(link.group(2)), url, _limpar(resumo.group(1)) if resumo else ""))
    return resultados


def pesquisar(consulta: str, limite: int = 5) -> list[Resultado]:
    r = httpx.post(URL_BUSCA, data={"q": consulta, "kl": "br-pt"}, headers=CABECALHOS, timeout=TEMPO_LIMITE)
    r.raise_for_status()
    return ler_resultados(r.text)[:limite]


# ------------------------------------------------------------------------ páginas longas
_PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "para", "por", "com",
                    "que", "qual", "quais", "uma", "um", "os", "as", "ao", "aos", "sobre", "como", "site"}


def _sem_acento(t: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def trechos_relevantes(texto: str, termos: str, max_caracteres: int) -> str:
    """Página maior que o limite (leis, manuais): em vez de só o começo, devolve o início
    e as linhas que contêm os termos da busca, com uma linha de contexto antes e depois."""
    if len(texto) <= max_caracteres:
        return texto
    palavras = {p for p in re.findall(r"[\w,.%]+", _sem_acento(termos)) if len(p) >= 3 and p not in _PALAVRAS_VAZIAS}
    linhas = texto.splitlines()
    pontos = [sum(p in _sem_acento(ln) for p in palavras) for ln in linhas]
    escolhidas: set[int] = set()
    total = 0
    for i in sorted(range(len(linhas)), key=lambda i: -pontos[i]):
        if not pontos[i] or total > max_caracteres * 0.8:
            break
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(linhas) and j not in escolhidas:
                escolhidas.add(j)
                total += len(linhas[j]) + 1
    inicio = texto[: max_caracteres // 6]
    if not escolhidas:
        return texto[:max_caracteres]
    partes, anterior = [], None
    for j in sorted(escolhidas):
        if anterior is not None and j != anterior + 1:
            partes.append("[...]")
        partes.append(linhas[j])
        anterior = j
    return (inicio + "\n[...] trechos com os termos da busca:\n" + "\n".join(partes))[:max_caracteres]


# ------------------------------------------------------------------------ dados pessoais
_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_NUMERO_LONGO = re.compile(r"\d{7,}")  # CPF, matrícula, conta... sem pontuação
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def tem_dado_pessoal(texto: str) -> bool:
    """Bloqueia termos de busca com CPF, matrícula/número longo ou e-mail."""
    return bool(_CPF.search(texto) or _NUMERO_LONGO.search(texto) or _EMAIL.search(texto))


# ------------------------------------------------------------------------ abrir página
def endereco_publico(url: str) -> bool:
    """Só http(s) e nunca localhost, IP privado ou nome sem domínio (rede interna)."""
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host or host == "localhost" or "." not in host:
        return False
    if host.endswith((".local", ".internal", ".corp", ".lan")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return ip.is_global


class _Texto(HTMLParser):
    IGNORAR = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "template"}
    QUEBRA = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.titulo = ""
        self._ignorando = 0
        self._no_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORAR:
            self._ignorando += 1
        elif tag == "title" and not self._ignorando and not self.titulo:
            self._no_titulo = True  # só o primeiro <title> da página (não os de ícones SVG)
        elif tag in self.QUEBRA:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORAR and self._ignorando:
            self._ignorando -= 1
        elif tag == "title":
            self._no_titulo = False

    def handle_data(self, data):
        if self._no_titulo:
            self.titulo += data
        elif not self._ignorando:
            self.partes.append(data)

    def texto(self) -> str:
        linhas = (re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in "".join(self.partes).splitlines())
        return "\n".join(ln for ln in linhas if ln)


def _texto_pdf(dados: bytes) -> str:
    from pypdf import PdfReader

    leitor = PdfReader(io.BytesIO(dados))
    return "\n".join((pg.extract_text() or "") for pg in leitor.pages[:MAX_PAGINAS_PDF])


def _decodificar(dados: bytes, tipo: str) -> str:
    """Charset do cabeçalho, senão o da <meta> da página (sites do governo usam
    ISO-8859-1/Windows-1252), senão UTF-8 com recuo para Windows-1252."""
    achado = re.search(r"charset=['\"]?([\w-]+)", tipo) or re.search(rb"charset=['\"]?([\w-]+)", dados[:4096])
    nomes = [achado.group(1)] if achado else []
    for nome in [n.decode() if isinstance(n, bytes) else n for n in nomes] + ["utf-8"]:
        try:
            return dados.decode(nome)
        except (LookupError, UnicodeDecodeError):
            continue
    return dados.decode("cp1252", errors="replace")


def ler_pagina(url: str, max_caracteres: int) -> tuple[str, str]:
    """Baixa a página (HTML ou PDF) e devolve (título, texto) cortado em max_caracteres."""
    with httpx.Client(headers=CABECALHOS, timeout=TEMPO_LIMITE, follow_redirects=False) as cli:
        for _ in range(MAX_REDIRECIONAMENTOS + 1):
            if not endereco_publico(url):
                raise ValueError("endereço não permitido (só páginas públicas da internet)")
            with cli.stream("GET", url) as resp:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                resp.raise_for_status()
                tipo = resp.headers.get("content-type", "").lower()
                dados = bytearray()
                for parte in resp.iter_bytes():
                    dados += parte
                    if len(dados) > MAX_BYTES:
                        break
                break
        else:
            raise ValueError("redirecionamentos demais")
    if "pdf" in tipo or bytes(dados[:5]) == b"%PDF-":
        return "", _texto_pdf(bytes(dados))[:max_caracteres]
    if not any(t in tipo for t in ("html", "text", "xml")) and tipo:
        raise ValueError(f"tipo de conteúdo não suportado ({tipo.split(';')[0]})")
    leitor = _Texto()
    leitor.feed(_decodificar(bytes(dados), tipo))
    return leitor.titulo.strip(), leitor.texto()[:max_caracteres]
