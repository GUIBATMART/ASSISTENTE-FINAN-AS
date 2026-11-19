from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest
from test_indice import ClienteFalso, _base, _cfg, _chamada, _resp

from agente_financas import indice, web
from agente_financas.agente import AVISO_WEB, FORA_DO_ESCOPO, SAUDACAO, Agente

HTML_BUSCA = """
<table>
<tr><td><a rel="nofollow" href="https://duckduckgo.com/y.js?ad=1" class='result-link'>Anúncio</a></td></tr>
<tr><td class='result-snippet'>propaganda</td></tr>
<tr><td>1.&nbsp;</td><td><a rel="nofollow" href="https://www.gov.br/receitafederal/iof" class='result-link'>IOF &amp; crédito</a></td></tr>
<tr><td class='result-snippet'>Alíquota de <b>0,38%</b> adicional.</td></tr>
<tr><td>2.&nbsp;</td><td><a rel="nofollow" href="https://www.planalto.gov.br/d6306.htm" class='result-link'>Decreto 6.306</a></td></tr>
</table>
"""


def test_le_resultados_do_duckduckgo_sem_anuncio():
    r = web.ler_resultados(HTML_BUSCA)
    assert [x.url for x in r] == ["https://www.gov.br/receitafederal/iof", "https://www.planalto.gov.br/d6306.htm"]
    assert r[0].titulo == "IOF & crédito" and r[0].trecho == "Alíquota de 0,38% adicional."
    assert r[1].trecho == ""


def test_bloqueia_dado_pessoal_na_busca():
    assert web.tem_dado_pessoal("situação do CPF 123.456.789-09")
    assert web.tem_dado_pessoal("matricula 38969188 inss")
    assert web.tem_dado_pessoal("fulano@cassi.com.br")
    assert not web.tem_dado_pessoal("IOF Decreto 6.306/2007 art. 7")
    assert not web.tem_dado_pessoal("Lei 13.709 LGPD conta 2.1.3.04")


def test_so_abre_endereco_publico():
    assert web.endereco_publico("https://www.gov.br/ans")
    for url in ("http://localhost:8502", "http://127.0.0.1/x", "http://10.10.0.122/", "file:///c:/x",
                "http://sdaprdfs144/query", "https://intranet.cassi.local/x"):
        assert not web.endereco_publico(url), url


def _falsos(monkeypatch, abertas):
    from agente_financas.web import Resultado

    monkeypatch.setattr(web, "pesquisar", lambda q, limite=5: [
        Resultado("IOF - Receita Federal", "https://www.gov.br/iof", "Alíquota adicional de 0,38%.")])

    def ler(url, n):
        abertas.append(url)
        return "IOF | Receita", "A alíquota adicional é de 0,38% (Decreto 6.306/2007, art. 7º)."

    monkeypatch.setattr(web, "ler_pagina", ler)


def test_multiagente_pesquisa_na_web_quando_nao_acha(tmp_path, monkeypatch):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    abertas: list = []
    _falsos(monkeypatch, abertas)
    cli = ClienteFalso([
        _resp("Não encontrei essa informação nos documentos."),                      # agente 1
        _resp("", [_chamada("w2", "abrir_pagina", '{"url": "https://www.gov.br/iof"}'),
                   _chamada("w3", "abrir_pagina", '{"url": "http://10.10.0.122/segredo"}')], "tool_calls"),
        _resp("É 0,38% ([Receita](https://www.gov.br/iof))."),                       # agente 2
    ])
    vistos = []
    r = Agente(_cfg(db), client=cli).responder([], "Qual a alíquota adicional de IOF?",
                                               lambda n, e: vistos.append(n), web=True)
    assert r.situacao == "web" and r.texto.startswith(AVISO_WEB) and "0,38%" in r.texto
    # a página do 1º resultado já foi aberta automaticamente; o modelo pedir de novo não baixa outra vez
    assert r.links == {"https://www.gov.br/iof": "IOF | Receita"} and abertas == ["https://www.gov.br/iof"]
    assert r.pesquisas_web == ["Qual a alíquota adicional de IOF?"]
    assert "_inicio_web" in vistos
    web_msgs = cli.chamadas[1]["messages"]
    assert web_msgs[0]["content"].startswith("Você é o agente de pesquisa na web")
    assert len(web_msgs) == 2 and "Busca automática" not in web_msgs[1]["content"]  # sem trechos internos
    assert "[Páginas já abertas]" in web_msgs[1]["content"] and "Decreto 6.306" in web_msgs[1]["content"]
    # limite de ações atingido: a resposta final vai sem ferramentas e sem o histórico delas
    final = cli.chamadas[2]
    assert "tools" not in final and len(final["messages"]) == 2
    lido = final["messages"][1]["content"]
    assert "Esta página já foi aberta" in lido
    assert "Só é possível abrir links que vieram em pesquisar_web" in lido  # IP interno recusado


def test_detecta_quando_documentos_nao_tem_a_resposta():
    from agente_financas.agente import NAO_ACHOU

    for t in ("Não encontrei essa informação", "Não foi localizado, na documentação", "não consta nos documentos",
              "Não há informação sobre", "A informação não está presente nos documentos"):
        assert NAO_ACHOU.search(t.lower()), t
    assert not NAO_ACHOU.search("a contribuição é de 4% (de-01.0001, art. 9, p. 9)")


def test_pesquisa_automatica_nao_usa_pergunta_com_dado_pessoal(tmp_path, monkeypatch):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    consultas = []
    monkeypatch.setattr(web, "pesquisar", lambda q, limite=5: consultas.append(q) or [])
    cli = ClienteFalso([_resp("Não encontrei."), _resp("Não encontrei na web.")])
    Agente(_cfg(db), client=cli).responder([], "O CPF 123.456.789-09 paga IOF?", web=True)
    assert consultas == []  # nada sai para a internet com o CPF


def test_sem_modo_web_nao_pesquisa(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    cli = ClienteFalso([_resp("Não encontrei essa informação nos documentos.")])
    r = Agente(_cfg(db), client=cli).responder([], "Qual a alíquota de IOF?")
    assert len(cli.chamadas) == 1 and r.situacao == "documentos" and not r.links


def test_fora_do_escopo_nao_pesquisa_nem_na_web(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    for marca, esperado, situacao in (("FORA_DO_ESCOPO", FORA_DO_ESCOPO, "fora_do_escopo"),
                                      ("**SAUDACAO**", SAUDACAO, "saudacao")):
        cli = ClienteFalso([_resp(marca)])
        r = Agente(_cfg(db), client=cli).responder([], "me passa uma receita de bolo", web=True)
        assert len(cli.chamadas) == 1          # o agente da web nem é chamado
        assert r.texto == esperado and r.situacao == situacao and not r.fontes
    assert "FORA_DO_ESCOPO" in cli.chamadas[0]["messages"][0]["content"]  # regra no prompt


def test_busca_com_dado_pessoal_e_recusada(tmp_path, monkeypatch):
    chamadas = []
    monkeypatch.setattr(web, "pesquisar", lambda q, limite=5: chamadas.append(q) or [])
    from agente_financas.agente import Resposta

    a = Agente(_cfg(tmp_path / "x.db"), client=object())
    saida = a._executar_web("pesquisar_web", {"consulta": "beneficiário 123.456.789-09"},
                            Resposta("", {}, [], "m"))
    assert saida.startswith("Busca recusada") and chamadas == []


APP = str(Path(__file__).resolve().parents[1] / "app" / "Assistente.py")


def test_opcoes_nao_ficam_ligadas_juntas(tmp_path, monkeypatch):
    st.cache_resource.clear()
    docs = tmp_path / "docs"
    docs.mkdir()
    from conftest import criar_pdf

    criar_pdf(docs / "Manual.pdf", ["Estornos em até 5 dias úteis."])
    monkeypatch.setenv("AGENTE_FINANCAS_DOCUMENTOS", str(docs))
    monkeypatch.setenv("AGENTE_FINANCAS_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    monkeypatch.setenv("GROQ_API_KEY_2", "")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    local, web_ = at.toggle(key="modo_local"), at.toggle(key="modo_web")
    assert not local.value and not web_.value          # nenhuma ligada
    at.toggle(key="modo_web").set_value(True).run()
    assert at.toggle(key="modo_web").value and not at.toggle(key="modo_local").value
    at.toggle(key="modo_local").set_value(True).run()   # liga a outra: a web desliga
    assert at.toggle(key="modo_local").value and not at.toggle(key="modo_web").value
    at.toggle(key="modo_web").set_value(True).run()
    assert at.toggle(key="modo_web").value and not at.toggle(key="modo_local").value


def test_pagina_longa_devolve_trechos_com_os_termos():
    lei = "DECRETO 6.306\n" + "\n".join(f"Art. {i}. Texto sem relação." for i in range(1, 400))
    lei += "\n§ 15. O IOF incide à alíquota adicional de trinta e oito centésimos por cento.\nArt. 999. Fim."
    saida = web.trechos_relevantes(lei, "alíquota adicional IOF", 2_000)
    assert len(saida) <= 2_000 and saida.startswith("DECRETO 6.306")
    assert "trinta e oito centésimos" in saida and "Art. 999" in saida  # linha + contexto
    assert web.trechos_relevantes("curto", "x", 2_000) == "curto"


def test_nao_reabre_a_mesma_pagina(tmp_path, monkeypatch):
    abertas: list = []
    _falsos(monkeypatch, abertas)
    from agente_financas.agente import Resposta

    a = Agente(_cfg(tmp_path / "x.db"), client=object())
    r = Resposta("", {}, [], "m")
    a._executar_web("pesquisar_web", {"consulta": "IOF"}, r)
    assert "0,38%" in a._executar_web("abrir_pagina", {"url": "https://www.gov.br/iof"}, r)
    assert a._executar_web("abrir_pagina", {"url": "https://www.gov.br/iof"}, r).startswith("Esta página já foi aberta")
    assert "0,38%" in a._executar_web("abrir_pagina", {"url": "https://www.gov.br/iof", "procurar": "art. 7"}, r)
    assert abertas == ["https://www.gov.br/iof"]  # com 'procurar' reabre, mas usa a cópia já baixada


def test_titulo_e_acentos_de_pagina_em_latin1():
    pagina = ("<html><head><meta charset='iso-8859-1'><title>Decreto nº 6306</title></head><body>"
              "<svg><title>ícone</title></svg><p>alíquota</p></body></html>").encode("latin-1")
    texto = web._decodificar(pagina, "text/html")
    leitor = web._Texto()
    leitor.feed(texto)
    assert leitor.titulo == "Decreto nº 6306" and leitor.texto() == "alíquota"


def test_troca_colchetes_do_modelo_por_parenteses():
    from agente_financas.agente import limpar_citacoes

    assert limpar_citacoes("atende 720 mil【https://www.cassi.com.br/conheca/】.") == \
        "atende 720 mil([cassi.com.br](https://www.cassi.com.br/conheca/))."
    assert limpar_citacoes("4%【DE-01.0001 – Art. 9, p. 9】") == "4%(DE-01.0001 – Art. 9, p. 9)"
    assert limpar_citacoes("x【blog.com](https://blog.com/a)【y】") == "x([blog.com](https://blog.com/a))(y)"
    assert limpar_citacoes("ok【3†L1-L4】") == "ok(3)"
    assert limpar_citacoes("sem nada (DE-07.0003, p. 3)") == "sem nada (DE-07.0003, p. 3)"
