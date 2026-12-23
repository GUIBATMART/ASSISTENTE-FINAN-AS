"""Lembrar o acesso remoto: depois da senha certa, o navegador guarda um cookie assinado com a
APP_SENHA (a senha em si não vai para o cookie). Vale por alguns dias; trocar a APP_SENHA
invalida todos os cookies já emitidos."""
from __future__ import annotations

import hashlib
import hmac
import time

COOKIE = "solzinho_acesso"
DIAS = 7


def gerar(senha: str, agora: float | None = None, dias: int = DIAS) -> str:
    expira = int((time.time() if agora is None else agora) + dias * 86400)
    return f"{expira}.{_assinatura(senha, expira)}"


def valido(senha: str, token: str | None, agora: float | None = None) -> bool:
    if not senha or not token or "." not in token:
        return False
    expira, assinatura = token.split(".", 1)
    if not expira.isdigit() or int(expira) < (time.time() if agora is None else agora):
        return False
    return hmac.compare_digest(assinatura, _assinatura(senha, int(expira)))


def _assinatura(senha: str, expira: int) -> str:
    return hmac.new(senha.encode(), f"solzinho-acesso:{expira}".encode(), hashlib.sha256).hexdigest()
