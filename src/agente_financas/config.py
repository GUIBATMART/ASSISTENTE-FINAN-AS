"""Leitura de config/config.toml e do .env."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    pasta_documentos: Path
    pasta_dados: Path
    modelo: str
    esforco: str
    max_passos: int
    registrar_perguntas: bool
    podem_adicionar: tuple[str, ...] = ()
    web_habilitada: bool = True

    def pode_adicionar(self, usuario: str) -> bool:
        return not self.podem_adicionar or usuario.lower() in {u.lower() for u in self.podem_adicionar}

    @property
    def caminho_indice(self) -> Path:
        return self.pasta_dados / "indice.db"

    @property
    def caminho_auditoria(self) -> Path:
        return self.pasta_dados / "auditoria.jsonl"

    @property
    def pasta_excluidos(self) -> Path:
        return self.pasta_dados / "excluidos"

    @property
    def caminho_uso(self) -> Path:
        return self.pasta_dados / "uso_ia.json"

    @property
    def chaves_api(self) -> list[str]:
        """GROQ_API_KEY, GROQ_API_KEY_2 ... GROQ_API_KEY_9 (sem repetidas), na ordem."""
        nomes = ["GROQ_API_KEY"] + [f"GROQ_API_KEY_{n}" for n in range(2, 10)]
        return list(dict.fromkeys(v.strip() for n in nomes if (v := os.getenv(n, "")).strip()))

    @property
    def tem_chave_api(self) -> bool:
        return bool(self.chaves_api)


def carregar_config(raiz: Path = RAIZ) -> Config:
    load_dotenv(raiz / ".env")
    with open(raiz / "config" / "config.toml", "rb") as f:
        c = tomllib.load(f)
    # AGENTE_FINANCAS_DOCUMENTOS (no .env) sobrepõe a pasta do config.toml nesta máquina.
    pasta = Path(os.getenv("AGENTE_FINANCAS_DOCUMENTOS") or c["documentos"]["pasta"])
    if not pasta.is_absolute():
        pasta = raiz / pasta
    return Config(
        pasta_documentos=pasta,
        pasta_dados=Path(os.getenv("AGENTE_FINANCAS_DADOS", raiz / "dados")),
        modelo=c["ia"]["modelo"],
        esforco=c["ia"]["esforco"],
        max_passos=int(c["ia"]["max_passos"]),
        registrar_perguntas=bool(c["auditoria"]["registrar_perguntas"]),
        podem_adicionar=tuple(c["documentos"].get("podem_adicionar", [])),
        web_habilitada=bool(c.get("web", {}).get("habilitada", True)),
    )
