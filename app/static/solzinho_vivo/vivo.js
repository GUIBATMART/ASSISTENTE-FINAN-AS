/* Solzinho vivo: fica no canto superior direito flutuando, piscando e bocejando sozinho.
   Clicando nele, cresce para o meio da tela (modo conversa): ouve pelo microfone (segurar o botão ou a barra
   de espaço enquanto fala) e fala a resposta, com legenda só do trecho que está falando.
   Voz: Microsoft Antônio Online (Natural) do Edge, tom 2, velocidade 1,4.
   O app manda comandos com solVivo.cmd({id, tipo, texto}): pensar | responder | erro.
   Injetado pelo app/Assistente.py (st.html); roda uma vez só por página. */
(() => {
if (window.solVivo) return;
// Caminho relativo: funciona no app local (raiz) e no Streamlit Cloud (que serve o app num subcaminho).
const BASE = 'app/static/solzinho_vivo/';
const Q = ['aberto','meio','fechado','pisca','feliz','surpreso','boceja1','boceja2','sono','fala1','fala2','fala3','fala4','fala5'];
const cache = {}; Q.forEach(n => { const i = new Image(); i.src = BASE + n + '.webp'; cache[n] = i; });
const doc = document;

const css = doc.createElement('style');
css.textContent = `
#sol-fundo{position:fixed;inset:0;background:rgba(20,30,70,.5);opacity:0;pointer-events:none;transition:opacity .5s;z-index:1000001}
#sol-fundo.on{opacity:1;pointer-events:auto}
#sol-vivo{position:fixed;z-index:1000002;top:64px;right:26px;width:112px;height:112px;cursor:pointer;
  transition:top .7s cubic-bezier(.3,1.3,.5,1),right .7s cubic-bezier(.3,1.3,.5,1),width .7s cubic-bezier(.3,1.3,.5,1),height .7s cubic-bezier(.3,1.3,.5,1)}
#sol-vivo .flutua{width:100%;height:100%;animation:solFlutua 3.2s ease-in-out infinite}
#sol-vivo img{width:100%;height:100%;display:block;user-select:none;-webkit-user-drag:none;transition:transform .35s}
#sol-vivo.grande{top:calc(50% - 300px);right:calc(50% - 170px);width:340px;height:340px;cursor:default}
@media (max-width:640px){#sol-vivo:not(.grande){top:8px;right:10px;width:76px;height:76px}#sol-vivo.grande{top:calc(50% - 250px);right:calc(50% - 120px);width:240px;height:240px}
  #sol-painel{top:calc(50% + 115px)}.sol-botoes{margin-top:22px!important}}
#sol-vivo.pensando .flutua{animation:solPensa 1.6s ease-in-out infinite}
#sol-vivo.bocejando img{transform:scale(1.02,1.04)}
#sol-vivo:not(.grande):hover img{transform:scale(1.08)}
@keyframes solFlutua{0%,100%{transform:translateY(0) rotate(-2deg)}50%{transform:translateY(-9px) rotate(2deg)}}
@keyframes solPensa{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(7deg) translateY(-4px)}}
/* balão embaixo do Solzinho (ao lado dele cobria o título da página) */
#sol-balao{position:fixed;z-index:1000002;top:184px;right:14px;max-width:190px;background:#fff;color:#2b4592;font:600 14px 'Source Sans',sans-serif;
  text-align:center;padding:8px 13px;border-radius:14px;box-shadow:0 3px 14px #2b459233;opacity:0;transform:translateY(-6px);transition:.35s;pointer-events:none}
#sol-balao::before{content:'';position:absolute;top:-7px;right:62px;border:7px solid transparent;border-top:0;border-bottom-color:#fff}
#sol-balao.on{opacity:1;transform:none}
/* celular: o Solzinho fica no alto, no lugar da barra do Streamlit; o balão vai à esquerda dele, acima do título */
@media (max-width:640px){#sol-balao{top:26px;right:94px;max-width:150px;font-size:13px;padding:6px 11px;transform:translateX(6px)}
  #sol-balao::before{top:calc(50% - 7px);right:-7px;border:7px solid transparent;border-right:0;border-left-color:#fff}
  #sol-balao.on{transform:none}}
#sol-painel{position:fixed;z-index:1000003;left:50%;top:calc(50% + 45px);transform:translateX(-50%);width:min(720px,92vw);display:none;
  flex-direction:column;align-items:center;gap:10px;font-family:'Source Sans',sans-serif}
#sol-painel.on{display:flex}
#sol-legenda{background:#fff;color:#111;border:1px solid #d9dce3;box-shadow:0 4px 14px #0002;border-radius:12px;padding:8px 16px;max-width:100%;box-sizing:border-box;text-align:center;
  font-size:19px;font-weight:600;line-height:1.35;min-height:26px}
#sol-legenda:empty{visibility:hidden}
#sol-falar{width:78px;height:78px;border-radius:50%;border:0;cursor:pointer;background:#fff;color:#2b4592;box-shadow:0 4px 18px #0004;
  display:flex;align-items:center;justify-content:center;touch-action:none;user-select:none;transition:transform .15s,background .15s}
#sol-falar svg{width:34px;height:34px;pointer-events:none}
/* celular: segurar o microfone não seleciona texto nem abre o menu de copiar */
#sol-painel,#sol-painel *,#sol-vivo,#sol-vivo *,#sol-fundo,body.sol-conversa{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
#sol-falar:hover{transform:scale(1.05)}
#sol-falar.gravando{background:#d93a3a;color:#fff;transform:scale(1.12);animation:solPulso 1s ease-in-out infinite}
#sol-falar.enviando{background:#e4e9f7;cursor:wait}
@keyframes solPulso{0%,100%{box-shadow:0 0 0 0 #d93a3a88}50%{box-shadow:0 0 0 16px #d93a3a00}}
#sol-dica{color:#fff;font-size:13px;font-weight:600;text-shadow:0 1px 2px #0008;margin-top:-4px}
#sol-painel.sem-mic #sol-falar,#sol-painel.sem-mic #sol-dica{display:none}
.sol-botoes{display:flex;gap:10px;margin-top:40px}
.sol-botoes button{border:0;border-radius:22px;padding:9px 18px;font:600 15px 'Source Sans',sans-serif;cursor:pointer;background:#fff;color:#2b4592}
/* campo do Streamlit que recebe o áudio gravado aqui: sempre escondido */
[class*="st-key-sol_mic"]{display:none!important}
`;
doc.head.appendChild(css);

const fundo = doc.createElement('div'); fundo.id = 'sol-fundo';
const sol = doc.createElement('div'); sol.id = 'sol-vivo'; sol.title = 'Clique para conversar com o Solzinho';
sol.innerHTML = `<div class="flutua"><img alt="Solzinho" src="${BASE}aberto.webp"></div>`;
const balao = doc.createElement('div'); balao.id = 'sol-balao';
const painel = doc.createElement('div'); painel.id = 'sol-painel';
const MIC_SVG = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z"/></svg>';
painel.innerHTML = `<div id="sol-legenda"></div>
  <button id="sol-falar" title="Segure enquanto fala (ou segure a barra de espaço)">${MIC_SVG}</button>
  <div id="sol-dica">Segure ou toque para falar</div>
  <div class="sol-botoes"><button id="sol-ver">Ver a resposta completa</button><button id="sol-fechar">Voltar para o canto</button></div>`;
doc.body.append(fundo, sol, balao, painel);
const img = sol.querySelector('img'), legenda = painel.querySelector('#sol-legenda');
const botaoFalar = painel.querySelector('#sol-falar'), dica = painel.querySelector('#sol-dica');

let estado = 'canto', ocupado = false, falando = false, esperando = false;
const espera = ms => new Promise(r => setTimeout(r, ms));
const rand = (a, b) => a + Math.random() * (b - a);
const pega = l => l[Math.floor(Math.random() * l.length)];
const quadro = n => { img.src = cache[n].src; };

// ---------------------------------------------------------------- vida própria
async function piscar(dupla) {
  if (ocupado) return; ocupado = true;
  for (let k = 0; k < (dupla ? 2 : 1); k++) {
    quadro('meio'); await espera(60); quadro('fechado'); await espera(110); quadro('meio'); await espera(60); quadro('aberto');
    if (dupla) await espera(160);
  }
  ocupado = false;
}
async function bocejar() {
  if (ocupado || falando || esperando) return; ocupado = true;
  if (estado === 'canto') mostrarBalao('Aaahhh… 🥱', 2600);
  quadro('meio'); await espera(250); quadro('boceja1'); await espera(300);
  sol.classList.add('bocejando'); quadro('boceja2'); await espera(1500);
  sol.classList.remove('bocejando'); quadro('boceja1'); await espera(250); quadro('sono'); await espera(700);
  quadro('meio'); await espera(150); quadro('aberto'); ocupado = false;
}
async function expressao(nome, ms) {
  if (ocupado || falando) return; ocupado = true; quadro(nome); await espera(ms); quadro('aberto'); ocupado = false;
}
let tBalao;
function mostrarBalao(txt, ms) {
  balao.textContent = txt; balao.classList.add('on'); clearTimeout(tBalao);
  tBalao = setTimeout(() => balao.classList.remove('on'), ms);
}
(async () => { while (true) {             // pisca a cada 2,5–6 s; às vezes sorri ou pisca um olho
  await espera(rand(2500, 6000)); if (falando) continue;
  const r = Math.random();
  if (r < .12 && !esperando) expressao('feliz', rand(900, 1500)); else if (r < .18 && !esperando) expressao('pisca', 450); else piscar(r > .85);
}})();
(async () => { await espera(rand(9000, 15000)); while (true) { bocejar(); await espera(rand(25000, 50000)); } })();
const DICAS = ['Posso ajudar? Clique em mim! ☀️', 'Pode perguntar falando: clique em mim 🎤', 'Tô por aqui! 😊'];
(async () => { await espera(rand(15000, 25000)); while (true) {
  if (estado === 'canto' && !ocupado && !esperando) mostrarBalao(pega(DICAS), 3500); await espera(rand(50000, 90000)); } })();
sol.addEventListener('mouseenter', () => { if (estado === 'canto') expressao('feliz', 1000); });

// ---------------------------------------------------------------- voz com boca sincronizada
// Antônio (Edge no computador): tom 2, velocidade 1,4. Outras vozes (celular: a voz em português do
// aparelho) soam finas e corridas assim, então usam tom e velocidade mais perto do normal.
let TAXA = 1.4, TOM = 2, MS_SILABA = 175 / TAXA;   // ~125 ms por sílaba
window.__msSilaba = MS_SILABA;
let voz = null;
function acharVoz() {
  const vs = speechSynthesis.getVoices();
  const antonio = vs.find(v => /ant[oô]nio/i.test(v.name) && /online/i.test(v.name));
  voz = antonio || vs.find(v => /^pt[-_]BR$/i.test(v.lang)) || vs.find(v => /^pt/i.test(v.lang)) || null;
  [TAXA, TOM] = antonio ? [1.4, 2] : [1.1, 1.2];
  MS_SILABA = window.__msSilaba = 175 / TAXA;
}
speechSynthesis.onvoiceschanged = acharVoz; acharVoz();
// iPhone/iPad: o navegador só deixa falar se a primeira fala começar dentro do toque do usuário.
// Uma fala vazia e muda no próprio toque destrava as próximas (que vêm depois de animações e da resposta).
let vozLiberada = false;
function liberarVoz() {
  if (vozLiberada) return;
  vozLiberada = true;
  try { const u = new SpeechSynthesisUtterance(' '); u.volume = 0; u.lang = 'pt-BR'; speechSynthesis.speak(u); } catch (e) {}
  try { som.src = silencio(); som.play().catch(() => {}); } catch (e) {}
}
// ---------------------------------------------------------------- voz gerada no servidor (versão hospedada)
// Safari, iPhone e Android não têm a voz Antônio do Edge. Na versão hospedada o app manda o áudio pronto
// (mp3 na mesma voz) com o tempo de cada palavra; a boca e a legenda acompanham o áudio. Sem áudio pronto
// (app local, ou o serviço de voz não respondeu), fala com a voz do navegador, como antes.
let vozServidor = null;                     // {base: pasta dos áudios fixos, fixas: {frase: arquivo}}
const som = new Audio(); som.preload = 'auto';
let acabarSom = null;
function silencio() {                       // 0,05 s de silêncio (WAV) para destravar o áudio no iPhone
  const n = 400, b = new ArrayBuffer(44 + n), d = new DataView(b);
  const s = (o, t) => [...t].forEach((c, i) => d.setUint8(o + i, c.charCodeAt(0)));
  s(0, 'RIFF'); d.setUint32(4, 36 + n, true); s(8, 'WAVE'); s(12, 'fmt '); d.setUint32(16, 16, true);
  d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, 8000, true); d.setUint32(28, 8000, true);
  d.setUint16(32, 1, true); d.setUint16(34, 8, true); s(36, 'data'); d.setUint32(40, n, true);
  for (let i = 0; i < n; i++) d.setUint8(44 + i, 128);
  return URL.createObjectURL(new Blob([b], {type: 'audio/wav'}));
}
function calar() {                          // para qualquer fala (do navegador ou do áudio pronto)
  try { speechSynthesis.cancel(); } catch (e) {}
  if (acabarSom) acabarSom(); else som.pause();
}
let tBoca = [], tReserva;
function limparBoca() { tBoca.forEach(clearTimeout); tBoca = []; clearInterval(tReserva); }
function abertura(v) {
  v = v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  return v.includes('a') ? 'fala5' : /[eo]/.test(v) ? 'fala3' : 'fala2';
}
function silabas(p) {
  p = p.toLowerCase().replace(/[^a-zà-ú0-9]/g, '');
  if (/^\d+$/.test(p)) return Array(Math.min(6, p.length * 2)).fill('a');
  const g = p.match(/[aeiouáéíóúâêôãõàü]+/g); return g && g.length ? g : ['e'];
}
function animarPalavra(palavra, duracao) { // abre e fecha uma vez por sílaba; fecha entre as palavras
  limparBoca(); const s = silabas(palavra);
  const MS_SILABA = duracao ? Math.max(70, Math.min(260, duracao / s.length)) : window.__msSilaba || 125;
  s.forEach((v, i) => {
    tBoca.push(setTimeout(() => quadro(abertura(v)), i * MS_SILABA));
    tBoca.push(setTimeout(() => quadro('fala1'), (i + .6) * MS_SILABA));
  });
  tBoca.push(setTimeout(() => quadro('aberto'), s.length * MS_SILABA));
}
// Legenda: o texto é dividido em trechos curtos (até ~70 letras, cortando de preferência na pontuação);
// aparece só o trecho que está sendo falado.
function trechos(txt) {
  const out = []; const re = /\S+/g; let m, ini = 0, fim = 0, atual = '';
  while ((m = re.exec(txt))) {
    const w = m[0];
    if (atual && (atual.length + 1 + w.length > 70 || /[.!?;:]$/.test(atual) && atual.length > 28)) {
      out.push({ini, fim, texto: atual}); atual = ''; }
    if (!atual) ini = m.index;
    atual = atual ? atual + ' ' + w : w; fim = m.index + w.length;
  }
  if (atual) out.push({ini, fim, texto: atual});
  return out;
}
let tLegenda;
function mostrarTrecho(t) { if (legenda.textContent !== t) legenda.textContent = t; }
// Promessa da fala em andamento: a resposta espera a frase de espera terminar em vez de cortá-la.
let falaAtual = Promise.resolve();
function terminarFalaAtual() { return Promise.race([falaAtual, espera(20000)]); }   // limite: nunca trava a resposta
function falar(txt, pronta) {
  const fixa = !pronta && vozServidor && vozServidor.fixas && vozServidor.fixas[txt];
  if (pronta || fixa) return falaAtual = tocar(txt, pronta, fixa);
  return falaAtual = falarNavegador(txt);
}
function tocar(txt, pronta, fixa) {
  return new Promise(async fim => {
    calar(); limparBoca(); clearInterval(tLegenda);
    let v = pronta;
    if (!v) {
      try { v = await (await fetch(vozServidor.base + fixa + '.json')).json(); v.audio = vozServidor.base + fixa + '.mp3'; }
      catch (e) { v = null; }
    }
    if (!v || !v.audio) { falarNavegador(txt).then(fim); return; }
    const partes = trechos(txt); let parte = 0;
    mostrarTrecho(partes[0] ? partes[0].texto : '');
    let pos = 0;                            // posição de cada palavra no texto (para a legenda)
    const pal = (v.palavras || []).map(([ini, dur, p]) => {
      const i = txt.indexOf(p, pos); if (i >= 0) pos = i + p.length; return {ini, dur, p, i: i >= 0 ? i : pos};
    });
    let prox = 0, raf = 0, terminou = false;
    const acabou = () => {
      if (terminou) return; terminou = true; acabarSom = null; cancelAnimationFrame(raf);
      som.onplaying = som.onended = som.onerror = null;
      limparBoca(); clearInterval(tLegenda); falando = false; ocupado = false; quadro(esperando ? 'meio' : 'feliz');
      setTimeout(() => { if (!falando && !esperando) quadro('aberto'); }, 800); fim();
    };
    acabarSom = () => { som.pause(); acabou(); };
    const passo = () => {
      const t = som.currentTime * 1000;
      while (prox < pal.length && pal[prox].ini <= t) {
        const w = pal[prox++]; animarPalavra(w.p, w.dur);
        while (parte < partes.length - 1 && w.i >= partes[parte + 1].ini) parte++;
        mostrarTrecho(partes[parte].texto);
      }
      if (!terminou) raf = requestAnimationFrame(passo);
    };
    som.onplaying = () => { falando = true; ocupado = true; quadro('aberto'); cancelAnimationFrame(raf); raf = requestAnimationFrame(passo); };
    som.onended = acabou; som.onerror = acabou;
    som.src = v.audio;
    const tocando = som.play();
    if (tocando) tocando.catch(acabou);
  });
}
function falarNavegador(txt) {
  return new Promise(fim => {
    if (acabarSom) acabarSom();             // havia um áudio pronto tocando
    // cancel() seguido de speak() na hora faz o iPhone engolir a fala nova: só cancela se havia fala.
    const interrompeu = speechSynthesis.speaking || speechSynthesis.pending;
    if (interrompeu) speechSynthesis.cancel();
    limparBoca(); clearInterval(tLegenda);
    if (!txt) return fim();
    const partes = trechos(txt); let parte = 0;
    mostrarTrecho(partes[0] ? partes[0].texto : '');
    const u = new SpeechSynthesisUtterance(txt);
    if (voz) { u.voice = voz; u.lang = voz.lang; } else u.lang = 'pt-BR';
    u.pitch = TOM; u.rate = TAXA;
    let avisou = false;
    u.onstart = () => {
      falando = true; ocupado = true; quadro('aberto');
      setTimeout(() => { if (!avisou && falando) {
        tReserva = setInterval(() => quadro(pega(['fala2','fala3','fala5','fala1'])), MS_SILABA);
        // sem avisos de palavra: troca o trecho da legenda pelo tempo estimado de fala
        tLegenda = setInterval(() => { if (parte < partes.length - 1) mostrarTrecho(partes[++parte].texto); }, 70 * 1000 / (14 * TAXA));
      } }, 700);
    };
    u.onboundary = e => {
      if (e.name && e.name !== 'word') return;
      avisou = true; clearInterval(tReserva); clearInterval(tLegenda);
      while (parte < partes.length - 1 && e.charIndex >= partes[parte + 1].ini) parte++;
      mostrarTrecho(partes[parte].texto);
      animarPalavra(e.charLength ? txt.substr(e.charIndex, e.charLength) : ((txt.slice(e.charIndex).match(/^\S+/) || [''])[0]));
    };
    const acabou = () => { limparBoca(); clearInterval(tLegenda); falando = false; ocupado = false; quadro(esperando ? 'meio' : 'feliz');
      setTimeout(() => { if (!falando && !esperando) quadro('aberto'); }, 800); fim(); };
    u.onend = acabou; u.onerror = acabou;
    speechSynthesis.resume();   // Chrome/iPhone às vezes deixam a fila pausada
    if (interrompeu) setTimeout(() => speechSynthesis.speak(u), 120); else speechSynthesis.speak(u);
  });
}

// ---------------------------------------------------------------- modo conversa
const ESPERA = ['Só um momento, vou verificar na documentação.', 'Só um segundo, estou verificando...', 'Deixa eu dar uma olhada nos normativos.',
  'Boa pergunta! Já estou procurando.', 'Estou consultando os documentos, já te respondo.', 'Hum, deixa eu conferir isso direitinho.',
  'Um instante, estou lendo as páginas certas.'];
const QUASE = ['Quase lá, estou montando a resposta.', 'Tô conferindo os detalhes pra não te passar nada errado.', 'Já volto com a resposta, prometo!'];
let usadas = [];
function semRepetir(l) { const livres = l.filter(x => !usadas.includes(x)); const f = pega(livres.length ? livres : l); usadas = [...usadas.slice(-5), f]; return f; }
const SAUDACAO = 'Oi! Eu sou o Solzinho. Segure o microfone enquanto faz a sua pergunta, que eu procuro nos documentos pra você!';
const SEM_MIC = 'Oi! Eu sou o Solzinho. Para conversar comigo falando, desligue a Busca local na barra lateral. Por enquanto, é só voltar e digitar a pergunta!';
let temMic = true;

async function abrir() {
  if (estado === 'grande') return;
  estado = 'grande'; balao.classList.remove('on');
  sol.classList.add('grande'); fundo.classList.add('on'); doc.body.classList.add('sol-conversa');
  quadro('surpreso'); await espera(650); quadro('feliz'); await espera(250);
  painel.classList.toggle('sem-mic', !temMic); painel.classList.add('on');
  if (!esperando) await falar(temMic ? SAUDACAO : SEM_MIC);
}
function fechar() {
  pararGravacao(false);
  calar(); limparBoca(); clearInterval(tLegenda); falando = false; ocupado = false;
  estado = 'canto'; painel.classList.remove('on'); sol.classList.remove('grande'); fundo.classList.remove('on');
  doc.body.classList.remove('sol-conversa');
  if (!esperando) { quadro('pisca'); setTimeout(() => quadro('aberto'), 500); }
}
function verResposta() {
  fechar();
  const msgs = doc.querySelectorAll('[data-testid="stChatMessage"]');
  if (msgs.length) msgs[msgs.length - 1].scrollIntoView({behavior: 'smooth', block: 'start'});
}
let tQuase = [];
async function pensar() {
  esperando = true; sol.classList.add('pensando'); quadro('meio');
  tQuase.forEach(clearTimeout); tQuase = [];
  if (estado !== 'grande') { mostrarBalao('Deixa comigo! 🔎', 2500); return; }
  await falar(semRepetir(ESPERA)); if (esperando) quadro('meio');
  [8000, 20000, 32000].forEach(ms => tQuase.push(setTimeout(async () => {
    if (esperando && !falando) { await falar(semRepetir(QUASE)); if (esperando) quadro('meio'); }
  }, ms)));
}
async function responder(txt, pronta) {
  esperando = false; tQuase.forEach(clearTimeout); sol.classList.remove('pensando');
  if (estado === 'grande') await terminarFalaAtual();   // deixa terminar "Só um momento..." antes de responder
  quadro('surpreso'); await espera(350);
  if (estado === 'grande') await falar(txt, pronta);
  else { quadro('feliz'); mostrarBalao('Respondi! ☀️', 3000); setTimeout(() => !falando && quadro('aberto'), 1200); }
}
// ---------------------------------------------------------------- segurar para falar
// Grava no navegador enquanto o botão (ou a barra de espaço) estiver pressionado e entrega o áudio ao app
// pelo campo escondido do Streamlit (key sol_mic): o app manda para a Groq virar texto.
let fluxo = null, gravador = null, inicioGravacao = 0, enviando = false;
// Grava em WAV (PCM 16 kHz, mono) pelo Web Audio, igual em todo navegador. O MediaRecorder do iPhone
// gerava mp4 que chegava deformado ao reconhecimento de voz ("á miswfias").
let ctxAudio = null;
function prepararAudio() {                  // no próprio toque: o iPhone só libera o Web Audio num gesto
  try {
    ctxAudio = ctxAudio || new (window.AudioContext || window.webkitAudioContext)();
    if (ctxAudio.state === 'suspended') ctxAudio.resume();
  } catch (e) {}
}
function gravadorWav(f) {
  if (!ctxAudio) prepararAudio();
  const src = ctxAudio.createMediaStreamSource(f), proc = ctxAudio.createScriptProcessor(4096, 1, 1), blocos = [];
  proc.onaudioprocess = e => blocos.push(new Float32Array(e.inputBuffer.getChannelData(0)));
  src.connect(proc); proc.connect(ctxAudio.destination);
  return {parar() { proc.onaudioprocess = null; try { src.disconnect(); proc.disconnect(); } catch (e) {} return montarWav(blocos, ctxAudio.sampleRate); }};
}
function montarWav(blocos, taxa) {
  const n = blocos.reduce((a, b) => a + b.length, 0), tudo = new Float32Array(n); let o = 0;
  blocos.forEach(b => { tudo.set(b, o); o += b.length; });
  const alvo = Math.min(16000, taxa), passo = taxa / alvo, m = Math.floor(n / passo), amostras = new Float32Array(m);
  let pico = 0;
  for (let i = 0; i < m; i++) {             // média de cada intervalo (reduz para 16 kHz sem chiado)
    const ini = Math.floor(i * passo), fim = Math.max(ini + 1, Math.min(n, Math.floor((i + 1) * passo)));
    let soma = 0; for (let j = ini; j < fim; j++) soma += tudo[j];
    amostras[i] = soma / (fim - ini); pico = Math.max(pico, Math.abs(amostras[i]));
  }
  const ganho = pico > 0 ? Math.min(8, 0.9 / pico) : 1;   // voz baixa: aumenta o volume
  const b = new ArrayBuffer(44 + m * 2), d = new DataView(b);
  const s = (off, t) => [...t].forEach((c, i) => d.setUint8(off + i, c.charCodeAt(0)));
  s(0, 'RIFF'); d.setUint32(4, 36 + m * 2, true); s(8, 'WAVE'); s(12, 'fmt '); d.setUint32(16, 16, true);
  d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, alvo, true); d.setUint32(28, alvo * 2, true);
  d.setUint16(32, 2, true); d.setUint16(34, 16, true); s(36, 'data'); d.setUint32(40, m * 2, true);
  for (let i = 0; i < m; i++) d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, amostras[i] * ganho)) * 0x7fff, true);
  return {blob: new Blob([b], {type: 'audio/wav'}), pico, segundos: m / alvo};
}
function campoAudio() { return doc.querySelector('[class*="st-key-sol_mic"] input[type=file]'); }
function dicaPadrao() { dica.textContent = 'Segure ou toque para falar'; }
// Celular: segurar ou tocar. Tocar e soltar rápido (ou o aviso de permissão do microfone interromper o
// toque) deixa gravando até o próximo toque. O microfone é aberto a cada gravação: no iPhone, depois de
// o Solzinho falar, o microfone reaproveitado ficava mudo e a gravação saía em silêncio.
let modoToque = false, soltouCedo = false, tAutoParar;
function pararFluxo() { if (fluxo) fluxo.getTracks().forEach(t => t.stop()); fluxo = null; }
function entrarModoToque() { modoToque = true; dica.textContent = 'Estou ouvindo… toque de novo para enviar'; }
async function comecarGravacao() {
  if (gravador || enviando || estado !== 'grande' || !temMic) return;
  calar(); limparBoca(); clearInterval(tLegenda); falando = false; ocupado = false;
  botaoFalar.classList.add('gravando'); quadro('surpreso'); dica.textContent = 'Estou ouvindo…';
  legenda.textContent = ''; modoToque = false; soltouCedo = false;
  try {
    pararFluxo();
    fluxo = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
  } catch (e) {
    botaoFalar.classList.remove('gravando'); quadro('aberto');
    dica.textContent = 'Libere o microfone no navegador e tente de novo'; return;
  }
  if (!botaoFalar.classList.contains('gravando')) { pararFluxo(); return; }   // fechou a conversa enquanto isso
  try {
    gravador = gravadorWav(fluxo);
  } catch (e) {
    gravador = null; pararFluxo(); botaoFalar.classList.remove('gravando'); quadro('aberto');
    dica.textContent = 'Este navegador não deixou gravar. Digite a pergunta na caixa.'; return;
  }
  inicioGravacao = performance.now(); quadro('aberto');
  if (soltouCedo) entrarModoToque(); else dica.textContent = 'Estou ouvindo… solte para enviar';
  clearTimeout(tAutoParar); tAutoParar = setTimeout(() => { if (gravador) pararGravacao(true); }, 30000);
}
function soltar() {                         // soltou o botão (ou o toque foi interrompido)
  if (!botaoFalar.classList.contains('gravando') || modoToque) return;
  if (!gravador) { soltouCedo = true; return; }                     // ainda abrindo o microfone
  if (performance.now() - inicioGravacao < 600) { entrarModoToque(); return; }
  pararGravacao(true);
}
function pararGravacao(enviar = true) {
  botaoFalar.classList.remove('gravando'); clearTimeout(tAutoParar); modoToque = false;
  const g = gravador; gravador = null;
  if (!g) { pararFluxo(); if (enviar) dicaPadrao(); return; }
  const r = g.parar();
  pararFluxo();
  if (!enviar) return dicaPadrao();
  if (r.segundos < 0.4 || r.pico < 0.01) { dica.textContent = 'Não ouvi nada 🤔 Fale perto do celular e tente de novo.'; setTimeout(dicaPadrao, 3500); return; }
  enviarAudio(r.blob, 'audio/wav');
}
function enviarAudio(blob, tipo = 'audio/webm') {
  const campo = campoAudio();
  if (!campo) { dica.textContent = 'Não achei o campo de áudio. Recarregue a página (F5).'; return; }
  enviando = true; botaoFalar.classList.add('enviando'); dica.textContent = 'Entendendo a pergunta…';
  const dt = new DataTransfer();
  const ext = /wav/.test(tipo) ? 'wav' : /mp4|aac/.test(tipo) ? 'mp4' : 'webm';
  dt.items.add(new File([blob], `pergunta-${Date.now()}.${ext}`, {type: blob.type || tipo}));
  campo.files = dt.files;
  campo.dispatchEvent(new Event('change', {bubbles: true}));
  setTimeout(() => { if (enviando) { enviando = false; botaoFalar.classList.remove('enviando'); dicaPadrao(); } }, 20000);
}
function fimEnvio() { enviando = false; botaoFalar.classList.remove('enviando'); dicaPadrao(); }
['contextmenu', 'selectstart'].forEach(n => botaoFalar.addEventListener(n, e => e.preventDefault()));
doc.addEventListener('selectstart', e => { if (estado === 'grande') e.preventDefault(); });
botaoFalar.addEventListener('pointerdown', e => {
  e.preventDefault(); liberarVoz(); prepararAudio();
  if (gravador && modoToque) { pararGravacao(true); return; }       // segundo toque: envia
  try { botaoFalar.setPointerCapture(e.pointerId); } catch (x) {}
  comecarGravacao();
});
['pointerup', 'pointercancel', 'lostpointercapture'].forEach(n => botaoFalar.addEventListener(n, soltar));
addEventListener('keydown', e => {
  if (e.code !== 'Space' || e.repeat || estado !== 'grande') return;
  e.preventDefault(); prepararAudio(); comecarGravacao();
});
addEventListener('keyup', e => { if (e.code === 'Space' && estado === 'grande') { e.preventDefault(); pararGravacao(true); } });

// Pede a permissão do microfone já no toque que abre o Solzinho (e não na primeira gravação, quando o
// aviso do navegador interrompia o "segurar para falar"). Fecha o microfone logo em seguida.
let micLiberado = false;
function pedirMicrofone() {
  if (micLiberado || !temMic || !navigator.mediaDevices) return;
  navigator.mediaDevices.getUserMedia({audio: true})
    .then(f => { micLiberado = true; f.getTracks().forEach(t => t.stop()); })
    .catch(() => { dica.textContent = 'Libere o microfone no navegador para falar comigo'; });
}
sol.addEventListener('click', () => { liberarVoz(); prepararAudio(); pedirMicrofone(); abrir(); });
fundo.addEventListener('click', fechar);
painel.querySelector('#sol-fechar').addEventListener('click', fechar);
painel.querySelector('#sol-ver').addEventListener('click', verResposta);

// ---------------------------------------------------------------- comandos do app (cada id é atendido uma vez)
const feitos = new Set(JSON.parse(sessionStorage.getItem('solFeitos') || '[]'));
function cmd(c) {
  if (!c || feitos.has(c.id)) return;
  feitos.add(c.id); sessionStorage.setItem('solFeitos', JSON.stringify([...feitos].slice(-50)));
  if (c.tipo !== 'config') fimEnvio();
  if (c.tipo === 'config') { temMic = c.texto === 'mic'; if (c.voz) vozServidor = c.voz; }
  else if (c.tipo === 'pensar') pensar();
  else if (c.tipo === 'responder') responder(c.texto, c.voz);
  else if (c.tipo === 'erro') { esperando = false; tQuase.forEach(clearTimeout); sol.classList.remove('pensando');
    if (estado === 'grande') terminarFalaAtual().then(() => falar(c.texto, c.voz)); else quadro('aberto'); }
}
window.solVivo = {cmd, abrir, fechar, enviarAudio};
(window.__solFila || []).forEach(cmd); window.__solFila = [];
})();
