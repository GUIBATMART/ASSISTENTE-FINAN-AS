from pathlib import Path
from types import SimpleNamespace

import groq
import httpx

from agente_financas import agente as ag
from agente_financas.config import Config


def _cfg(tmp_path: Path) -> Config:
    return Config(pasta_documentos=tmp_path, pasta_dados=tmp_path, modelo="m", esforco="low",
                  max_passos=3, registrar_perguntas=False)


def _cabecalhos(tokens: int, reset="30s", pedidos=900):
    return {"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": str(pedidos),
            "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": str(tokens),
            "x-ratelimit-reset-tokens": reset, "x-ratelimit-reset-requests": "1m"}


def test_chaves_do_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k1")
    monkeypatch.setenv("GROQ_API_KEY_2", "k2")
    monkeypatch.setenv("GROQ_API_KEY_3", "k1")  # repetida: ignorada
    assert _cfg(tmp_path).chaves_api == ["k1", "k2"]


def test_duracao_dos_cabecalhos():
    assert ag._segundos("7.66s") == 7.66
    assert ag._segundos("2m59.5s") == 179.5
    assert ag._segundos("120ms") == 0.12


def test_troca_quando_restam_menos_de_3000_tokens():
    r = ag.RodizioChaves(["k1", "k2"])
    r.registrar(0, _cabecalhos(3500))
    assert r.escolher()[0] == 0           # ainda acima do limiar
    r.registrar(0, _cabecalhos(2900))
    assert r.escolher()[0] == 1           # abaixo de 3.000: passa para a chave 2
    r.registrar(1, _cabecalhos(2000, reset="50s"))
    assert r.escolher()[0] == 0           # as duas baixas: usa a que libera antes
    r.registrar(0, _cabecalhos(2000, reset="0s"))
    assert r.escolher()[0] == 0           # minuto renovado: chave 1 volta a valer
    assert r.resumo() == {"limite_pedidos": 2000, "restantes_pedidos": 1800,
                          "chave_ativa": 1, "total_chaves": 2}


class _Bruto:
    def __init__(self, resp, h):
        self.headers, self._resp = h, resp

    def parse(self):
        return self._resp


def _cliente(acao):
    criar = SimpleNamespace(create=acao)
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(with_raw_response=criar)))


def test_erro_429_passa_para_a_outra_chave(tmp_path):
    r = ag.RodizioChaves(["k1", "k2"])
    usadas = []

    def estoura(**_):
        usadas.append(1)
        resp = httpx.Response(429, headers={"retry-after": "40"}, request=httpx.Request("POST", "http://x"))
        raise groq.RateLimitError("limite", response=resp, body=None)

    ok = SimpleNamespace(usage=None, choices=[])

    def responde(**_):
        usadas.append(2)
        return _Bruto(ok, _cabecalhos(7000))

    r._rapidos = [_cliente(estoura), _cliente(responde)]
    a = ag.Agente(_cfg(tmp_path), client=None)
    a.rodizio = r
    assert a._chamar([{"role": "user", "content": "oi"}]) is ok
    assert usadas == [1, 2] and r.ativa == 1
    assert a.limite["chave_ativa"] == 2
