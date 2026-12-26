// Modo TV: capas grandes numa sala escura, para usar de longe. Direcional ou alavanca escolhem, A abre, B sai, X sorteia, LB e RB trocam
// de lista. No teclado: setas, Enter, Esc, S e Tab. O navegador lê o controle sozinho, e só quando a janela da Estante está na frente.
import {$, $$, api, cap, esc, n, recado} from './base.js';
import {acervo, capa, estado, jaAberto, nome, tempoAberto} from './obras.js';
import {naTela as jogosNaTela} from './jogos.js';
import {VISOES, naTela as obrasNaTela} from './leitura/biblioteca.js';
import * as Leitor from './leitura/leitor.js';

const LIMITE = 300, casa = $('#tv'), V = {aberto: false, lendo: false, parte: 'jogos', i: 0, l: [], antes: null, cheia: false};
export const aberto = () => V.aberto;
const calmo = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const recentes = l => [...l].sort((a, b) => (b.jogado_em || b.lido_em || 0) - (a.jogado_em || a.lido_em || 0));

function lista(parte) {
  const daTela = (parte === 'jogos' ? jogosNaTela : obrasNaTela)().map(x => acervo.porId.get(x.t + x.id)).filter(Boolean);
  if (daTela.length) return daTela;
  return recentes(parte === 'jogos' ? acervo.jogos : acervo.series.filter(VISOES.andamento[1]).length ? acervo.series.filter(VISOES.andamento[1]) : acervo.series);
}
export function abrir(parte) {
  if (V.aberto) return;
  V.antes = document.activeElement;
  Object.assign(V, {aberto: true, lendo: false, parte: parte === 'leitura' ? 'leitura' : 'jogos', i: 0});
  desenhar();
  document.documentElement.requestFullscreen?.().then(() => { V.cheia = true; }).catch(() => {});  // vindo do controle, o navegador pode não deixar
}
export function fechar() {
  if (!V.aberto) return;
  Object.assign(V, {aberto: false, lendo: false});
  casa.hidden = true;
  casa.innerHTML = '';
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  V.cheia = false;
  (V.antes?.isConnected && V.antes !== document.body ? V.antes : $('main')).focus({preventScroll: true});
}
document.addEventListener('fullscreenchange', () => { if (V.cheia && !document.fullscreenElement) { V.cheia = false; if (V.aberto && !V.lendo) fechar(); } });

function desenhar() {
  const toda = lista(V.parte), jogos = V.parte === 'jogos';
  V.l = toda.slice(0, LIMITE);
  V.i = Math.max(0, Math.min(V.i, V.l.length - 1));
  casa.hidden = false;
  casa.innerHTML = `<div class="tv-cab"><h1 class="pag">${jogos ? 'Jogos' : 'Leitura'}</h1><p class="tv-dicas"><span><b>A</b> ${jogos ? 'jogar' : 'ler'}</span><span><b>X</b> sortear</span><span><b>LB RB</b> ${jogos ? 'leitura' : 'jogos'}</span><span><b>B</b> sair</span></p><button class="lk" data-tv-sair>Sair do modo TV</button></div>
    <div class="tv-grade" role="listbox" aria-label="${jogos ? 'Jogos' : 'Obras'}">${V.l.length ? V.l.map((x, i) => `<button role="option" tabindex="-1" data-tv="${i}" aria-label="${esc(nome(x))}">${capa(x)}</button>`).join('') : `<p class="tit">${jogos ? 'Nenhum jogo para mostrar.' : 'Nenhuma obra para mostrar.'}</p>`}</div>
    <div class="tv-pe" aria-live="polite"></div>`;
  escolher(V.i, true);
}
function escolher(i, seco) {
  if (!V.l.length) return casa.querySelector('[data-tv-sair]').focus();
  V.i = Math.max(0, Math.min(V.l.length - 1, i));
  $$('[data-tv]', casa).forEach((b, k) => b.setAttribute('aria-selected', k === V.i));
  const b = $(`[data-tv="${V.i}"]`, casa);
  b.focus({preventScroll: true});
  b.scrollIntoView({block: 'center', behavior: seco || calmo() ? 'auto' : 'smooth'});
  pe();
}
function pe() {
  const x = V.l[V.i];
  $('.tv-pe', casa).innerHTML = x ? `<p class="tit">${esc(nome(x))}</p><p class="ap">${jaAberto(x.id) ? tempoAberto(x.id) : estado(x)}${V.l.length === LIMITE ? `. As primeiras ${n(LIMITE)} da lista` : ''}</p>` : '';
}
/** O acervo mudou, ou um jogo abriu ou fechou. */
export function mudou() { if (V.aberto && !V.lendo) { const quem = V.l[V.i]?.id; V.l = V.l.map(x => acervo.porId.get(x.t + x.id) || x); if (quem) pe(); } }

function mover(dx, dy) {
  const bs = $$('[data-tv]', casa);
  if (!bs.length) return;
  const cols = Math.max(1, bs.filter(b => b.offsetTop === bs[0].offsetTop).length), i = V.i + dx + dy * cols;
  if (dy && i >= bs.length) return Math.floor(V.i / cols) < Math.floor((bs.length - 1) / cols) ? escolher(bs.length - 1) : null;
  if (i >= 0 && i < bs.length) escolher(i);
}
function sortear() { if (V.l.length > 1) { let i; do i = Math.floor(Math.random() * V.l.length); while (i === V.i); escolher(i); } }
function trocar() { V.parte = V.parte === 'jogos' ? 'leitura' : 'jogos'; V.i = 0; desenhar(); }
async function usar() {
  const x = V.l[V.i];
  if (!x || V.indo) return;
  V.indo = true;
  try {
    if (x.t === 'jogo') {
      if (jaAberto(x.id)) return;
      if (x.fora_desde) return recado('Este jogo não está mais no lugar.');
      await api(`/api/jogo/${encodeURIComponent(x.id)}/abrir`, {metodo: 'POST', corpo: {fonte: 0}});
      return recado(`Abrindo ${nome(x)}.`);
    }
    const {aqui, site} = await api('/api/hoje?serie=' + encodeURIComponent(x.id));
    if (aqui) { V.lendo = true; casa.hidden = true; location.hash = '#/ler/' + aqui.id; }
    else if (site) { await api('/api/leitura/abrir', {metodo: 'POST', corpo: {obra_fonte: site.of, edicao: site.ed}}); recado(`Capítulo ${cap(site.numero)} aberto no navegador.`); }
    else recado('Não há um próximo capítulo para abrir.');
  } catch (e) { recado(e.message); } finally { V.indo = false; }
}
/** O leitor aberto daqui fechou: a sala volta. */
export function mudouRota(r) { if (V.aberto && V.lendo && r !== 'ler') { V.lendo = false; desenhar(); } }

casa.addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  e.stopPropagation();
  if ('tvSair' in b.dataset) fechar(); else { escolher(+b.dataset.tv, true); usar(); }
});
const TECLAS = {ArrowLeft: () => mover(-1, 0), ArrowRight: () => mover(1, 0), ArrowUp: () => mover(0, -1), ArrowDown: () => mover(0, 1), Home: () => escolher(0), End: () => escolher(V.l.length - 1),
  Enter: usar, ' ': usar, Escape: fechar, Backspace: fechar, Tab: trocar, s: sortear, S: sortear};
document.addEventListener('keydown', e => {
  if (!V.aberto || V.lendo) return;
  if (e.ctrlKey || e.altKey || e.metaKey) { if (e.key.toLowerCase() === 'k') { e.preventDefault(); e.stopImmediatePropagation(); } return; }
  e.stopImmediatePropagation();
  if (e.key === 'Enter' && e.target.matches?.('[data-tv-sair]')) return;
  if (TECLAS[e.key]) { e.preventDefault(); TECLAS[e.key](); }
}, true);

/* ---------- o controle ---------- */
const noLeitor = k => () => (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true}));
const NA_TV = {0: usar, 1: fechar, 2: sortear, 4: trocar, 5: trocar, 9: fechar, cima: TECLAS.ArrowUp, baixo: TECLAS.ArrowDown, esq: TECLAS.ArrowLeft, dir: TECLAS.ArrowRight};
const LENDO = {0: noLeitor(' '), 1: noLeitor('Escape'), cima: noLeitor('ArrowUp'), baixo: noLeitor('ArrowDown'), esq: noLeitor('ArrowLeft'), dir: noLeitor('ArrowRight')};
const FORA = {9: () => abrir(/^#\/(leitura|serie)/.test(location.hash) ? 'leitura' : 'jogos')};
const segura = {};  // o que está apertado, e quando repete
let olhando = false;
function olhar(agora) {
  const pads = [...navigator.getGamepads()].filter(Boolean);
  olhando = pads.length > 0;
  if (!olhando) return;
  requestAnimationFrame(olhar);
  const frente = document.hasFocus(), pronto = acervo.busca && !$('dialog[open]'), mapa = Leitor.aberto() ? LENDO : V.aberto ? NA_TV : FORA;
  for (const p of pads) {
    const [x = 0, y = 0] = p.axes, b = i => !!p.buttons[i]?.pressed;
    const agoraVale = {0: b(0), 1: b(1), 2: b(2), 4: b(4), 5: b(5), 9: b(9), cima: b(12) || y < -.6, baixo: b(13) || y > .6, esq: b(14) || x < -.6, dir: b(15) || x > .6};
    for (const [k, sim] of Object.entries(agoraVale)) {
      const id = p.index + k, t = segura[id];
      if (!sim) { delete segura[id]; continue; }
      if (t && (isNaN(k) ? agora < t : true)) continue;  // os botões não repetem; as direções, sim
      segura[id] = agora + (t ? 130 : 420);
      if (frente && pronto) mapa[k]?.();  // com um jogo na frente, o controle é dele
    }
  }
}
const comeca = () => { if (!olhando) { olhando = true; requestAnimationFrame(olhar); } };
addEventListener('gamepadconnected', comeca);
if ([...navigator.getGamepads?.() || []].some(Boolean)) comeca();
