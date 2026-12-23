"""Solzinho - Assistente de Finanças - CASSI (tela de conversa).

Rodar: iniciar.bat  (ou: .venv\\Scripts\\python -m streamlit run app\\Assistente.py)
"""
from __future__ import annotations

import getpass
import os
import socket
import sys
from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

import json  # noqa: E402

import groq  # noqa: E402
import streamlit as st  # noqa: E402

from agente_financas import acesso, indice, voz  # noqa: E402
from agente_financas.agente import Agente, ler_uso, registrar_auditoria, registrar_uso  # noqa: E402
from agente_financas.config import carregar_config  # noqa: E402

AZUL = "#2B4592"  # azul da logo CASSI (mesmo do app Verificação INSS)
LOGO = RAIZ / "app" / "static" / "logo_cassi.png"
FAVICON = RAIZ / "app" / "static" / "favicon.png"
# Solzinho, o mascote: é ele quem responde (avatar das respostas; vivo no canto da tela).
# Avatar das falas do Solzinho na conversa: o ícone do app (quadrado azul CASSI arredondado), versão colorida.
# A versão "Linha branca" fica em solzinho_icone_branco.png.
SOLZINHO = RAIZ / "app" / "static" / "solzinho_icone.png"
if not SOLZINHO.exists():
    SOLZINHO = RAIZ / "app" / "static" / "solzinho.png"
AVATAR = str(SOLZINHO) if SOLZINHO.exists() else None
NOME_APP = "Solzinho - Assistente de Finanças"
# Solzinho vivo (canto da tela, modo conversa por voz): script e quadros em app/static/solzinho_vivo,
# servidos pelo Streamlit em /app/static/ (enableStaticServing no .streamlit/config.toml).
SOL_VIVO_JS = RAIZ / "app" / "static" / "solzinho_vivo" / "vivo.js"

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
# Hospedado com HTTPS (Hugging Face): o navegador libera o microfone também para quem acessa de fora.
MIC_REMOTO = os.getenv("AGENTE_FINANCAS_MIC_REMOTO") == "1"
USUARIO = getpass.getuser() if LOCAL else f"rede:{IP_VISITANTE}"
PODE_EDITAR = LOCAL and cfg.pode_adicionar(getpass.getuser())

# ---------------------------------------------------------------------------- cabeçalho
st.set_page_config(page_title=f"{NOME_APP} · CASSI", layout="centered",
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
    # Convite da tela vazia ("Faça uma pergunta").
    ".aviso-inicio{margin:.4rem 0 0;max-width:40rem;text-align:left;color:#52514e;font-size:1.05rem;line-height:1.5;"
    "border:1px dashed #c9cfe0;border-radius:16px;padding:1.4rem 1.6rem;background:#f7f9fd;}"
    f".aviso-inicio .ai-titulo{{color:{AZUL};font-size:1.45rem;font-weight:700;margin-bottom:.4rem;}}"
    ".fonte{font-size:.85rem;color:#52514e;}"
    # Tabelas e textos longos da resposta ficam dentro da conversa: as células quebram a linha
    # (antes a tabela passava da borda da tela) e, se ainda assim não couber, rola só a tabela.
    "[data-testid='stChatMessageContent']{min-width:0;max-width:100%;overflow-wrap:break-word;}"
    "[data-testid='stChatMessageContent'] [data-testid='stMarkdownContainer']{max-width:100%;overflow-x:auto;}"
    "[data-testid='stChatMessageContent'] table{width:100%;max-width:100%;table-layout:auto;}"
    "[data-testid='stChatMessageContent'] th,[data-testid='stChatMessageContent'] td{white-space:normal!important;"
    "overflow-wrap:anywhere;word-break:normal;vertical-align:top;min-width:7.5em;}"
    "[data-testid='stChatMessageContent'] pre{white-space:pre-wrap;}"
    # Etiqueta discreta de status (vencido, sem texto, erro), no lugar do quadro grande do st.warning.
    ".vencido{display:inline-block;font-size:.72rem;font-weight:600;color:#8a5a00;background:#fff4d6;"
    "border:1px solid #f0d58c;border-radius:.4rem;padding:0 .4rem;margin-left:.3rem;vertical-align:middle;}"
    # Rodapé fixo, discreto (mesmo estilo do app Verificação INSS).
    ".rodape{position:fixed;bottom:0;left:0;right:0;text-align:right;"
    "padding:.3rem 1.5rem;font-size:.75rem;color:#8a8f99;background:#ffffffe6;z-index:1000;}"
    "[data-testid='stMainBlockContainer']{padding-bottom:3rem;}"
    # A caixa de pergunta fica presa embaixo e cobria o rodapé: sobe um pouco para ele aparecer.
    "[data-testid='stBottomBlockContainer']{padding-bottom:2.2rem;}"
    # Campo escondido que recebe o áudio do microfone do Solzinho: some já no primeiro desenho da tela
    # (antes ficava visível até o script do Solzinho carregar).
    "[class*='st-key-sol_mic']{display:none!important;}"
    # Streamlit Cloud: esconde os botões "Fork" e GitHub da barra de cima (o menu e a barra lateral continuam).
    "[data-testid='stToolbarActions'],[data-testid='stToolbarActionButton'],.stToolbarActions{display:none!important;}"
    # Celular: título e convite menores; o título não passa por baixo do Solzinho do canto.
    "@media (max-width:640px){"
    "h1{font-size:1.65rem!important;line-height:1.2!important;padding-right:84px;margin-top:1.8rem!important;}"
    ".aviso-inicio{padding:1rem 1.1rem;font-size:.98rem;}"
    ".aviso-inicio .ai-titulo{font-size:1.2rem;}"
    # O Streamlit Cloud põe o selo dele no canto de baixo: caixa de pergunta e rodapé sobem para não ficar por baixo.
    ".rodape{text-align:left;padding:.3rem 1rem;bottom:2.6rem;background:transparent;}"
    "[data-testid='stBottomBlockContainer']{padding-bottom:4.6rem;}"
    # Avisos "Running..." / "Stop" / "Connecting..." do Streamlit: no cabeçalho, na altura do logo, à esquerda do Solzinho.
    "[data-testid='stStatusWidget'],[data-testid='stConnectionStatus']{position:fixed!important;top:22px;right:96px;"
    "left:auto!important;z-index:1000001;}"
    # Faixa do cabeçalho (logo da CASSI e botão da barra lateral) mais grossa, sem mudar o lugar das coisas.
    "[data-testid='stHeader']{height:4.6rem!important;min-height:4.6rem!important;}}</style>"
    "<div class='rodape'>Desenvolvido por Guilherme Batista Martins (Cast)</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------- senha (acesso remoto)
# Quem acessa de outro computador (rede ou túnel) precisa da senha APP_SENHA do .env.
# Sem APP_SENHA configurada, o acesso remoto fica bloqueado.
# Depois da senha certa, o navegador guarda um cookie de acesso (7 dias): o F5 não pede a senha de novo.
if not LOCAL and not st.session_state.get("_autenticado"):
    try:
        if acesso.valido(os.getenv("APP_SENHA", ""), st.context.cookies.get(acesso.COOKIE)):
            st.session_state["_autenticado"] = True
    except Exception:
        pass
if not LOCAL and not st.session_state.get("_autenticado"):
    import hmac

    senha_app = os.getenv("APP_SENHA", "")
    st.title(NOME_APP)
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
                st.session_state["_gravar_acesso"] = acesso.gerar(senha_app)
                st.rerun()
            else:
                st.error("Senha incorreta.")
    # Solzinho vivo embaixo do quadro de senha (flutua, pisca, sorri e boceja).
    SOL_SENHA = RAIZ / "app" / "static" / "solzinho_vivo" / "senha.html"
    if SOL_SENHA.exists():
        st.html(SOL_SENHA.read_text(encoding="utf-8"), unsafe_allow_javascript=True)
    st.stop()
if token := st.session_state.pop("_gravar_acesso", None):
    st.html(f"<script>document.cookie='{acesso.COOKIE}={token}; Max-Age={acesso.DIAS * 86400}; Path=/; SameSite=Lax'"
            "+(location.protocol==='https:'?'; Secure':'');</script>", unsafe_allow_javascript=True)


# ---------------------------------------------------------------------------- Solzinho vivo
# Versão hospedada: a fala vem pronta do servidor na voz Antônio (a mesma do Edge), para Safari e
# celular não usarem a voz feminina do aparelho. No app local, o Edge já tem a voz e fala sozinho.
# Liga sozinha onde existem as frases fixas gravadas (só o pacote da versão hospedada as tem).
PASTA_VOZ_FIXA = RAIZ / "app" / "static" / "solzinho_vivo" / "voz_servidor"  # gerada por preparar_hospedagem.py
VOZ_SERVIDOR = (os.getenv("AGENTE_FINANCAS_VOZ_SERVIDOR") == "1"
                or (PASTA_VOZ_FIXA / "manifesto.json").exists())


def falas_fixas() -> dict | None:
    """Frases fixas do Solzinho (saudação, espera) já gravadas: {base, fixas: {frase: arquivo}}."""
    try:
        return {"base": "app/static/solzinho_vivo/voz_servidor/",
                "fixas": json.loads((PASTA_VOZ_FIXA / "manifesto.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return None


def sol_cmd(tipo: str, texto: str = "", falar: bool = False, extra: dict | None = None) -> None:
    """Manda um comando para o Solzinho da tela (pensar, responder, erro). Cada um tem um id,
    e a tela atende cada id uma vez só (o script pode rodar de novo quando a tela redesenha).
    `falar`: na versão hospedada, vai junto o áudio pronto da fala."""
    n = st.session_state["_sol_n"] = st.session_state.get("_sol_n", 0) + 1
    sessao = st.session_state.setdefault("_sol_sessao", os.urandom(4).hex())
    cmd = {"id": f"{sessao}-{n}", "tipo": tipo, "texto": texto}
    if extra:
        cmd["voz"] = extra
    elif falar and VOZ_SERVIDOR and texto:
        if pronta := voz.fala_pronta(texto):
            cmd["voz"] = pronta
    c = json.dumps(cmd, ensure_ascii=False)
    c = c.replace("</", "<\\/")  # o texto não fecha a tag <script>
    st.sidebar.html(f"<script>(c=>window.solVivo?solVivo.cmd(c):(window.__solFila=window.__solFila||[]).push(c))({c})</script>",
                    unsafe_allow_javascript=True)


if SOL_VIVO_JS.exists():
    # Carregador pequeno: busca o vivo.js uma vez por página (o Streamlit serve .js como texto puro,
    # então ele entra como script embutido). O ?v= troca quando o arquivo muda (sem cache velho).
    _v = int(SOL_VIVO_JS.stat().st_mtime)
    st.sidebar.html(
        "<script>if(!window.solVivo&&!window.__solCarregando){window.__solCarregando=1;"
        f"fetch('app/static/solzinho_vivo/vivo.js?v={_v}').then(r=>r.text()).then(t=>{{"
        "const s=document.createElement('script');s.textContent=t;document.head.appendChild(s);})"
        ".catch(()=>{window.__solCarregando=0;});}</script>",
        unsafe_allow_javascript=True)

# ---------------------------------------------------------------------------- índice
def atualizar_indice() -> None:
    """Confere a pasta de documentos e relê só o que é novo ou mudou (rápido quando nada mudou).
    A barra de progresso e o aviso só aparecem quando algum documento foi lido ou removido."""
    barra = None

    def progresso(i: int, n: int, nome: str) -> None:
        nonlocal barra
        barra = barra or st.sidebar.progress(0.0, text="Lendo documentos...")
        barra.progress(i / n, text=f"{i}/{n} · {Path(nome).name}")

    try:
        res = indice.atualizar_indice(cfg.pasta_documentos, cfg.caminho_indice, ao_progredir=progresso)
        if res["atualizados"] or res["removidos"]:
            st.session_state["_aviso_indice"] = (
                f"Base atualizada: {res['atualizados']} lido(s) · {res['removidos']} removido(s)"
                + (f" · {res['erros']} com erro" if res["erros"] else ""))
    except FileNotFoundError as e:
        st.session_state["_aviso_indice"] = str(e)
    finally:
        if barra is not None:
            barra.empty()


# A cada interação: pega documentos copiados ou apagados direto na pasta (sem botão "Atualizar base").
# O upload e a lixeira da tela também atualizam o índice na hora.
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
    if aviso := st.session_state.pop("_aviso_indice", None):
        st.caption(aviso)

    # Os quadros guardam se estão abertos (key + on_change): sem isso, anexar um arquivo ou
    # qualquer outro recarregamento da tela fechava o quadro. Depois de incluir/excluir, ficam abertos
    # para mostrar o resultado.
    if st.session_state.get("_envio"):
        st.session_state["quadro_adicionar"] = True
    if "_excluido" in st.session_state:
        st.session_state["quadro_lista"] = True

    if PODE_EDITAR:  # mesma permissão vale para excluir
        with st.expander("Adicionar documento", key="quadro_adicionar", on_change="rerun"):
            n = st.session_state.setdefault("_upload_n", 0)  # trocar a chave limpa o campo após enviar
            enviados = st.file_uploader("PDF ou Word (.docx) para incluir na base", type=indice.TIPOS_UPLOAD, accept_multiple_files=True,
                                        key=f"upload_{n}", label_visibility="collapsed")
            substituir = st.checkbox("Substituir se já existir arquivo com o mesmo nome", key=f"subst_{n}")
            if enviados and st.button("Incluir na base", type="primary", width="stretch"):
                res = indice.salvar_documentos(cfg.pasta_documentos, [(a.name, a.getvalue()) for a in enviados], substituir)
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
                    st.error("Não é um PDF ou Word (.docx) válido: " + ", ".join(res["invalidos"]))
                if res["sem_texto"]:
                    st.warning("Sem texto legível (escaneado?): " + ", ".join(res["sem_texto"])
                               + ". A busca não vai enxergar o conteúdo.")

    def status(d) -> str:
        """Etiquetas só quando há algo a avisar; o detalhe aparece ao passar o mouse."""
        selos = []
        if d.erro:
            selos.append(("erro", "Não foi possível ler o arquivo (protegido ou corrompido)."))
        elif d.paginas and d.paginas_sem_texto == d.paginas:
            selos.append(("sem texto", "Escaneado (imagem) ou só com imagens: a busca não enxerga o conteúdo. "
                                       "Peça a versão digital ou passe OCR."))
        if d.vencido:
            selos.append(("vencido", f"Validade vencida em {d.validade}. Confirme se há versão mais recente."))
        return "".join(f"<span class='vencido' title='{escape(dica, quote=True)}'>{rotulo}</span>"
                       for rotulo, dica in selos)

    pode_editar = PODE_EDITAR
    with st.expander(f"Lista de documentos ({len(docs)})", key="quadro_lista", on_change="rerun"):
        if excluido := st.session_state.pop("_excluido", None):
            st.success(f"Excluído: {excluido}. O arquivo foi guardado em dados\\excluidos.")
        for i, d in enumerate(sorted(docs, key=lambda d: d.nome.lower())):
            texto, lixo = st.columns([6, 1], vertical_alignment="center") if pode_editar else (st.container(), None)
            texto.markdown(f"<div class='fonte'><b>{escape(d.nome)}</b>{status(d)}</div>", unsafe_allow_html=True)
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
st.title(NOME_APP)  # o Solzinho fica vivo no canto da tela (não repete ao lado do título)
st.caption("Finanças · regras, normativos e procedimentos internos")

if not docs:
    st.warning(
        f"Nenhum documento na base. Coloque os PDFs ou documentos Word (.docx) em `{cfg.pasta_documentos}` "
        "(ou mude a pasta em `config/config.toml`). A base é atualizada sozinha."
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


# Tela vazia (conversa nova): convite para perguntar. Some assim que a primeira pergunta chega.
aviso_inicio = st.empty()
if not conversa:
    falar = " ou clique no Solzinho ☀️ no canto e segure o microfone para falar" if usar_ia and (LOCAL or MIC_REMOTO) else ""
    aviso_inicio.html(
        f"<div class='aviso-inicio'><div class='ai-titulo'>Faça uma pergunta</div>"
        f"<div>Pergunte sobre regras, normativos e procedimentos de Finanças. Digite na caixa abaixo{falar}.<br>"
        "O Solzinho procura nos documentos e mostra de onde tirou cada informação.</div></div>")

for m in conversa:
    with st.chat_message(m["papel"], avatar=AVATAR if m["papel"] == "assistant" else None):
        st.markdown(m["texto"])
        mostrar_fontes(m.get("fontes", {}), m.get("links"))

# Pergunta falada (modo conversa do Solzinho): o botão "segurar para falar" grava no navegador e entrega
# o áudio a este campo escondido (key sol_mic).
# Só com a IA ligada (a Busca local promete que nada sai da máquina) e só nesta máquina
# (o navegador só libera o microfone em localhost). O áudio vai para a Groq virar texto e não é gravado.
falou = None
MIC = usar_ia and (LOCAL or MIC_REMOTO)
sol_cmd("config", "mic" if MIC else "sem_mic", extra=falas_fixas() if VOZ_SERVIDOR else None)
if MIC:
    audio = st.file_uploader("Pergunta falada", type=["webm", "ogg", "wav", "m4a", "mp4"], key="sol_mic",
                             label_visibility="collapsed")
    # O campo continua com a última gravação; só uma gravação nova (outro file_id) vira pergunta.
    if audio is not None and audio.file_id != st.session_state.get("_audio_usado"):
        st.session_state["_audio_usado"] = audio.file_id
        try:
            falou = voz.transcrever(cfg.chaves_api, audio.getvalue(), audio.name) or None
            if not falou:
                sol_cmd("erro", "Não consegui ouvir direito. Pode repetir a pergunta?", falar=True)
        except Exception:
            sol_cmd("erro", "Não consegui transformar o áudio em texto agora. Tente de novo ou digite a pergunta.", falar=True)

pergunta = st.chat_input("Pergunte sobre uma regra ou procedimento...") or falou
if not pergunta:
    st.stop()
aviso_inicio.empty()

conversa.append({"papel": "user", "texto": pergunta})
with st.chat_message("user"):
    st.markdown(pergunta)

# Rola a tela até a pergunta enviada (ela fica no topo e a resposta aparece logo abaixo).
# Fica na barra lateral para não abrir espaço na conversa; tenta algumas vezes porque a
# tela termina de desenhar depois que o script roda.
st.sidebar.html("""<script>
(() => {
  let tentativas = 0;
  const rolar = () => {
    const msgs = [...document.querySelectorAll('[data-testid="stChatMessage"]')].filter(m =>
      m.querySelector('[data-testid="stChatMessageAvatarUser"], [aria-label="Chat message from user"]'));
    const ultima = msgs[msgs.length - 1];
    if (ultima) ultima.scrollIntoView({behavior: "smooth", block: "start"});
    if (++tentativas < 4) setTimeout(rolar, 250);
  };
  setTimeout(rolar, 100);
})();
</script>""", unsafe_allow_javascript=True)

usuario = USUARIO
with st.chat_message("assistant", avatar=AVATAR):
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
    sol_cmd("pensar")  # o Solzinho fala uma das frases de espera (no modo conversa)
    with st.status("O Solzinho está consultando os documentos...", expanded=False) as status:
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
        sol_cmd("erro", "Ops, deu um problema na consulta. Deixei a mensagem na tela.", falar=True)
        st.stop()

    desenhar_uso(registrar_uso(cfg.caminho_uso, r, agente.limite))
    fontes = {d: sorted(f.paginas) for d, f in r.fontes.items()}
    st.markdown(r.texto)
    mostrar_fontes(fontes, r.links)
    conversa.append({"papel": "assistant", "texto": r.texto, "fontes": fontes, "links": dict(r.links)})
    sol_cmd("responder", voz.resumo_falado(r.texto), falar=True)  # versão curta, falada só no modo conversa
    if cfg.registrar_perguntas:
        registrar_auditoria(cfg.caminho_auditoria, usuario, pergunta, r, "ia_web" if usar_web else "ia")
