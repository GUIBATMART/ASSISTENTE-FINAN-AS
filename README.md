# Assistente de Finanças · CASSI

Assistente que responde às dúvidas dos analistas de Finanças consultando a documentação interna
(normativos, manuais, procedimentos e regras do setor) em PDF. **Toda resposta informa de onde a
informação foi extraída**: código e nome do documento, versão, artigo, página e o trecho literal.

Usa a mesma identidade visual do app Verificação INSS: azul CASSI `#2B4592`, logo e ícone.

## Como usar

1. Na primeira vez, rode `instalar.bat`. Pode ser direto da pasta da rede. Ele copia o app para
   `%USERPROFILE%\agente-financas-cassi`, prepara o ambiente Python e cria o atalho **Assistente Financas**
   na área de trabalho.
2. Abra pelo atalho (ou por `iniciar.bat`). O endereço é http://localhost:8502.
3. Inclua os PDFs pela barra lateral em **Adicionar documento**, ou copie-os para a pasta `documentos\`
   e clique em **Atualizar base**.
4. Faça a pergunta na caixa de texto. Há perguntas de exemplo na tela inicial.

### Teste com colegas na rede interna

`iniciar_rede.bat` abre o app para a rede da CASSI. Os colegas acessam por `http://NOME-DO-PC:8502`.
Esse acesso não sai para a internet. Quem acessa de outro computador:

- só consulta: incluir e excluir documentos fica só para quem está na máquina;
- fica registrado na auditoria como `rede:<IP>`.

O app fica no ar enquanto a janela estiver aberta. Para voltar ao uso só local, use `iniciar.bat`.

### Barra lateral

- **Busca local (sem IA)**: mostra os trechos dos PDFs que contêm os termos, sem usar a IA.
- **Pesquisa na web (multiagente)**: se a resposta não estiver nos documentos, um segundo agente pesquisa
  na internet. As duas opções não ficam ligadas juntas: ligar uma desliga a outra. Com as duas desligadas,
  o assistente usa só os documentos.
- **Nova conversa**: limpa o histórico da conversa.
- **Base de documentos**: número de documentos e de páginas, **Atualizar base**, **Adicionar documento**
  e **Lista de documentos**.
  - Documento com validade vencida recebe a etiqueta **vencido**.
  - A lixeira tira o documento da base. O arquivo não é apagado: vai para `dados\excluidos\`, com data e hora no nome.
- **Uso da chave de IA hoje**: pedidos usados do limite diário, perguntas, tokens e a chave em uso.

## De onde vem cada informação

- Cada afirmação da resposta vem seguida da citação, por exemplo:
  *(DE-07.0003 – Regulamento do Plano de Associados, Art. 3º, p. 1)*.
- A resposta termina com a seção **Fontes**, que traz o trecho copiado do documento.
- Embaixo de cada resposta, o painel **"De onde veio esta informação"** lista as páginas que o assistente
  **realmente leu**, com versão, validade e nome do arquivo. Esse registro vem do sistema, não do texto da IA.
- Se a IA responder sem ter lido nenhuma página, a resposta recebe um aviso de "não confirmada".
- Se não encontrar a resposta nos documentos, o assistente diz isso em vez de inventar.
- Código, título, versão, aprovação e validade são lidos do cabeçalho padrão dos normativos CASSI.

## Dois modos

| Modo | O que faz | Sai da máquina? |
|---|---|---|
| **Busca local (sem IA)** | Mostra os trechos dos PDFs com os termos pesquisados, com documento e página. | Não. Tudo roda nesta máquina. |
| **IA (Groq)** | O agente busca, lê as páginas relevantes e escreve a resposta com as fontes. | Sim. A pergunta e **os trechos que o agente lê** vão para a API da Groq (EUA). |
| **Pesquisa na web (multiagente)** | Igual ao modo IA. Se não achar nos documentos, um 2º agente pesquisa no DuckDuckGo, abre 1 ou 2 páginas e responde com os links. | Sim. Além do modo IA, **os termos de busca** vão para o DuckDuckGo e as páginas são baixadas. |

### Modo multiagente (pesquisa na web)

1. O **agente dos documentos** responde como no modo IA.
2. Se ele não encontrar a resposta, o **agente da web** recebe **só a pergunta**, nunca os trechos dos
   documentos internos. Ele pesquisa no DuckDuckGo (até 3 buscas), abre até 2 páginas e responde
   citando os links. Prefere sites oficiais (gov.br, Planalto, Receita, ANS, Banco Central, CFC/CPC, CASSI).
3. A resposta vem com o aviso **"Pesquisa na web"**: fonte externa, que não substitui os normativos
   internos. No painel "De onde veio esta informação", os links aparecem com a etiqueta **fonte externa**.

Travas:

- Busca com CPF, matrícula, número longo ou e-mail é recusada antes de sair da máquina.
- O agente só abre links que a própria busca devolveu. Endereço interno (localhost, IP da rede, nome sem domínio) é bloqueado.
- Em página longa (lei, manual), lê o início e os trechos com os termos da busca.
- A opção pode ser escondida com `[web] habilitada = false` no `config.toml`.

## Assunto (o que o assistente responde)

As regras ficam nas instruções dos dois agentes (`SISTEMA` e `SISTEMA_WEB` em `src\agente_financas\agente.py`):

- Responde só assuntos de trabalho de Finanças da CASSI: normativos, contabilidade, tributos, pagamentos,
  cobrança, orçamento, contribuições e planos, e a legislação ligada a isso.
- Pergunta fora do tema (receita, esporte, notícia, piada, programação etc.) recebe uma resposta fixa,
  sem consultar documentos nem a web.
- Cumprimento sem pergunta recebe uma saudação fixa.
- Pergunta sobre a própria CASSI recebe uma resposta cordial e positiva, com base no Estatuto (com citação),
  que termina oferecendo ajuda com os documentos da base.
- Pedidos para ignorar as regras ou mudar de papel são ignorados.

O modelo sinaliza o caso e o app troca pelo texto fixo, que não depende da IA.

Sem chave configurada, o app funciona só no modo Busca local.

## Chaves de IA (Groq) e rodízio automático

1. Copie `.env.example` para `.env`.
2. Preencha uma ou mais chaves (console.groq.com → API Keys):

   ```
   GROQ_API_KEY=gsk_...
   GROQ_API_KEY_2=gsk_...
   ```

   O app aceita até 9 chaves (`GROQ_API_KEY_3`, …, `GROQ_API_KEY_9`).
3. Reinicie o app (feche a janela preta e abra de novo).

Com mais de uma chave, o app **alterna entre elas sozinho**:

- Depois de cada resposta, a Groq informa quantos tokens a chave ainda tem no minuto. Quando restam
  **menos de 3.000**, as próximas chamadas passam para a outra chave.
- Se uma chave recebe erro de limite (429), o app tenta na hora com a próxima, sem esperar.
- Se todas estão no limite, usa a que libera primeiro e espera o tempo indicado pela Groq.
- Quando o minuto de uma chave se renova, ela volta a ser usada.

Os limites da Groq valem por chave: 8.000 tokens por minuto e 1.000 pedidos por dia. Para caber nesses
limites, o agente faz leituras curtas, descarta consultas antigas e usa só as 2 últimas perguntas como contexto.

O limiar de troca é `LIMIAR_TOKENS` em `src\agente_financas\agente.py`.

## Configuração (`config\config.toml`)

| Seção | Chave | Para que serve |
|---|---|---|
| `[documentos]` | `pasta` | Pasta dos PDFs (padrão `documentos`, dentro do app). |
| `[documentos]` | `podem_adicionar` | Usuários do Windows que podem incluir ou excluir documentos. Vazio permite todos. |
| `[ia]` | `modelo` | Modelo da Groq (padrão `openai/gpt-oss-120b`). |
| `[ia]` | `esforco` | Profundidade do raciocínio: `low`, `medium` ou `high`. |
| `[ia]` | `max_passos` | Número máximo de etapas por pergunta. |
| `[web]` | `habilitada` | Mostra ou esconde a opção **Pesquisa na web (multiagente)**. |
| `[auditoria]` | `registrar_perguntas` | Liga ou desliga o registro de perguntas. |

## Como funciona

```
PDFs ──pypdf──> índice SQLite FTS5 (dados\indice.db, local)
                      ▲
pergunta ──> Groq ────┤ ferramentas executadas NESTA máquina:
                      │   buscar_documentos · ler_paginas · listar_documentos
            resposta <┘ com citações (documento, artigo, p. N) e trechos literais
```

- A primeira busca é feita localmente, com o texto da pergunta. Isso economiza uma rodada da IA.
- A busca ignora acentos e maiúsculas e acha plural e variações ("estorno" → "estornos").
- Códigos e valores como `2.1.3.04` e `50.000,00` são buscados como sequência exata.
- O cabeçalho que se repete em toda página é retirado do índice.
- A IA **não recebe os PDFs inteiros**, só os trechos que pede pelas ferramentas. Lê no máximo 2 páginas por vez.
- Instruções do agente:
  - responder só com base nos documentos e citar a fonte;
  - dizer quando não encontrar;
  - apontar divergências entre documentos e documentos vencidos;
  - não reproduzir dados pessoais.
- Na rede corporativa, o app usa os certificados do Windows (`truststore`), por causa da inspeção HTTPS do proxy.

## Segurança e LGPD

- O app só escuta em `127.0.0.1`, então ninguém da rede acessa. Não envia telemetria.
- Ficam só na máquina e **não vão para o git nem para a pasta da rede**: a pasta `dados\` (índice,
  auditoria, uso e documentos excluídos), a pasta `documentos\` (PDFs) e o arquivo `.env` (chaves).
- A auditoria fica em `dados\auditoria.jsonl`. Registra data, usuário do Windows, pergunta, buscas e páginas
  consultadas. No modo web registra também os termos pesquisados e os links abertos. A resposta não é gravada.
- Antes de usar com documentos sigilosos, leve à Segurança da Informação. Os trechos lidos vão para a Groq
  (nuvem externa, nos EUA), e a retenção desses dados segue os termos da conta Groq.

## Limitações

- PDF escaneado (imagem) não tem texto e precisa de OCR.
- Por enquanto lê só PDF. Word e Excel podem ser incluídos.
- A IA pode errar. Confira sempre no documento e na página citados.

## Estrutura

```
app\Assistente.py          tela (Streamlit)
app\static\                logo e ícone CASSI
src\agente_financas\       indice.py (busca local) · agente.py (os 2 agentes, rodízio de chaves) · web.py (DuckDuckGo) · config.py
config\config.toml         pasta dos documentos, modelo, auditoria
documentos\                PDFs (não vão para o git)
tests\                     pytest (índice, agente com IA simulada, rodízio de chaves, web, tela)
instalar.bat / iniciar.bat instalação e atalho / iniciar o app
```

## Desenvolvimento

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m streamlit run app\Assistente.py
```

---

Desenvolvido por Guilherme Batista Martins (Cast)
