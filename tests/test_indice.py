import os
import time
from types import SimpleNamespace

from conftest import criar_pdf

from agente_financas import indice
from agente_financas.agente import Agente


def _base(tmp_path):
    docs = tmp_path / "docs"
    (docs / "sub").mkdir(parents=True)
    criar_pdf(docs / "Manual Pagamentos.pdf", [
        "MANUAL DE PAGAMENTOS\nA alçada para aprovação de pagamento acima de R$ 50.000,00\né do Gerente de Finanças.",
        "Estornos devem ser lançados em até 5 dias úteis.\nReembolso exige nota fiscal original.",
    ])
    criar_pdf(docs / "sub" / "Normativo Contabil.pdf", ["Previdência complementar: conta 2.1.3.04."])
    db = tmp_path / "dados" / "indice.db"
    return docs, db


def test_indexa_e_busca_sem_acento(tmp_path):
    docs, db = _base(tmp_path)
    res = indice.atualizar_indice(docs, db)
    assert res == {"total": 2, "atualizados": 2, "removidos": 0, "erros": 0}
    r = indice.buscar(db, "alcada aprovacao pagamento")
    assert r[0].documento == "Manual Pagamentos.pdf" and r[0].pagina == 1
    r = indice.buscar(db, "PREVIDENCIA")
    assert r[0].documento == "sub/Normativo Contabil.pdf"


def test_frase_exata_e_prefixo(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    assert indice.buscar(db, '"5 dias úteis"')[0].pagina == 2
    assert indice.buscar(db, "reembols*")[0].pagina == 2
    assert indice.buscar(db, "estorno")[0].pagina == 2  # radical: acha "Estornos"
    assert indice.montar_consulta_fts("conta 2.1.3.04") == '"2.1.3.04" OR "cont"*'
    assert indice.buscar(db, "2.1.3.04")[0].documento == "sub/Normativo Contabil.pdf"
    assert indice.buscar(db, "R$ 50.000,00")[0].pagina == 1
    assert indice.buscar(db, "3.04.2")== []  # sequência exata, não dígitos soltos
    assert indice.buscar(db, "de que para") == []  # só stopwords
    assert indice.buscar(db, 'aspas "soltas') is not None  # não quebra o FTS


def test_reindexa_so_alterados_e_remove_apagados(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    assert indice.atualizar_indice(docs, db)["atualizados"] == 0
    alvo = docs / "Manual Pagamentos.pdf"
    criar_pdf(alvo, ["Novo texto sobre glosa."])
    os.utime(alvo, (time.time() + 5, time.time() + 5))
    assert indice.atualizar_indice(docs, db)["atualizados"] == 1
    assert indice.buscar(db, "estornos") == []
    (docs / "sub" / "Normativo Contabil.pdf").unlink()
    assert indice.atualizar_indice(docs, db)["removidos"] == 1


def test_resolver_documento_pelo_nome(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    assert indice.resolver_documento(db, "Normativo Contabil.pdf") == "sub/Normativo Contabil.pdf"
    assert indice.resolver_documento(db, "normativo contabil") == "sub/Normativo Contabil.pdf"
    assert indice.resolver_documento(db, "inexistente") is None


# ---------------------------------------------------------------------------- cabeçalho dos normativos
CABECALHO = ("Gestão de Produtos e Canais DE-07.0003\nRPA - REGULAMENTO DO PLANO DE ASSOCIADOS\n"
             "Aprovação: 05/10/2026 Validade: 05/10/2027 Versão: 16 Pg: 1 / 40\nCAPÍTULO I – DO OBJETO\n"
             "Art. 1º - O presente Regulamento tem por objeto disciplinar o Plano de Associados.")


def test_extrai_cabecalho_e_marca_vencido(tmp_path):
    assert indice.extrair_cabecalho(CABECALHO) == {
        "aprovacao": "05/10/2026", "validade": "05/10/2027", "versao": "16",
        "titulo": "RPA - REGULAMENTO DO PLANO DE ASSOCIADOS", "codigo": "DE-07.0003"}
    docs = tmp_path / "docs"
    docs.mkdir()
    criar_pdf(docs / "reg.pdf", [CABECALHO])
    criar_pdf(docs / "velho.pdf", [CABECALHO.replace("DE-07.0003", "DE-01.0001").replace("05/10/2027", "29/10/2020")])
    db = tmp_path / "i.db"
    indice.atualizar_indice(docs, db)
    d = indice.por_caminho(db)
    assert d["reg.pdf"].nome == "DE-07.0003 – RPA - REGULAMENTO DO PLANO DE ASSOCIADOS"
    assert d["reg.pdf"].detalhes == "versão 16 · aprovação 05/10/2026 · validade 05/10/2027"
    assert not d["reg.pdf"].vencido and d["velho.pdf"].vencido
    assert indice.resolver_documento(db, "DE-01.0001") == "velho.pdf"


def test_nome_legivel_de_arquivo_baixado():
    assert indice.nome_legivel_arquivo("Estatuto_20Jur_EDdico_202019_SDC.pdf") == "Estatuto Jurídico 2019_SDC"


# ---------------------------------------------------------------------------- agente com IA simulada (Groq)
def _chamada(id_, nome, args):
    return SimpleNamespace(id=id_, function=SimpleNamespace(name=nome, arguments=args))


def _resp(conteudo, chamadas=None, fim="stop"):
    msg = SimpleNamespace(content=conteudo, tool_calls=chamadas)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=fim)],
                           usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5))


class ClienteFalso:
    """Simula a Groq: 1ª resposta pede busca + leitura; 2ª responde com texto."""

    def __init__(self, respostas):
        self.chamadas = []
        self.respostas = respostas
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.chamadas.append({**kw, "messages": list(kw["messages"])})
        return self.respostas[len(self.chamadas) - 1]


def _cfg(db):
    return SimpleNamespace(caminho_indice=db, modelo="m", esforco="medium", max_passos=5)


def test_laco_do_agente(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    cli = ClienteFalso([
        _resp("", [_chamada("t1", "buscar_documentos", '{"consulta": "alçada pagamento"}'),
                   _chamada("t2", "ler_paginas", '{"documento": "Manual Pagamentos.pdf", "pagina_inicial": 1}')],
              "tool_calls"),
        _resp("Gerente de Finanças (Manual Pagamentos, p. 1)"),
    ])
    hist: list = []
    vistos = []
    r = Agente(_cfg(db), client=cli).responder(hist, "Quem aprova pagamento grande?", lambda n, e: vistos.append(n))
    assert "Gerente" in r.texto and "Atenção" not in r.texto
    assert vistos == ["buscar_documentos", "buscar_documentos", "ler_paginas"]  # 1ª = busca automática
    assert r.fontes["Manual Pagamentos.pdf"].paginas == {1}
    enviadas = cli.chamadas[1]["messages"]
    assert enviadas[0]["role"] == "system"
    assert [m["tool_call_id"] for m in enviadas if m["role"] == "tool"] == ["t1", "t2"]
    assert "50.000,00" in enviadas[-1]["content"]
    # histórico guarda só pergunta e resposta (sem as consultas, para economizar tokens)
    assert [m["role"] for m in hist] == ["user", "assistant"]


def test_salvar_pdfs_pelo_app(tmp_path):
    origem = tmp_path / "o.pdf"
    criar_pdf(origem, ["Regra nova sobre glosa de prestadores."])
    pdf = origem.read_bytes()
    pasta = tmp_path / "docs"
    res = indice.salvar_pdfs(pasta, [("Nova Regra.pdf", pdf), ("falso.pdf", b"nao sou pdf"), ("planilha.xlsx", b"x")])
    assert res["adicionados"] == ["Nova Regra.pdf"] and res["invalidos"] == ["falso.pdf", "planilha.xlsx"]
    assert indice.salvar_pdfs(pasta, [("Nova Regra.pdf", pdf)])["ja_existiam"] == ["Nova Regra.pdf"]
    assert indice.salvar_pdfs(pasta, [("Nova Regra.pdf", pdf)], substituir=True)["substituidos"] == ["Nova Regra.pdf"]
    assert indice.salvar_pdfs(pasta, [("..\\..\\fora.pdf", pdf)])["adicionados"] == ["fora.pdf"]  # não sai da pasta
    assert (pasta / "fora.pdf").exists() and not (tmp_path / "fora.pdf").exists()
    assert sorted(p.name for p in pasta.iterdir()) == ["Nova Regra.pdf", "fora.pdf"]  # sem .tmp sobrando


def test_excluir_documento_guarda_copia(tmp_path):
    import pytest

    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    lixo = tmp_path / "excluidos"
    destino = indice.excluir_documento(docs, db, "sub/Normativo Contabil.pdf", lixo)
    assert not (docs / "sub" / "Normativo Contabil.pdf").exists() and destino.exists()
    assert [d.documento for d in indice.listar(db)] == ["Manual Pagamentos.pdf"]
    assert indice.buscar(db, "previdencia") == []
    with pytest.raises(ValueError):
        indice.excluir_documento(docs, db, "../fora.pdf", lixo)


def test_registra_uso_do_dia(tmp_path):
    from agente_financas.agente import Resposta, ler_uso, registrar_uso

    arq = tmp_path / "uso.json"
    r = Resposta(texto="", fontes={}, buscas=[], modelo="m", tokens_entrada=100, tokens_saida=20)
    registrar_uso(arq, r, {"limite_pedidos": 1000, "restantes_pedidos": 990})
    uso = registrar_uso(arq, r, None)  # sem cabeçalho: mantém o último limite conhecido
    assert uso["perguntas"] == 2 and uso["tokens"] == 240 and uso["restantes_pedidos"] == 990
    assert ler_uso(arq) == uso


def test_avisa_quando_responde_sem_ler_pagina(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    cli = ClienteFalso([
        _resp("", [_chamada("t1", "buscar_documentos", '{"consulta": "glosa"}')], "tool_calls"),
        _resp("Acho que é 10 dias."),
    ])
    r = Agente(_cfg(db), client=cli).responder([], "Prazo de glosa?")
    assert "não leu nenhuma página" in r.texto


def test_argumento_invalido_vira_erro_para_o_modelo(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    cli = ClienteFalso([_resp("", [_chamada("t1", "ler_paginas", "{quebrado")], "tool_calls"), _resp("ok")])
    Agente(_cfg(db), client=cli).responder([], "x")
    assert cli.chamadas[1]["messages"][-1]["content"].startswith("Erro ao executar ler_paginas")


def test_remove_cabecalho_repetido_da_busca(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    criar_pdf(docs / "reg.pdf", [CABECALHO, CABECALHO.replace("Pg: 1", "Pg: 2").split("CAPÍTULO")[0] + "Art. 2º Texto sobre glosa."])
    db = tmp_path / "i.db"
    indice.atualizar_indice(docs, db)
    achados = indice.buscar(db, "regulamento plano associados")
    assert [a.pagina for a in achados] == [1]  # só a página que fala disso no corpo, não o cabeçalho
    assert indice.por_caminho(db)["reg.pdf"].codigo == "DE-07.0003"  # o cabeçalho continua guardado


def test_enxugar_omite_resultados_antigos():
    from agente_financas.agente import OMITIDO, enxugar, estimar_tokens

    msgs = [{"role": "system", "content": "s"}] + [{"role": "tool", "tool_call_id": str(i), "content": "x" * 6000} for i in range(4)]
    enxugar(msgs, limite=4000)
    assert estimar_tokens(msgs) <= 4000
    assert msgs[1]["content"] == OMITIDO and msgs[-1]["content"] == "x" * 6000  # o último fica


def test_busca_automatica_e_ultima_rodada_sem_ferramentas(tmp_path):
    docs, db = _base(tmp_path)
    indice.atualizar_indice(docs, db)
    cli = ClienteFalso([_resp("Não encontrei essa informação.")])
    cfg = SimpleNamespace(caminho_indice=db, modelo="m", esforco="medium", max_passos=1)
    r = Agente(cfg, client=cli).responder([], "Qual a alçada de pagamento?")
    enviada = cli.chamadas[0]
    assert "tools" not in enviada  # última (e única) rodada vai sem ferramentas
    assert "Busca automática" in enviada["messages"][1]["content"]
    assert "50.000,00" in enviada["messages"][1]["content"] or "alçada" in enviada["messages"][1]["content"].lower()
    assert "Atenção" not in r.texto  # "não encontrei" não leva o aviso de não confirmada