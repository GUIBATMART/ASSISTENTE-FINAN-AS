"""Índice local de busca dos PDFs (SQLite FTS5, sem enviar nada para fora da máquina).

Cada página de cada PDF vira uma linha pesquisável. A busca ignora acentos e
maiúsculas ("previdência" encontra "PREVIDENCIA") e ordena por relevância (BM25).
Atualizar o índice só relê os PDFs novos ou alterados.

Dos documentos normativos da CASSI também se lê o cabeçalho (código, título,
versão, aprovação e validade), usado nas citações das respostas.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from pypdf import PdfReader

VERSAO_ESQUEMA = 3  # mude quando a estrutura ou a extração mudar: o índice é recriado

ESQUEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    caminho TEXT PRIMARY KEY,      -- relativo à pasta de documentos
    modificado REAL NOT NULL,      -- mtime do arquivo, para reindexar só o que mudou
    paginas INTEGER NOT NULL,
    paginas_sem_texto INTEGER NOT NULL,
    erro TEXT,
    codigo TEXT,                   -- ex.: DE-07.0003 (cabeçalho do normativo)
    titulo TEXT,
    versao TEXT,
    aprovacao TEXT,
    validade TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS paginas USING fts5(
    texto,
    caminho UNINDEXED,
    pagina UNINDEXED,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""

# Palavras muito comuns que só atrapalham a relevância da busca.
STOPWORDS = set(
    "a o e é de da do das dos em no na nos nas um uma uns umas por para pra com sem se que "
    "qual quais como quando onde ao aos à às ou mais menos ser ter há foi são está sobre "
    "isso isto esse essa este esta pelo pela pelos pelas me meu minha seu sua".split()
)


@dataclass
class Resultado:
    documento: str
    pagina: int
    trecho: str


@dataclass
class Documento:
    documento: str          # caminho do arquivo, relativo à pasta
    paginas: int
    paginas_sem_texto: int
    erro: str | None
    codigo: str | None = None
    titulo: str | None = None
    versao: str | None = None
    aprovacao: str | None = None
    validade: str | None = None

    @property
    def vencido(self) -> bool:
        try:
            return datetime.strptime(self.validade or "", "%d/%m/%Y").date() < date.today()
        except ValueError:
            return False

    @property
    def rotulo(self) -> str:
        """Identificação curta usada pela IA e nas citações: o código, se houver."""
        return self.codigo or self.documento

    @property
    def nome(self) -> str:
        """Nome legível: 'DE-07.0003 – RPA - REGULAMENTO DO PLANO DE ASSOCIADOS'."""
        if self.codigo and self.titulo:
            return f"{self.codigo} – {self.titulo}"
        return self.titulo or nome_legivel_arquivo(self.documento)

    @property
    def detalhes(self) -> str:
        """'versão 16 · aprovação 05/10/2026 · validade 05/10/2027 (VENCIDO)'."""
        partes = []
        if self.versao:
            partes.append(f"versão {self.versao}")
        if self.aprovacao:
            partes.append(f"aprovação {self.aprovacao}")
        if self.validade:
            partes.append(f"validade {self.validade}" + (" (VENCIDO)" if self.vencido else ""))
        return " · ".join(partes)


def nome_legivel_arquivo(caminho: str) -> str:
    """Desfaz a codificação de nomes baixados da intranet: '_20' = espaço, '_ED' = 'í'."""
    nome = Path(caminho).stem
    nome = re.sub(r"_(20|[C-F][0-9A-F])", lambda m: bytes.fromhex(m.group(1)).decode("latin-1"), nome)
    return re.sub(r"\s+", " ", nome).strip()


def extrair_cabecalho(texto: str) -> dict:
    """Lê o cabeçalho padrão dos normativos CASSI (1ª página):

        Gestão de Produtos e Canais DE-07.0003
        RPA - REGULAMENTO DO PLANO DE ASSOCIADOS
        Aprovação: 05/10/2026 Validade: 05/10/2027 Versão: 16 Pg: 1 / 40
    """
    linhas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    dados: dict = {}
    for i, ln in enumerate(linhas[:8]):
        m = re.search(r"Aprova[çc][ãa]o:\s*(\S+)\s+Validade:\s*(\S+)\s+Vers[ãa]o:\s*(\S+)", ln, re.I)
        if m:
            dados.update(aprovacao=m.group(1), validade=m.group(2), versao=m.group(3))
            if i >= 1:
                dados["titulo"] = linhas[i - 1]
            if i >= 2 and (c := re.search(r"\b([A-Z]{2,3}-\d{2}\.\d{3,4})\b", linhas[i - 2])):
                dados["codigo"] = c.group(1)
            break
    return dados


def remover_cabecalho(texto: str) -> str:
    """Tira o cabeçalho repetido em toda página (área, código, título, aprovação...).

    Sem isso, buscar "plano de associados" acharia TODAS as páginas do regulamento.
    Os dados do cabeçalho ficam guardados à parte (tabela documentos).
    """
    linhas = texto.splitlines()
    for i, ln in enumerate(linhas[:8]):
        if re.search(r"Aprova[çc][ãa]o:.*Validade:.*Vers[ãa]o:", ln, re.I):
            return "\n".join(linhas[i + 1:]).strip()
    return texto


def conectar(caminho_db: Path) -> sqlite3.Connection:
    caminho_db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho_db, check_same_thread=False)
    if con.execute("PRAGMA user_version").fetchone()[0] != VERSAO_ESQUEMA:
        con.executescript("DROP TABLE IF EXISTS documentos; DROP TABLE IF EXISTS paginas;")
        con.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA}")
    con.executescript(ESQUEMA)
    return con


def _limpar(texto: str) -> str:
    texto = texto.replace("\x00", "")
    texto = re.sub(r"[ \t]+", " ", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def atualizar_indice(pasta: Path, caminho_db: Path, ao_progredir=None) -> dict:
    """Indexa PDFs novos/alterados e remove os apagados. Devolve um resumo."""
    if not pasta.exists():
        raise FileNotFoundError(f"Pasta de documentos não encontrada: {pasta}")
    con = conectar(caminho_db)
    no_disco = {p.relative_to(pasta).as_posix(): p for p in sorted(pasta.rglob("*")) if p.suffix.lower() == ".pdf"}
    no_indice = dict(con.execute("SELECT caminho, modificado FROM documentos").fetchall())

    removidos = [c for c in no_indice if c not in no_disco]
    pendentes = [c for c, p in no_disco.items() if no_indice.get(c) != p.stat().st_mtime]
    with con:
        for c in removidos:
            con.execute("DELETE FROM paginas WHERE caminho = ?", (c,))
            con.execute("DELETE FROM documentos WHERE caminho = ?", (c,))

    erros = 0
    for i, c in enumerate(pendentes, 1):
        if ao_progredir:
            ao_progredir(i, len(pendentes), c)
        arq = no_disco[c]
        linhas, sem_texto, erro, cab = [], 0, None, {}
        try:
            leitor = PdfReader(arq)
            for n, pag in enumerate(leitor.pages, 1):
                t = _limpar(pag.extract_text() or "")
                if n == 1:
                    cab = extrair_cabecalho(t)
                t = remover_cabecalho(t)
                if len(t) < 20:  # página escaneada (imagem) ou em branco
                    sem_texto += 1
                if t:
                    linhas.append((t, c, n))
            total = len(leitor.pages)
        except Exception as e:  # PDF protegido ou corrompido: registra e segue
            erro, total = f"{type(e).__name__}: {e}", 0
            erros += 1
        with con:  # troca o documento inteiro de uma vez
            con.execute("DELETE FROM paginas WHERE caminho = ?", (c,))
            con.executemany("INSERT INTO paginas (texto, caminho, pagina) VALUES (?, ?, ?)", linhas)
            con.execute(
                "INSERT OR REPLACE INTO documentos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (c, arq.stat().st_mtime, total, sem_texto, erro,
                 cab.get("codigo"), cab.get("titulo"), cab.get("versao"), cab.get("aprovacao"), cab.get("validade")),
            )
    con.close()
    return {"total": len(no_disco), "atualizados": len(pendentes), "removidos": len(removidos), "erros": erros}


def salvar_pdfs(pasta: Path, arquivos: list[tuple[str, bytes]], substituir: bool = False) -> dict:
    """Grava PDFs enviados pelo app na pasta de documentos.

    Só aceita PDF válido (abre com o pypdf antes de gravar); não sobrescreve
    arquivo de mesmo nome, a menos que `substituir`. Devolve listas de nomes:
    adicionados, substituidos, ja_existiam, invalidos, sem_texto.
    """
    import io

    res = {"adicionados": [], "substituidos": [], "ja_existiam": [], "invalidos": [], "sem_texto": []}
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, dados in arquivos:
        nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(nome).name).strip() or "documento.pdf"
        if not nome.lower().endswith(".pdf"):
            res["invalidos"].append(nome)
            continue
        try:
            leitor = PdfReader(io.BytesIO(dados))
            textos = [(p.extract_text() or "").strip() for p in leitor.pages[:3]]
        except Exception:
            res["invalidos"].append(nome)
            continue
        destino = pasta / nome
        if destino.exists() and not substituir:
            res["ja_existiam"].append(nome)
            continue
        res["substituidos" if destino.exists() else "adicionados"].append(nome)
        tmp = destino.with_suffix(".pdf.tmp")
        tmp.write_bytes(dados)
        tmp.replace(destino)  # troca de uma vez: nunca fica PDF pela metade na pasta
        if not any(len(t) >= 20 for t in textos):
            res["sem_texto"].append(nome)
    return res


def excluir_documento(pasta: Path, caminho_db: Path, documento: str, pasta_excluidos: Path) -> Path:
    """Tira o PDF da pasta de documentos e do índice.

    O arquivo não é apagado: vai para `pasta_excluidos` (com data e hora no nome),
    para poder ser recuperado se a exclusão foi engano.
    """
    origem = (pasta / documento).resolve()
    if pasta.resolve() not in origem.parents:  # só mexe em arquivos de dentro da pasta
        raise ValueError(f"Documento fora da pasta: {documento}")
    pasta_excluidos.mkdir(parents=True, exist_ok=True)
    destino = pasta_excluidos / f"{datetime.now():%Y-%m-%d_%H%M%S}_{origem.name}"
    if origem.exists():
        import shutil

        shutil.move(str(origem), destino)
    con = conectar(caminho_db)
    with con:
        con.execute("DELETE FROM paginas WHERE caminho = ?", (documento,))
        con.execute("DELETE FROM documentos WHERE caminho = ?", (documento,))
    con.close()
    return destino


def montar_consulta_fts(consulta: str) -> str:
    """Transforma texto livre numa consulta FTS5 segura.

    Trechos "entre aspas" viram frase exata; as demais palavras entram com OR
    (o BM25 põe no topo as páginas que têm mais termos). Prefixo com * no fim
    da palavra é mantido (ex.: reembols*).

    Palavras de 5+ letras viram radical com * (tira as 2 últimas letras), para
    achar plural e variações: "estorno" acha "estornos", "estornar", "estornado".
    Números e códigos (com dígitos) ficam exatos.
    """
    frases = re.findall(r'"([^"]+)"', consulta)
    resto = re.sub(r'"[^"]*"', " ", consulta)
    # Códigos e valores (2.1.3.04, 50.000,00, IN-123/2024) viram sequência exata.
    padrao_codigo = r"\w*\d\w*(?:[./,-]\w+)+"
    frases += re.findall(padrao_codigo, resto)
    resto = re.sub(padrao_codigo, " ", resto)
    termos = [f'"{f.strip()}"' for f in frases if f.strip()]
    for p in re.findall(r"[\wÀ-ÿ]+\*?", resto, flags=re.UNICODE):
        base = p.rstrip("*").lower()
        if len(base) < 2 or base in STOPWORDS:
            continue
        if p.endswith("*"):
            termos.append(f'"{base}"*')
        elif len(base) >= 5 and not any(ch.isdigit() for ch in base):
            termos.append(f'"{base[:max(4, len(base) - 2)]}"*')
        else:
            termos.append(f'"{base}"')
    return " OR ".join(dict.fromkeys(termos))  # sem repetidos, na ordem


def buscar(caminho_db: Path, consulta: str, limite: int = 8) -> list[Resultado]:
    q = montar_consulta_fts(consulta)
    if not q:
        return []
    con = conectar(caminho_db)
    try:
        linhas = con.execute(
            "SELECT caminho, pagina, snippet(paginas, 0, '**', '**', ' … ', 32) "
            "FROM paginas WHERE paginas MATCH ? ORDER BY bm25(paginas) LIMIT ?",
            (q, limite),
        ).fetchall()
    finally:
        con.close()
    return [Resultado(c, int(p), t) for c, p, t in linhas]


def ler_paginas(caminho_db: Path, documento: str, inicio: int, fim: int) -> list[tuple[int, str]]:
    con = conectar(caminho_db)
    try:
        return [(int(p), t) for p, t in con.execute(
            "SELECT pagina, texto FROM paginas WHERE caminho = ? AND pagina BETWEEN ? AND ? ORDER BY pagina",
            (documento, inicio, fim),
        )]
    finally:
        con.close()


def listar(caminho_db: Path) -> list[Documento]:
    con = conectar(caminho_db)
    try:
        return [Documento(*r) for r in con.execute(
            "SELECT caminho, paginas, paginas_sem_texto, erro, codigo, titulo, versao, aprovacao, validade "
            "FROM documentos ORDER BY caminho")]
    finally:
        con.close()


def por_caminho(caminho_db: Path) -> dict[str, Documento]:
    return {d.documento: d for d in listar(caminho_db)}


def resolver_documento(caminho_db: Path, nome: str) -> str | None:
    """Aceita o código (DE-07.0003), o caminho exato ou só o nome do arquivo."""
    docs = listar(caminho_db)
    alvo = nome.lower().strip()
    for d in docs:
        if nome == d.documento or (d.codigo and d.codigo.lower() == alvo):
            return d.documento
    candidatos = [d.documento for d in docs
                  if alvo in (Path(d.documento).name.lower(), Path(d.documento).stem.lower(), d.nome.lower())]
    return candidatos[0] if len(candidatos) == 1 else None
