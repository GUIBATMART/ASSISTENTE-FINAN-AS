"""Assistente de Finanças - CASSI (tela de conversa).

Rodar: iniciar.bat  (ou: .venv\\Scripts\\python -m streamlit run app\\Assistente.py)
"""
from __future__ import annotations

import getpass
import os
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

import groq  # noqa: E402
import streamlit as st  # noqa: E402

from agente_financas import indice  # noqa: E402
from agente_financas.agente import Agente, ler_uso, registrar_auditoria, registrar_uso  # noqa: E402
from agente_financas.config import carregar_config  # noqa: E402

AZUL = "#2B4592"  # azul da logo CASSI (mesmo do app Verificação INSS)
LOGO = RAIZ / "app" / "static" / "logo_cassi.png"
FAVICON = RAIZ / "app" / "static" / "favicon.png"

EXEMPLOS = [  # perguntas que os documentos atuais respondem (troque quando a base mudar)
    "Qual a contribuição mensal do associado?",
    "Como funciona a coparticipação?",
    "Quais são os prazos de carência?",
]


@st.cache_resource
def config():
    return carregar_config()


cfg = config()


@st.cache_resource
def ips_desta_maquina() -> set[str]:
    try:
        return set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        return set()


# Acesso pela rede (iniciar_rede.bat): quem abre de outro computador só consulta.
# Incluir/excluir documentos fica só para quem está nesta máquina, e a auditoria
# registra o IP de quem acessou (o usuário do Windows aqui é sempre o dono da máquina).
def _cabecalho(nome: str) -> str | None:
    try:
        v = st.context.headers.get(nome)
    except Exception:
        return None
    return v if isinstance(v, str) and v else None


IP_VISITANTE = st.context.ip_address
IP_VISITANTE = IP_VISITANTE if isinstance(IP_VISITANTE, str) else None  # None = localhost (e nos testes)
# Pelo túnel (Cloudflare) a conexão chega como localhost; o IP real vem no cabeçalho.
VIA_TUNEL = _cabecalho("Cf-Connecting-Ip") or _cabecalho("X-Forwarded-For")
if VIA_TUNEL:
    IP_VISITANTE = VIA_TUNEL.split(",")[0].strip()
LOCAL = not VIA_TUNEL and (IP_VISITANTE is None or IP_VISITANTE in ips_desta_maquina())
# iniciar_tunel.bat liga este modo: com o app exposto na internet, todos (inclusive
# quem está nesta máquina) entram com senha e só consultam.
if os.getenv("AGENTE_FINANCAS_MODO_PUBLICO") == "1":
    LOCAL = False
USUARIO = getpass.getuser() if LOCAL else f"rede:{IP_VISITANTE}"
PODE_EDITAR = LOCAL and cfg.pode_adicionar(getpass.getuser())

# ---------------------------------------------------------------------------- cabeçalho
st.set_page_config(page_title="Assistente de Finanças · CASSI", layout="centered",
                   page_icon=str(FAVICON) if FAVICON.exists() else None)
if LOGO.exists():
    st.logo(str(LOGO), size="large")
st.markdown(
    "<style>[data-testid='stAlertContainer']{border:1px solid currentColor;}"
    "[data-testid='stMainBlockContainer']{padding-top:2rem;}"
    # Logo um pouco maior que o tamanho "large" do Streamlit (32px).
    "[data-testid='stSidebarLogo'],[data-testid='stHeaderLogo']{height:2.6rem;max-width:none;}"
    # Menos espaço entre a logo e a primeira linha da barra lateral.
    "[data-testid='stSidebarUserContent']{padding-top:0;}"
    "[data-testid='stSidebarUserContent'] [data-testid='stVerticalBlock']>div:first-child hr{margin-top:.25rem;}"
    f"[data-testid='stMetric']{{border:1px solid #d9dce3;border-radius:.6rem;padding:.6rem .9rem;background:#fafbfc;}}"
    f"[data-testid='stMetricValue']{{font-size:1.5rem;color:{AZUL};}}"
    f"[data-testid='stChatMessageAvatarAssistant']{{background:{AZUL};}}"
    ".fonte{font-size:.85rem;color:#52514e;}"
    # Etiqueta discreta de documento vencido (no lugar do quadro grande do st.warning).
    ".vencido{display:inline-block;font-size:.72rem;font-weight:600;color:#8a5a00;background:#fff4d6;"
    "border:1px solid #f0d58c;border-radius:.4rem;padding:0 .4rem;margin-left:.3rem;vertical-align:middle;}"
    # Rodapé fixo, discreto (mesmo estilo do app Verificação INSS).
    ".rodape{position:fixed;bottom:0;left:0;right:0;text-align:right;"
    "padding:.3rem 1.5rem;font-size:.75rem;color:#8a8f99;background:#ffffffe6;z-index:1000;}"
    "[data-testid='stMainBlockContainer']{padding-bottom:3rem;}"
    # A caixa de pergunta fica presa embaixo e cobria o rodapé: sobe um pouco para ele aparecer.
    "[data-testid='stBottomBlockContainer']{padding-bottom:2.2rem;}</style>"
    "<div class='rodape'>Desenvolvido por Guilherme Batista Martins (Cast)</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------- senha (acesso remoto)
# Quem acessa de outro computador (rede ou túnel) precisa da senha APP_SENHA do .env.
# Sem APP_SENHA configurada, o acesso remoto fica bloqueado.
if not LOCAL and not st.session_state.get("_autenticado"):
    import hmac

    senha_app = os.getenv("APP_SENHA", "")
    st.title("Assistente de Finanças")
    if not senha_app:
        st.error("Acesso remoto não liberado nesta máquina.")
        st.stop()
    with st.form("login"):
        digitada = st.text_input("Senha de acesso", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            tentativas = st.session_state.get("_tentativas", 0) + 1
            st.session_state["_tentativas"] = tentativas
            if tentativas > 5:
                st.error("Muitas tentativas. Feche a página e tente mais tarde.")
            elif hmac.compare_digest(digitada.encode(), senha_app.encode()):
                st.session_state["_autenticado"] = True
                st.rerun()
            else:
                st.error("Senha incorreta.")
    st.stop()

# ---------------------------------------------------------------------------- índice
def atualizar_indice() -> None:
    barra = st.sidebar.progress(0.0, text="Lendo documentos...")
    try:
        res = indice.atualizar_indice(
            cfg.pasta_documentos, cfg.caminho_indice,
            ao_progredir=lambda i, n, nome: barra.progress(i / n, text=f"{i}/{n} · {Path(nome).name}"),
        )
        st.session_state["_aviso_indice"] = (
            f"{res['total']} documento(s) · {res['atualizados']} lido(s) agora · {res['removidos']} removido(s)"
            + (f" · {res['erros']} com erro" if res["erros"] else "")
        )
    except FileNotFoundError as e:
        st.session_state["_aviso_indice"] = str(e)
    finally:
        barra.empty()


if "_indice_verificado" not in st.session_state:  # 1x por sessão: pega PDFs novos
    st.session_state["_indice_verificado"] = True
    if cfg.pasta_documentos.exists():
        atualizar_indice()

docs = indice.listar(cfg.caminho_indice) if cfg.caminho_indice.exists() else []

# ---------------------------------------------------------------------------- barra lateral
with st.sidebar:
    st.divider()  # linha entre a logo e os botões
    usar_ia = cfg.tem_chave_api
    usar_web = False
    if cfg.tem_chave_api:
        # As duas opções não ficam ligadas ao mesmo tempo: ligar uma desliga a outra.
        def _so_uma(ligada: str, outra: str) -> None:
            if st.session_state.get(ligada):
                st.session_state[outra] = False

        usar_ia = not st.toggle("Busca local (sem IA)", key="modo_local",
                                on_change=_so_uma, args=("modo_local", "modo_web"), help=(
            "Mostra os trechos dos documentos sem enviar nada para a IA. "
            "Útil para conferir onde um termo aparece."))
        if cfg.web_habilitada:
            usar_web = st.toggle("Pesquisa na web (multiagente)", key="modo_web",
                                 on_change=_so_uma, args=("modo_web", "modo_local"), help=(
                "Se a resposta não estiver nos documentos, um segundo agente pesquisa na internet "
                "(DuckDuckGo) e mostra os links usados. Só os termos de busca saem para a internet, "
                "sem dados pessoais; os trechos dos documentos internos não.")) and usar_ia
    else:
        st.info("Modo **Busca local**: sem GROQ_API_KEY no .env. Os documentos não saem desta máquina.")

    if st.button("Nova conversa", type="primary", width="stretch"):
        for k in ("conversa", "historico_api"):
            st.session_state.pop(k, None)
        st.rerun()

    st.divider()
    st.subheader("Base de documentos")
    c1, c2 = st.columns(2)
    c1.metric("Documentos", len(docs))
    c2.metric("Páginas", sum(d.paginas for d in docs))
    if st.button("Atualizar base", width="stretch",
                 help="Lê PDFs novos ou alterados na pasta de documentos."):
        atualizar_indice()
        st.rerun()
    if aviso := st.session_state.pop("_aviso_indice", None):
        st.caption(aviso)

    if PODE_EDITAR:  # mesma permissão vale para excluir
        with st.expander("Adicionar documento", expanded=bool(st.session_state.get("_envio"))):
            n = st.session_state.setdefault("_upload_n", 0)  # trocar a chave limpa o campo após enviar
            enviados = st.file_uploader("PDFs para incluir na base", type=["pdf"], accept_multiple_files=True,
                                        key=f"upload_{n}", label_visibility="collapsed")
            substituir = st.checkbox("Substituir se já existir arquivo com o mesmo nome", key=f"subst_{n}")
            if enviados and st.button("Incluir na base", type="primary", width="stretch"):
                res = indice.salvar_pdfs(cfg.pasta_documentos, [(a.name, a.getvalue()) for a in enviados], substituir)
                if res["adicionados"] or res["substituidos"]:
                    atualizar_indice()
                st.session_state["_envio"] = res
                st.session_state["_upload_n"] = n + 1
                st.rerun()
            if res := st.session_state.pop("_envio", None):
                if ok := res["adicionados"] + res["substituidos"]:
                    st.success(f"{len(ok)} documento(s) incluído(s): " + ", ".join(ok))
                if res["ja_existiam"]:
                    st.warning("Já existiam (não alterados): " + ", ".join(res["ja_existiam"])
                               + ". Marque 'Substituir' para trocar.")
                if res["invalidos"]:
                    st.error("Não é um PDF válido: " + ", ".join(res["invalidos"]))
                if res["sem_texto"]:
                    st.warning("Sem texto legível (escaneado?): " + ", ".join(res["sem_texto"])
                               + ". A busca não vai enxergar o conteúdo.")

    problemas =[d for d in docs if d.erro or (d.paginas and d.paginas_sem_texto == d.paginas)]
    pode_editar = PODE_EDITAR
    with st.expander(f"Lista de documentos ({len(docs)})",
                     expanded="_excluido" in st.session_state):
        if excluido := st.session_state.pop("_excluido", None):
            st.success(f"Excluído: {excluido}. O arquivo foi guardado em dados\\excluidos.")
        for i, d in enumerate(docs):
            selo = "<span class='vencido'>vencido</span>" if d.vencido else ""
            det = (d.detalhes or "").replace(" (VENCIDO)", "")
            texto, lixo = st.columns([6, 1], vertical_alignment="top") if pode_editar else (st.container(), None)
            texto.markdown(f"<div class='fonte'><b>{d.nome}</b>{selo}<br>{det} · {d.paginas} p.</div>",
                           unsafe_allow_html=True)
            if lixo is not None:
                with lixo.popover("", icon=":material/delete:", type="tertiary", help="Excluir documento"):
                    st.markdown(f"Excluir **{d.nome}** da base?")
                    st.caption("Remove só a cópia que está na base do app (pasta documentos do app); "
                               "ela fica guardada em dados\\excluidos.")
                    if st.button("Excluir", type="primary", key=f"excluir_{i}"):
                        indice.excluir_documento(cfg.pasta_documentos, cfg.caminho_indice,
                                                 d.documento, cfg.pasta_excluidos)
                        st.session_state["_excluido"] = d.nome
                        st.rerun()
    if problemas:
        with st.expander(f"Atenção: {len(problemas)} sem texto legível"):
            st.caption("PDF escaneado (imagem) ou protegido: a busca não enxerga o conteúdo. "
                       "Peça a versão digital ou passe OCR.")
            for d in problemas:
                st.markdown(f"<div class='fonte'>{d.documento}</div>", unsafe_allow_html=True)

    st.divider()
    painel_uso = st.empty()  # preenchido abaixo e atualizado depois de cada resposta


def desenhar_uso(uso: dict | None) -> None:
    """Barra com o uso da chave da IA hoje (pedidos restantes informados pela própria Groq)."""
    with painel_uso.container():
        st.markdown("**Uso da chave de IA hoje**")
        if not cfg.tem_chave_api:
            st.caption("Sem chave configurada.")
            return
        if not uso or "limite_pedidos" not in uso:
            st.progress(0.0)
            st.caption("Nenhuma consulta à IA hoje.")
            return
        limite, restantes = uso["limite_pedidos"], uso["restantes_pedidos"]
        usados = max(0, limite - restantes)
        st.progress(min(1.0, usados / limite) if limite else 0.0)
        chaves = len(cfg.chaves_api)
        em_uso = f" · chave {uso.get('chave_ativa', 1)} de {chaves}" if chaves > 1 else ""
        st.caption(f"{usados:,} de {limite:,} pedidos · {uso.get('perguntas', 0)} pergunta(s) · "
                   f"{uso.get('tokens', 0):,} tokens{em_uso}".replace(",", "."))


desenhar_uso(ler_uso(cfg.caminho_uso))

# ---------------------------------------------------------------------------- conversa
st.title("Assistente de Finanças")
st.caption("Finanças · regras, normativos e procedimentos internos")

if not docs:
    st.warning(
        f"Nenhum documento na base. Coloque os PDFs em `{cfg.pasta_documentos}` "
        "(ou mude a pasta em `config/config.toml`) e clique em **Atualizar base**."
    )
    st.stop()

conversa: list[dict] = st.session_state.setdefault("conversa", [])  # o que aparece na tela
historico_api: list[dict] = st.session_state.setdefault("historico_api", [])  # o que vai para a IA


por_caminho = {d.documento: d for d in docs}


def mostrar_fontes(fontes: dict[str, list[int]], links: dict[str, str] | None = None) -> None:
    """Painel com as páginas que o assistente REALMENTE leu (registro das ferramentas,
    não o que o texto da resposta diz)."""
    if not fontes and not links:
        return
    with st.expander("De onde veio esta informação", expanded=True):
        if links:
            st.markdown("**Na web** <span class='vencido'>fonte externa</span>", unsafe_allow_html=True)
            for url, titulo in links.items():
                site = url.split("/")[2] if url.count("/") >= 2 else url
                st.markdown(f"[{titulo or site}]({url})  \n<span class='fonte'>{site}</span>",
                            unsafe_allow_html=True)
            if fontes:
                st.markdown("**Nos documentos internos**")
        for caminho, pags in fontes.items():
            d = por_caminho.get(caminho)
            nome = d.nome if d else caminho
            det = (d.detalhes if d else "").replace(" (VENCIDO)", "")
            selo = (f"<span class='vencido' title='Validade vencida em {d.validade}. Confirme se há versão mais recente.'>"
                    "vencido</span>") if d and d.vencido else ""
            st.markdown(f"**{nome}** · p. {', '.join(map(str, pags))}{selo}  \n"
                        f"<span class='fonte'>{det}<br>Arquivo: {Path(caminho).name}</span>",
                        unsafe_allow_html=True)


for m in conversa:
    with st.chat_message(m["papel"]):
        st.markdown(m["texto"])
        mostrar_fontes(m.get("fontes", {}), m.get("links"))

pergunta = None
if not conversa:
    st.markdown("**Exemplos de pergunta**")
    for col, ex in zip(st.columns(len(EXEMPLOS)), EXEMPLOS):
        if col.button(ex, width="stretch"):
            pergunta = ex

pergunta = st.chat_input("Pergunte sobre uma regra ou procedimento...") or pergunta
if not pergunta:
    st.stop()

conversa.append({"papel": "user", "texto": pergunta})
with st.chat_message("user"):
    st.markdown(pergunta)

usuario = USUARIO
with st.chat_message("assistant"):
    if not usar_ia:  # ------------------------------------------------ busca local
        achados = indice.buscar(cfg.caminho_indice, pergunta, 10)
        if achados:
            def ref(a):
                d = por_caminho.get(a.documento)
                return (f"**{d.nome}**, p. {a.pagina}" + (f" · {d.detalhes}" if d.detalhes else "")) if d else f"**{a.documento}**, p. {a.pagina}"
            texto = "**Trechos encontrados** (busca local, sem IA):\n\n" + "\n\n".join(
                f"{ref(a)}\n> {a.trecho.replace(chr(10), ' ')}" for a in achados)
        else:
            texto = "Nenhum trecho encontrado. Tente outras palavras ou \"frase exata\" entre aspas."
        st.markdown(texto)
        fontes = {}
        for a in achados:
            fontes.setdefault(a.documento, []).append(a.pagina)
        fontes = {c: sorted(set(p)) for c, p in fontes.items()}
        mostrar_fontes(fontes)
        conversa.append({"papel": "assistant", "texto": texto, "fontes": fontes})
        if cfg.registrar_perguntas:
            registrar_auditoria(cfg.caminho_auditoria, usuario, pergunta, None, "busca_local")
        st.stop()

    # ------------------------------------------------------------------- IA
    erro = None
    with st.status("Consultando os documentos...", expanded=False) as status:
        def ao_usar(nome: str, entrada: dict) -> None:
            if nome == "buscar_documentos":
                status.write(f"Buscando: *{entrada.get('consulta', '')}*")
            elif nome == "ler_paginas":
                ini = entrada.get("pagina_inicial")
                fim = entrada.get("pagina_final") or ini
                status.write(f"Lendo {entrada.get('documento', '')}, p. {ini}" + (f"–{fim}" if fim != ini else ""))
            elif nome == "listar_documentos":
                status.write("Listando documentos")
            elif nome == "_inicio_web":
                status.update(label="Não achei nos documentos. Pesquisando na web...")
            elif nome == "pesquisar_web":
                status.write(f"Pesquisando na web: *{entrada.get('consulta', '')}*")
            elif nome == "abrir_pagina":
                url = str(entrada.get("url", ""))
                status.write(f"Abrindo {url.split('/')[2] if url.count('/') >= 2 else url}")

        agente = Agente(cfg)
        try:
            r = agente.responder(historico_api, pergunta, ao_usar, web=usar_web)  # em erro, o histórico não muda
            status.update(label="Consulta concluída", state="complete")
        except Exception as e:
            status.update(label="Erro na consulta", state="error")
            if isinstance(e, groq.AuthenticationError):
                erro = "Chave da IA inválida. Confira GROQ_API_KEY no arquivo .env."
            elif isinstance(e, groq.PermissionDeniedError):
                erro = "A chave da IA não tem permissão para este modelo ou recurso."
            elif isinstance(e, groq.RateLimitError):
                erro = "Limite de uso da IA atingido. Aguarde um minuto e tente de novo."
            elif isinstance(e, groq.APIConnectionError):
                erro = "Sem conexão com a IA (rede ou proxy corporativo). Use a Busca local enquanto isso."
            elif isinstance(e, groq.APIStatusError) and e.status_code == 413:
                erro = "Pergunta grande demais para o limite da IA. Clique em Nova conversa e pergunte de novo."
            elif isinstance(e, groq.APIStatusError):
                erro = f"Erro da IA ({e.status_code}): {e.message}"
            else:
                erro = f"Erro inesperado: {e}"

    if erro:  # fora do quadro de status, para a mensagem ficar visível
        conversa.pop()  # a pergunta volta a poder ser feita
        st.error(erro)
        st.stop()

    desenhar_uso(registrar_uso(cfg.caminho_uso, r, agente.limite))
    fontes = {d: sorted(f.paginas) for d, f in r.fontes.items()}
    st.markdown(r.texto)
    mostrar_fontes(fontes, r.links)
    conversa.append({"papel": "assistant", "texto": r.texto, "fontes": fontes, "links": dict(r.links)})
    if cfg.registrar_perguntas:
        registrar_auditoria(cfg.caminho_auditoria, usuario, pergunta, r, "ia_web" if usar_web else "ia")
