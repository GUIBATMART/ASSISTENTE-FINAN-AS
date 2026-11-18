from pathlib import Path

import pytest
import streamlit as st
from conftest import criar_pdf
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "Assistente.py")


@pytest.fixture(autouse=True)
def _limpa_cache():
    st.cache_resource.clear()  # a configuração fica em cache entre execuções da tela


def test_tela_busca_local_sem_chave(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    criar_pdf(docs / "Manual.pdf", ["Estornos devem ser lançados em até 5 dias úteis."])
    monkeypatch.setenv("AGENTE_FINANCAS_DOCUMENTOS", str(docs))
    monkeypatch.setenv("AGENTE_FINANCAS_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY_2", "")

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert [m.value for m in at.sidebar.metric] == ["1", "1"]

    at.chat_input[0].set_value("prazo estorno").run()
    assert not at.exception
    resposta = at.chat_message[-1].markdown[0].value
    assert "**Manual**, p. 1" in resposta
    painel = at.chat_message[-1].expander[0]
    assert painel.label == "De onde veio esta informação"
    assert "Manual.pdf" in painel.markdown[0].value  # caminho do arquivo de origem
    assert (tmp_path / "dados" / "auditoria.jsonl").exists()


def test_tela_sem_documentos(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTE_FINANCAS_DOCUMENTOS", str(tmp_path / "vazia"))
    monkeypatch.setenv("AGENTE_FINANCAS_DADOS", str(tmp_path / "dados"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "Nenhum documento" in at.warning[0].value


def test_excluir_pela_lixeira(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    criar_pdf(docs / "A.pdf", ["Texto do documento A sobre reembolso."])
    criar_pdf(docs / "B.pdf", ["Texto do documento B sobre carencia."])
    monkeypatch.setenv("AGENTE_FINANCAS_DOCUMENTOS", str(docs))
    monkeypatch.setenv("AGENTE_FINANCAS_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY_2", "")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.button(key="excluir_0").click().run()
    assert not at.exception
    assert not (docs / "A.pdf").exists() and (docs / "B.pdf").exists()
    assert len(list((tmp_path / "dados" / "excluidos").glob("*_A.pdf"))) == 1
    assert [m.value for m in at.sidebar.metric][0] == "1"
