// O leitor. Só a página aparece; os controles saem de cena em 2,5 s e voltam com o mouse, o toque ou o teclado.
// Cada página já tem o lugar e o tamanho certos antes de a imagem chegar, e só a vizinhança fica na memória.
import {$, $$, api, cap, esc, n, recado} from '../base.js';
import {titulo} from './obra.js';
import {jeito} from './confirmar.js';

const PEDACO = 2000, PONTOS = 90e6, JUNTAS = {local: 4, online: 2};
const TECLAS = {avancar: ' ', voltar: 'b', proximo: 'n', anterior: 'p', inicio: 'Home', fim: 'End', cheia: 'f', modo: 'm', maior: '+', menor: '-', normal: '0', rolar: 'r'};
const ACAO = {avancar: 'Avançar', voltar: 'Voltar', proximo: 'Próximo capítulo', anterior: 'Capítulo anterior', inicio: 'Ir para o começo', fim: 'Ir para o fim', cheia: 'Tela cheia', modo: 'Trocar o modo', maior: 'Aumentar', menor: 'Diminuir', normal: 'Tamanho normal', rolar: 'Rolar sozinho'};
const DIZ = {' ': 'Espaço', Home: 'Home', End: 'End', Enter: 'Enter', Backspace: 'Backspace', Delete: 'Delete', Insert: 'Insert'}, FIXAS = /^(Arrow|Page|Escape|Tab|Shift|Control|Alt|Meta|F\d|Dead|Unidentified)/;
const MODOS = [['tira', 'Tira'], ['pagina', 'Página'], ['dupla', 'Dupla']];
let R = null, vez = 0, direto = false, adiantado = null, quieta, espera, corrida;
const casa = () => $('#leitor'), pg = () => $('.pg', casa()), calmo = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
export const aberto = () => !!R || !!casa().firstChild;

/* ---------- abrir e fechar ---------- */
export async function abrir(id, {semVolta = false, edicao = null} = {}) {
  const minha = ++vez, mesmo = R?.id === +id && !edicao;
  if (!R && !casa().firstChild) direto = semVolta;
  if (R && !mesmo) { salvar(true); largar(); }
  $$('.topo, main, .pe-pag').forEach(x => { x.inert = true; });
  clearTimeout(espera);
  if (!R) espera = setTimeout(() => { if (minha === vez && !R) recadoGrande('<p class="tit">Abrindo…</p>'); }, 300);
  let d;
  try {
    const pronto = adiantado?.id === +id && !edicao && Date.now() - adiantado.em < 300e3 ? adiantado.d : null;
    adiantado = null;
    d = await (pronto || pedir(id, edicao));
  } catch (e) {
    clearTimeout(espera);
    if (minha !== vez) return;
    if (mesmo) return recado(e.message);
    return recadoGrande(`<p class="tit">Este capítulo não abriu</p><p>${esc(e.message)}</p><div class="fazer">${jeito(e.codigo, e.fonte)}${(e.outras || []).map(x => `<button class="bt" data-l="tentar" data-ed="${x.edicao}">Tentar em ${esc(x.nome)}</button>`).join('')}${e.fora ? `<button class="bt" data-l="fora" data-of="${e.fora.of}" data-ed="${e.fora.ed}">Abrir em ${esc(e.fora.nome)}</button>` : ''}<button class="lk" data-l="denovo">Tentar de novo</button><button class="lk" data-l="sair">Fechar</button></div>`, id);
  }
  clearTimeout(espera);
  if (minha !== vez) return;
  if (mesmo) {  // o programa foi reaberto: os endereços das páginas mudaram, o lugar não
    const antes = onde();  // visto só agora: a pessoa pode ter virado a página enquanto a resposta vinha
    Object.assign(R, {d, vez: d.vez});
    d.paginas.forEach((m, i) => { if (m) R.med[i] = m; });
    R.els.forEach(e => { delete e.dataset.tem; delete e.dataset.erro; soltar(e); });
    arrumar(antes);
    return;
  }
  const g = d.geral || {}, N = d.paginas.length;
  R = {id: +id, d, vez: d.vez, N, med: [...d.paginas], els: new Map(), fila: 0, i: 0, modo: d.obra.modo, dir: d.obra.direcao, deslocar: d.obra.deslocar, zoom: 1, mexeu: false, fim: false, tela: false,
    g: {largura: 800, fundo: 'carvao', ajuste: 'inteira', brilho: 100, seguir: true, velocidade: 3, ...g, teclas: {...TECLAS, ...g.teclas}}};
  montar();
  const p = d.posicao;
  arrumar(!p ? {i: 0, parte: 0, topo: true} : 'geral' in p ? {i: Math.min(N - 1, Math.floor(p.geral * N)), parte: p.geral * N % 1} : {i: p.pagina, parte: p.parte});
  document.title = `${titulo(d.cap)} · ${d.serie.nome} · Estante 3`;
  casa().firstElementChild.focus({preventScroll: true});
  acordar();
}
async function pedir(id, edicao) {
  const r = await fetch(`/api/ler/${id}${edicao ? '?edicao=' + edicao : ''}`).catch(() => null), j = r ? await r.json().catch(() => ({})) : {};
  if (!r?.ok) throw Object.assign(new Error(j.erro || 'A Estante não respondeu. Ela pode ter sido fechada.'), j);
  return j;
}
function largar() {
  parar();
  for (const t of ['tq', 'tc']) clearTimeout(R[t]);
  R.olho?.disconnect();
  R.els.forEach(soltar);
  R = null;
}
export function fechar() {
  if (!aberto()) return;
  vez++;
  clearTimeout(espera);
  if (R) { salvar(true); largar(); }
  clearTimeout(quieta);
  casa().innerHTML = '';
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  $$('.topo, main, .pe-pag').forEach(x => { x.inert = false; });
}
const sair = () => { const s = R?.d.serie.id; direto || !history.length ? location.replace(s ? '#/serie/' + encodeURIComponent(s) : '#/leitura') : history.back(); };
const mudarCap = x => {
  if (!x) return;
  if (x.fora) return void foraDaqui(x.fora);
  location.replace('#/ler/' + x.id);
};
async function foraDaqui(f) {
  try { await api('/api/leitura/abrir', {metodo: 'POST', corpo: {obra_fonte: +f.of, edicao: +f.ed}}); recado('Aberto no navegador.'); } catch (e) { recado(e.message); }
}
function recadoGrande(html, id) {
  casa().innerHTML = `<div class="leitor" role="dialog" aria-modal="true" aria-label="Leitor" tabindex="-1"${id ? ` data-id="${id}"` : ''}><div class="fim-cap" role="status">${html}</div></div>`;
  casa().firstElementChild.focus();
}

/* ---------- a tela ---------- */
const bot = (k, v, t, on) => `<button data-l="${k}" data-v="${v}" aria-pressed="${!!on}">${t}</button>`;
const lista = l => l.length === 1 ? `Falta o ${l[0]}` : l.length < 5 ? `Faltam o ${l.slice(0, -1).join(', o ')} e o ${l.at(-1)}` : `Faltam ${n(l.length)} capítulos, do ${l[0]} ao ${l.at(-1)}`;
function fimDoCap() {
  const {d} = R, p = d.proximo, q = p && (p.numero == null ? esc(p.rotulo) : `o ${cap(p.numero)}`), falta = d.faltam.length > 0;
  return `<div class="fim-cap"><p class="tit">Fim ${d.cap.numero == null ? 'de ' + esc(d.cap.rotulo) : 'do capítulo ' + cap(d.cap.numero)}</p>
    ${falta ? `<p>${lista(d.faltam)}. Nenhuma das suas fontes tem.</p>` : ''}
    ${p ? `<button class="bt" data-l="prox">${p.fora ? `Ler ${q} em ${esc(p.fora.nome)}, no navegador` : `Ler ${q}${falta ? ' mesmo assim' : ''}`}</button>` : `<p>${d.vai ? `A obra vai até o ${cap(d.vai)}, mas nenhuma das suas fontes tem os próximos.` : 'Este é o último capítulo que as suas fontes têm.'}</p>`}
    <button class="lk" data-l="sair">Fechar o leitor</button></div>`;
}
function montar() {
  const {d, modo, g} = R, a = d.anterior, p = d.proximo;
  casa().innerHTML = `<div class="leitor" data-fundo="${g.fundo}" style="--brilho:${g.brilho / 100}" role="dialog" aria-modal="true" aria-label="Leitor" tabindex="-1">
    <div class="barra-l cima"><button class="lk" data-l="sair">Fechar</button><b>${esc(d.serie.nome)}</b><span>${esc(titulo(d.cap))}</span><span class="de-onde">${esc(d.de)}</span>
      <div class="fim"><div class="escolha" role="group" aria-label="Modo de leitura">${MODOS.map(([k, t]) => bot('modo', k, t, k === modo)).join('')}</div><button class="lk" data-l="painel" aria-expanded="${R.painel === true}">Ajustes</button></div></div>
    <div class="pg" tabindex="0" aria-label="Páginas"></div>
    ${painel()}
    <div class="barra-l baixo"><button class="lk" data-l="ant"${a ? '' : ' disabled'}>${a ? 'Anterior' : 'É o primeiro'}</button><input type="range" min="1" max="${R.N}" value="1" aria-label="Página"${R.dir === 'de' && modo !== 'tira' ? ' dir="rtl"' : ''}><span class="num" id="onde"></span><button class="lk" data-l="prox"${p ? '' : ' disabled'}>${p ? 'Próximo' : 'É o último'}</button></div>
    <span class="so-leitor" aria-live="polite" id="diz"></span></div>`;
  const l = casa().firstElementChild, c = pg();
  if (modo === 'tira') c.innerHTML = `<div class="tira"></div>${fimDoCap()}`;
  else c.innerHTML = '<div class="l-folha"></div>';
  c.addEventListener('scroll', rolou, {passive: true});
  c.addEventListener('wheel', roda, {passive: false});
  c.addEventListener('click', toque);
  l.addEventListener('pointermove', e => { if (e.movementX || e.movementY) acordar(); });
  l.addEventListener('focusin', e => { if (e.target.matches(':focus-visible') && e.target.closest('.barra-l')) acordar(); });
  $('.baixo input', l).addEventListener('input', e => { R.mexeu = true; ir(e.target.value - 1); });
  R.olho?.disconnect();
  let primeira = true;
  R.olho = new ResizeObserver(() => { if (primeira) primeira = false; else if (R) arrumar(R.ancora || onde()); });
  R.olho.observe(c);
}
const dizTecla = k => DIZ[k] || (k.length === 1 ? k.toUpperCase() : k);
function painel() {
  const {g, modo} = R, faixa = (k, t, a, b) => `<label>${t}<input type="range" min="${a}" max="${b}" value="${g[k]}" data-lv="${k}"></label>`;
  return `<div class="painel-l" id="painel-l"${R.painel ? '' : ' hidden'}><h2 class="sub">Ajustes</h2>
    ${modo === 'tira' ? `<div class="escolha" role="group" aria-label="Largura">${[[600, 'Estreita'], [800, 'Média'], [1000, 'Larga'], [0, 'A janela toda']].map(([k, t]) => bot('largura', k, t, g.largura === k)).join('')}</div>`
      : `<div class="escolha" role="group" aria-label="Tamanho">${[['inteira', 'Página inteira'], ['largura', 'Pela largura'], ['original', 'Original']].map(([k, t]) => bot('ajuste', k, t, g.ajuste === k)).join('')}</div>
      <div class="escolha" role="group" aria-label="Direção">${bot('dir', 'de', 'Da direita para a esquerda', R.dir === 'de')}${bot('dir', 'ed', 'Da esquerda para a direita', R.dir === 'ed')}</div>
      ${modo === 'dupla' ? `<label class="marca-l"><input type="checkbox" data-lv="deslocar"${R.deslocar ? ' checked' : ''}> Deslocar uma página, se os pares não batem</label>` : ''}`}
    <div class="escolha" role="group" aria-label="Fundo">${bot('fundo', 'carvao', 'Fundo escuro', g.fundo === 'carvao')}${bot('fundo', 'papel', 'Fundo claro', g.fundo === 'papel')}</div>
    ${faixa('brilho', 'Brilho', 30, 100)}${modo === 'tira' ? faixa('velocidade', 'Velocidade ao rolar sozinho', 1, 10) + `<button class="lk" data-l="rolar">${R.rola ? 'Parar de rolar' : 'Rolar sozinho'}</button>` : ''}
    <label class="marca-l"><input type="checkbox" data-lv="seguir"${g.seguir ? ' checked' : ''}> Seguir para o próximo capítulo ao passar do fim</label>
    <h3>Teclas</h3><p class="nota">As setas, Page Up, Page Down e Esc sempre funcionam. O modo e a direção ficam guardados para cada obra.</p>
    <dl class="teclas-l">${Object.entries(ACAO).map(([k, t]) => `<div><dt>${t}</dt><dd><button data-l="tecla" data-v="${k}" aria-label="${t}: ${dizTecla(g.teclas[k])}. Mudar">${R.ouve === k ? 'Aperte a tecla' : esc(dizTecla(g.teclas[k]))}</button></dd></div>`).join('')}</dl></div>`;
}
const repintarPainel = foco => { const x = $('#painel-l'); if (!x) return; const s = x.scrollTop; x.outerHTML = painel(); $('#painel-l').scrollTop = s; if (foco) $(foco, casa())?.focus(); };

/* ---------- medidas e lugares ---------- */
const razao = i => {
  const m = R.med[i];
  if (m) return m.a / m.l;
  const l = R.med.filter(Boolean).map(x => x.a / x.l).sort((a, b) => a - b);
  return l.length ? l[l.length >> 1] : 1.45;
};
function folhas() {
  if (R.modo === 'pagina') return Array.from({length: R.N}, (_, i) => [i]);
  const l = [], so = i => R.med[i] && R.med[i].l > R.med[i].a;
  let i = 0;
  if (!R.deslocar) l.push([i++]);  // a capa fica sozinha
  while (i < R.N) l.push(so(i) || i + 1 >= R.N || so(i + 1) ? [i++] : [i++, i++]);
  return l;
}
function medir() {
  const c = pg(), W = c.clientWidth, H = c.clientHeight;
  if (R.modo === 'tira') {
    R.w = Math.round(Math.min(W, R.g.largura || W) * R.zoom);
    R.tops = [0];
    for (let i = 0; i < R.N; i++) R.tops.push(R.tops[i] + Math.max(1, Math.round(R.w * razao(i))));
  } else R.fs = folhas();
  R.W = W; R.H = H;
}
// um lugar no capítulo: a página e a parte dela que está no meio da tela
function onde() {
  if (R.modo !== 'tira') return {i: R.i, parte: 0};
  const y = Math.max(0, Math.min(R.tops[R.N] - 1, pg().scrollTop + R.H / 2)), i = achar(y);
  return {i, parte: (y - R.tops[i]) / (R.tops[i + 1] - R.tops[i])};
}
function achar(y) {
  let a = 0, b = R.N - 1;
  while (a < b) { const m = (a + b + 1) >> 1; R.tops[m] <= y ? a = m : b = m - 1; }
  return a;
}
// recalcula tudo e volta ao mesmo lugar
function arrumar(p) {
  medir();
  if (R.modo === 'tira') {
    const t = $('.tira', pg());
    t.style.cssText = `width:${R.w}px;height:${R.tops[R.N]}px`;
    R.els.forEach((e, i) => vestir(e, i, R.w, R.tops[i + 1] - R.tops[i], R.tops[i]));
    pg().scrollTop = p.topo ? 0 : Math.round(R.tops[p.i] + p.parte * (R.tops[p.i + 1] - R.tops[p.i]) - R.H / 2);
    pg().scrollLeft = Math.max(0, (R.w - R.W) / 2);
    R.i = p.topo ? 0 : p.i;
    R.ancora = p.topo ? null : p;
    vizinhanca();
    mostrarOnde();
  } else ir(p.i, true);
}
const pedacos = m => m?.p || 1;
function vestir(e, i, w, h, topo) {
  e.style.cssText = `width:${w}px;height:${h}px` + (topo == null ? '' : `;top:${topo}px`);
  const m = R.med[i], q = pedacos(m);
  for (const f of e.children) if (f.dataset.p) {
    const k = +f.dataset.p, a = q > 1 ? Math.round(k * PEDACO / m.a * h) : 0, b = q > 1 ? Math.round(Math.min(m.a, (k + 1) * PEDACO) / m.a * h) : h;
    f.style.cssText = `top:${a}px;height:${b - a}px`;
  }
}
function elemento(i) {
  let e = R.els.get(i);
  if (!e) {
    e = document.createElement('div');
    e.className = 'fl';
    e.dataset.i = i;
    e.dataset.n = i + 1;
    R.els.set(i, e);
  }
  return e;
}

// tirar o endereço devolve a memória da imagem na hora
function soltar(e) {
  $$('img', e).forEach(f => f.removeAttribute('src'));
  e.replaceChildren();
}

/* ---------- imagens: a atual, três à frente e uma atrás ---------- */
function querer() {
  const quer = [];  // [página, pedaço], na ordem de urgência
  if (R.modo === 'tira') {
    const y = pg().scrollTop, a = achar(y), z = achar(y + R.H);
    const perto = (i, de, ate) => {
      const q = pedacos(R.med[i]), h = R.tops[i + 1] - R.tops[i];
      for (let k = 0; k < q; k++) { const t = R.tops[i] + (q > 1 ? k * PEDACO / R.med[i].a * h : 0), b = q > 1 ? t + PEDACO / R.med[i].a * h : R.tops[i + 1]; if (b >= de && t <= ate) quer.push([i, k]); }
    };
    for (let i = a; i <= z; i++) perto(i, y, y + R.H);
    for (let i = a; i < R.N && (i <= z + 3 || R.tops[i] < y + 3 * R.H); i++) perto(i, y, Math.max(y + 4 * R.H, i <= z + 3 && pedacos(R.med[i]) === 1 ? 1e9 : 0));
    for (let i = a; i >= Math.max(0, a - 1); i--) perto(i, y - 1.5 * R.H, y);
  } else {
    const f = R.fs.findIndex(x => x.includes(R.i));
    for (const k of [f, f + 1, f + 2, f + 3, f - 1]) for (const i of R.fs[k] || []) for (let q = 0; q < pedacos(R.med[i]); q++) quer.push([i, q]);
  }
  const vistos = new Map();
  let soma = 0;
  for (const [i, k] of quer) {
    if (vistos.get(i)?.has(k)) continue;
    const m = R.med[i], pt = m ? m.l * Math.min(m.a, pedacos(m) > 1 ? PEDACO : m.a) : 3e6;
    if (vistos.size > 1 && soma + pt > PONTOS) break;
    soma += pt;
    vistos.has(i) ? vistos.get(i).add(k) : vistos.set(i, new Set([k]));
  }
  return vistos;
}
function vizinhanca() {
  const quer = querer(), pai = R.modo === 'tira' && $('.tira', pg());
  R.quer = quer;
  R.els.forEach((e, i) => {
    if (!quer.has(i)) { soltar(e); e.remove(); R.els.delete(i); return; }
    for (const f of [...e.children]) if (f.dataset.p && !quer.get(i).has(+f.dataset.p)) { f.removeAttribute('src'); f.remove(); }
  });
  for (const i of quer.keys()) {
    const e = elemento(i);
    if (pai && !e.isConnected) { pai.append(e); vestir(e, i, R.w, R.tops[i + 1] - R.tops[i], R.tops[i]); }
  }
  puxar();
  if (R.i >= R.N - 3 && R.mexeu) adiantar();
}
function puxar() {
  const r = R, limite = JUNTAS[r.d.online ? 'online' : 'local'];
  for (const [i, ks] of r.quer) {
    const e = r.els.get(i);
    if (!e || e.dataset.erro) continue;
    if (!r.med[i]) {
      if (r.fila >= limite) return;
      if (!e.dataset.mede) { e.dataset.mede = '1'; r.fila++; medida(r, i, e).finally(() => { r.fila--; if (R === r) puxar(); }); }
      continue;
    }
    for (const k of ks) {
      if ($(`[data-p="${k}"]`, e)) continue;
      if (r.fila >= limite) return;
      r.fila++;
      trazer(r, i, k, e).finally(() => { r.fila--; if (R === r) puxar(); });
    }
  }
}
async function medida(r, i, e) {
  try {
    const m = await responde(r, i);
    if (R !== r || !m) return;
    const antes = onde(), topo = r.modo === 'tira' && pg().scrollTop === 0;
    r.med[i] = m;
    if (r.d.obra.decidir && !r.d.obra.escolheu && !r.mexeu && r.modo === 'pagina' && m.a / m.l > 2.2) { r.d.obra.decidir = false; return trocarModo('tira', false); }
    if (r.modo === 'tira') arrumar(topo ? {topo: true} : r.ancora || antes); else mostrar();
  } catch (x) { if (R === r) falhou(i, e, x.message, x); } finally { delete e.dataset.mede; }
}
// a medida também diz por que uma página não abriu
async function responde(r, i) {
  const x = await fetch(`/api/ler/medida/${r.vez}/${i}`).catch(() => null);
  if (x?.ok) return x.json();
  if (x?.status === 404) {  // o programa foi reaberto
    if (!r.renova) { r.renova = true; abrir(r.id).finally(() => { r.renova = false; }); }
    return null;
  }
  const j = await x?.json().catch(() => null);
  throw Object.assign(new Error(j?.erro || 'A Estante não respondeu.'), {codigo: j?.codigo, fonte: j?.fonte});
}
async function trazer(r, i, k, e) {
  const f = new Image(), q = pedacos(r.med[i]);
  f.alt = k ? '' : `Página ${i + 1}`;
  f.dataset.p = k;
  f.draggable = false;
  f.src = `/api/ler/pagina/${r.vez}/${i}${q > 1 ? '?p=' + k : ''}`;
  const marca = document.createElement('i');  // guarda o lugar enquanto a imagem abre: assim ninguém pede duas vezes
  marca.dataset.p = k;
  e.append(marca);
  try {
    await f.decode();  // aberta antes de aparecer: a rolagem não espera por ela
    if (R !== r || !marca.isConnected && !e.contains(marca)) return;
    marca.replaceWith(f);
    e.dataset.tem = '1';
    if (r.modo === 'tira') vestir(e, i, r.w, r.tops[i + 1] - r.tops[i], r.tops[i]); else vestir(e, i, parseInt(e.style.width) || 1, parseInt(e.style.height) || 1);
  } catch {
    const vale = e.contains(marca);
    marca.remove();
    if (R !== r || !vale) return;
    try { const m = await responde(r, i); if (m && R === r) falhou(i, e, 'Esta página não abriu.'); } catch (x) { if (R === r) falhou(i, e, x.message, x); }
  }
}
function falhou(i, e, t, x) {
  e.dataset.erro = '1';
  e.innerHTML = `<div class="nao-veio"><p>Página ${i + 1}. ${esc(t)}</p>${jeito(x?.codigo, x?.fonte)}<button class="bt vaz" data-l="repetir" data-v="${i}">Tentar de novo</button></div>`;
}
async function adiantar() {
  const p = R.d.proximo;
  if (!p || p.fora || adiantado?.id === p.id) return;
  const eu = adiantado = {id: p.id, em: Date.now(), d: null};
  eu.d = pedir(p.id).then(d => { if (d.paginas[0]) new Image().src = `/api/ler/pagina/${d.vez}/0${d.paginas[0].p ? '?p=0' : ''}`; return d; });
  eu.d.catch(() => { if (adiantado === eu) adiantado = null; });
}

// a pessoa concluiu no WebView visível: o que não abriu por isso tenta de novo
document.addEventListener('confirmado', () => {
  const parou = $('.leitor[data-id] [data-wv]', casa());
  if (parou) return void abrir(parou.closest('[data-id]').dataset.id);
  if (!R) return;
  for (const x of R.els.values()) if (x.dataset.erro && $('[data-wv]', x)) { delete x.dataset.erro; x.replaceChildren(); }
  puxar();
});

/* ---------- andar ---------- */
function mostrarOnde() {
  if (!$('#onde')) return;
  const f = R.modo === 'dupla' ? R.fs.find(x => x.includes(R.i)) : null, t = `${f?.length === 2 ? `${f[0] + 1} e ${f[1] + 1}` : R.i + 1} de ${R.N}`;
  $('#onde').textContent = t;
  $('.baixo input', casa()).value = R.i + 1;
  clearTimeout(corrida);
  corrida = setTimeout(() => { if (R && $('#diz')) $('#diz').textContent = 'Página ' + t; }, 700);
}
let pedido = 0;
function rolou() {
  if (pedido || !R || R.modo !== 'tira') return;
  pedido = requestAnimationFrame(() => {
    pedido = 0;
    if (!R || R.modo !== 'tira') return;
    const p = onde();
    if (R.ancora && Math.abs(p.i + p.parte - R.ancora.i - R.ancora.parte) > .002) R.ancora = null;
    if (p.i !== R.i) { R.i = p.i; mostrarOnde(); }
    vizinhanca();
    if (R.mexeu && !R.ancora) anotar();
    if (R.mexeu && pg().scrollTop + R.H >= R.tops[R.N] - 4) terminou();
  });
}
function ir(i, ja) {
  i = Math.max(0, Math.min(R.N - 1, i));
  if (R.modo === 'tira') { R.ancora = null; pg().scrollTop = R.tops[i]; if (!i) pg().scrollTop = 0; return; }
  R.acabou = false;
  R.i = (R.fs.find(x => x.includes(i)) || [i])[0];
  mostrar();
  pg().scrollTo(R.dir === 'de' ? pg().scrollWidth : 0, 0);
  if (!ja) R.mexeu = true;
  if (R.mexeu) anotar();
  if (R.mexeu && R.fs.at(-1).includes(R.i)) terminou();
}
function mostrar() {
  R.fs = folhas();
  if (R.acabou) return;
  const f = R.fs.find(x => x.includes(R.i)), c = $('.l-folha', pg()), W = R.W / f.length, z = R.zoom;
  const um = i => { const r = razao(i), m = R.med[i]; const w = R.g.ajuste === 'original' && m ? m.l / devicePixelRatio : R.g.ajuste === 'largura' ? W : Math.min(W, R.H / r); return [Math.round(w * z), Math.round(w * z * r)]; };
  const els = f.map(i => { const e = elemento(i), [w, h] = um(i); vestir(e, i, w, h); return e; });
  c.className = `l-folha${R.dir === 'de' ? ' dir' : ''}`;
  if (els.length !== c.children.length || els.some((e, k) => c.children[k] !== e)) c.replaceChildren(...els);
  vizinhanca();
  mostrarOnde();
}
function virar(s) {
  const c = pg(), sobra = c.scrollHeight - c.clientHeight;
  if (R.modo === 'tira') {
    if (s > 0 && c.scrollTop >= sobra - 2) return passarDoFim();
    R.mexeu = true;
    return c.scrollBy({top: s * R.H * .86, behavior: calmo() ? 'auto' : 'smooth'});
  }
  if (sobra > 4 && !R.acabou && (s > 0 ? c.scrollTop < sobra - 4 : c.scrollTop > 4)) return c.scrollBy({top: s * R.H * .86, behavior: calmo() ? 'auto' : 'smooth'});
  const f = R.fs.findIndex(x => x.includes(R.i)) + s;
  R.mexeu = true;
  if (R.acabou) return s > 0 ? passarDoFim() : ir(R.i);
  if (f >= R.fs.length) {
    R.acabou = true;
    $('.l-folha', c).className = 'l-folha';
    $('.l-folha', c).innerHTML = fimDoCap();
    adiantar();
    return terminou();
  }
  if (f >= 0) ir(R.fs[f][0]);
}
const passarDoFim = () => { const p = R.d.proximo; if (R.g.seguir && p && !p.fora && !R.d.faltam.length) mudarCap(p); else acordar(); };
let empurra = 0, chegou = 0;
function roda(e) {
  if (e.ctrlKey) { e.preventDefault(); return aumentar(e.deltaY < 0 ? 1.1 : 1 / 1.1); }
  R.mexeu = true;
  if (e.deltaY < 0) parar();
  const c = pg(), fundo = c.scrollTop + c.clientHeight >= c.scrollHeight - 2;
  if (R.modo === 'tira') {  // passar do fim precisa de vontade: chegar, parar um instante e continuar rolando
    if (!fundo || e.deltaY <= 0) { empurra = chegou = 0; return; }
    const agora = performance.now();
    chegou ||= agora;
    if (agora - chegou > 450 && (empurra += e.deltaY) > 350) { empurra = chegou = 0; passarDoFim(); }
    return;
  }
  if (c.scrollHeight > c.clientHeight + 4) return;
  e.preventDefault();
  const agora = performance.now();
  if (agora - chegou < 180) return;
  chegou = agora;
  virar(e.deltaY > 0 ? 1 : -1);
}
function toque(e) {
  if (e.target.closest('button, a')) return;
  if (R.painel) return abrirPainel(false);
  const f = e.clientX / innerWidth;
  if (R.modo === 'tira' || f >= .33 && f <= .67) return casa().firstElementChild.classList.contains('quieto') ? acordar() : dormir();
  virar((f < .33) === (R.dir === 'de') ? 1 : -1);
}
function aumentar(x) {
  const p = R.modo === 'tira' ? R.ancora || onde() : {i: R.i, parte: 0};
  R.zoom = x === 0 ? 1 : Math.max(.4, Math.min(4, R.zoom * x));
  if (R.modo === 'tira') arrumar(p); else { medir(); mostrar(); }
}
function trocarModo(m, guarda = true) {
  const p = onde(), painelAberto = R.painel;
  parar();
  if (guarda) { R.d.obra.escolheu = true; daObra({modo: m}); }
  R.modo = m;
  R.zoom = 1;
  R.acabou = false;
  R.els.forEach(soltar);
  R.els.clear();
  R.painel = painelAberto;
  montar();
  arrumar(R.mexeu || p.i ? p : {i: 0, parte: 0, topo: true});
}
function parar() { if (R?.rola) { cancelAnimationFrame(R.rola); R.rola = 0; repintarPainel(); } }
function rolar() {
  if (R.rola) return parar();
  if (R.modo !== 'tira') return;
  let antes = performance.now(), y = pg().scrollTop;
  R.mexeu = true;
  const anda = t => {
    if (!R) return;
    if (Math.abs(pg().scrollTop - y) > 3) y = pg().scrollTop;  // a pessoa rolou junto
    y += R.g.velocidade * 28 * Math.min(100, t - antes) / 1000;
    antes = t;
    pg().scrollTop = y;
    if (pg().scrollTop + R.H >= pg().scrollHeight - 1) return parar();
    R.rola = requestAnimationFrame(anda);
  };
  R.rola = requestAnimationFrame(anda);
  repintarPainel();
}

/* ---------- guardar ---------- */
// 1,5 s depois de parar, ou a cada 10 s numa rolagem que não para
function anotar() {
  clearTimeout(R.tq);
  R.tq = setTimeout(() => salvar(), 1500);
  R.tc ||= setTimeout(() => { if (R) salvar(); }, 10000);
}
function mandar(corpo, saindo) {
  return fetch(`/api/ler/${R.id}/parou`, {method: 'POST', keepalive: saindo, headers: {'X-Estante': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({edicao: R.d.edicao, paginas: R.N, ...corpo})}).then(r => r.ok, () => false);
}
function salvar(saindo) {
  clearTimeout(R.tq);
  clearTimeout(R.tc);
  R.tc = 0;
  if (!R.mexeu || R.acabou) return;
  const p = onde(), r = R, chave = p.i + p.parte;
  if (R.fim && p.i >= R.N - 2 || chave === R.salvo) return;
  R.salvo = chave;
  mandar({pagina: p.i, parte: Math.max(0, Math.min(1, p.parte))}, saindo).then(ok => { if (!ok && R === r) { r.salvo = null; if (!saindo) r.tq = setTimeout(() => { if (R === r) salvar(); }, 5000); } });
}
function terminou() {
  if (R.fim) return;
  R.fim = true;
  clearTimeout(R.tq);
  const r = R;
  mandar({pagina: R.N - 1, parte: 1, fim: true}, true).then(ok => { if (!ok && R === r) r.fim = false; });
}
const guardarGeral = d => api('/api/ler/ajustes', {metodo: 'PUT', corpo: d}).catch(e => recado(e.message));
const daObra = d => api('/api/ler/obra/' + encodeURIComponent(R.d.serie.id), {metodo: 'PUT', corpo: d}).catch(e => recado(e.message));

/* ---------- controles ---------- */
function dormir() { clearTimeout(quieta); casa().firstElementChild?.classList.add('quieto'); }
// ao virar pelo teclado só a barra de baixo aparece: basta o número da página
function acordar(soBaixo) {
  const l = casa().firstElementChild;
  if (!l) return;
  l.classList.remove('quieto');
  l.classList.toggle('so-baixo', soBaixo === true);
  clearTimeout(quieta);
  quieta = setTimeout(() => { if (!R?.painel) l.classList.add('quieto'); }, soBaixo === true ? 1200 : 2500);
}
function abrirPainel(sim) {
  R.painel = sim;
  R.ouve = null;
  repintarPainel();
  const b = $('[data-l="painel"]', casa());
  b.setAttribute('aria-expanded', sim);
  acordar();
  if (sim) $('#painel-l button').focus(); else (R.comMouse ? pg() : b).focus({preventScroll: true});
}
const cheia = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => {});
const FAZ = {avancar: () => virar(1), voltar: () => virar(-1), proximo: () => mudarCap(R.d.proximo), anterior: () => mudarCap(R.d.anterior), inicio: () => { R.mexeu = true; ir(0); }, fim: () => { R.mexeu = true; ir(R.N - 1); }, cheia,
  modo: () => trocarModo(MODOS[(MODOS.findIndex(x => x[0] === R.modo) + 1) % 3][0]), maior: () => aumentar(1.15), menor: () => aumentar(1 / 1.15), normal: () => aumentar(0), rolar};

document.addEventListener('click', e => {
  const b = e.target.closest('#leitor [data-l]');
  if (!b) return;
  const {l, v} = b.dataset;
  if (l === 'sair') return sair();
  if (l === 'fora') return void foraDaqui(b.dataset);
  if (l === 'denovo') return void abrir(b.closest('[data-id]').dataset.id);
  if (l === 'tentar') return void abrir(b.closest('[data-id]').dataset.id, {edicao: b.dataset.ed});
  if (!R) return;
  const foco = `[data-l="${l}"]${v ? `[data-v="${v}"]` : ''}`;
  if (l === 'ant') return mudarCap(R.d.anterior);
  if (l === 'prox') return mudarCap(R.d.proximo);
  if (l === 'painel') { R.comMouse = e.detail > 0; return abrirPainel(!R.painel); }
  if (l === 'rolar') { rolar(); return devolver(e, foco); }
  if (l === 'tecla') { R.ouve = R.ouve === v ? null : v; return repintarPainel(foco); }
  if (l === 'repetir') { const x = R.els.get(+v); if (x) { delete x.dataset.erro; x.replaceChildren(); puxar(); } return; }
  if (l === 'modo') trocarModo(v);
  else if (l === 'dir') { R.dir = v; daObra({direcao: v}); const i = R.i; montar(); arrumar({i, parte: 0}); }
  else {
    const p = R.modo === 'tira' ? R.ancora || onde() : {i: R.i, parte: 0}, x = l === 'largura' ? +v : v;
    R.g[l] = x;
    guardarGeral({[l]: x});
    if (l === 'fundo') casa().firstElementChild.dataset.fundo = v; else { R.zoom = 1; arrumar(p); }
    repintarPainel();
  }
  devolver(e, foco);
  acordar();
});
// clicou com o mouse: o teclado volta para a página, e Espaço avança; veio pelo teclado: continua no botão
const devolver = (e, foco) => (e.detail ? pg() : $(foco, casa()))?.focus({preventScroll: true});
document.addEventListener('input', e => {
  const k = e.target.dataset?.lv;
  if (!k || !R || !['brilho', 'velocidade'].includes(k)) return;
  R.g[k] = +e.target.value;
  if (k === 'brilho') casa().firstElementChild.style.setProperty('--brilho', R.g.brilho / 100);
});
document.addEventListener('change', e => {
  const k = e.target.dataset?.lv;
  if (!k || !R) return;
  if (k === 'deslocar') { R.deslocar = e.target.checked; daObra({deslocar: R.deslocar}); medir(); ir(R.i, true); }
  else guardarGeral({[k]: k === 'seguir' ? (R.g.seguir = e.target.checked) : +e.target.value});
});
function ouvirTecla(e) {
  e.preventDefault();
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, a = R.ouve;
  if (/^(Shift|Control|Alt|Meta)$/.test(k)) return;
  R.ouve = null;
  if (k !== 'Escape') {
    const ja = Object.keys(R.g.teclas).find(x => x !== a && R.g.teclas[x] === k);
    if (FIXAS.test(k)) recado('Essa tecla já tem outro uso.');
    else if (ja) recado(`Essa tecla já é de “${ACAO[ja]}”.`);
    else { R.g.teclas = {...R.g.teclas, [a]: k}; guardarGeral({teclas: R.g.teclas}); }
  }
  repintarPainel(`[data-l="tecla"][data-v="${a}"]`);
}
document.addEventListener('keydown', e => {
  if (!aberto()) return;
  if (R?.ouve) { e.stopImmediatePropagation(); return ouvirTecla(e); }
  const k = e.key;
  if (k === 'Tab') {
    const f = $$('button:not(:disabled), input, .pg', casa()).filter(x => x.offsetParent !== null || x.matches('.pg')), i = f.indexOf(document.activeElement);
    if (f.length && (e.shiftKey ? i <= 0 : i === f.length - 1)) { e.preventDefault(); f.at(e.shiftKey ? -1 : 0).focus(); }
    return acordar();
  }
  if (e.ctrlKey || e.altKey || e.metaKey) {
    if (e.ctrlKey && /^[k]$/i.test(k)) { e.preventDefault(); e.stopImmediatePropagation(); }
    if (R && e.ctrlKey && /^[-+=0]$/.test(k)) { e.preventDefault(); aumentar(k === '0' ? 0 : k === '-' ? 1 / 1.15 : 1.15); }
    return;
  }
  e.stopImmediatePropagation();  // o resto da Estante não ouve enquanto o leitor está aberto
  if (k === 'Escape') { e.preventDefault(); return R?.painel ? abrirPainel(false) : sair(); }
  if (!R || e.target.matches('input') && !/^(Page|Escape)/.test(k)) return;
  if (e.target.matches('button') && (k === ' ' || k === 'Enter')) return;
  const tira = R.modo === 'tira', suave = calmo() ? 'auto' : 'smooth', c = pg(), larga = c.scrollWidth > c.clientWidth + 4;
  let feito = true;
  if (k === ' ' && e.shiftKey) virar(-1);
  else if (k === 'ArrowDown' || k === 'ArrowUp') {
    const s = k === 'ArrowDown' ? 1 : -1;
    if (tira && s > 0 && c.scrollTop + c.clientHeight >= c.scrollHeight - 2 && !e.repeat) passarDoFim();
    else if (tira || c.scrollHeight > c.clientHeight + 4) { R.mexeu = true; c.scrollBy({top: s * R.H * .28, behavior: e.repeat ? 'auto' : suave}); } else virar(s);
  } else if (k === 'ArrowRight' || k === 'ArrowLeft') {
    const s = k === 'ArrowRight' ? 1 : -1;
    if (larga && !R.acabou && (s > 0 ? c.scrollLeft < c.scrollWidth - c.clientWidth - 4 : c.scrollLeft > 4)) c.scrollBy({left: s * R.W * .5, behavior: suave});
    else if (tira) { R.mexeu = true; ir(R.i + s); } else virar(R.dir === 'de' ? -s : s);
  } else if (k === 'PageDown' || k === 'PageUp') virar(k === 'PageDown' ? 1 : -1);
  else {
    const t = k.length === 1 ? k.toLowerCase() : k, a = Object.keys(ACAO).find(x => R.g.teclas[x] === t) || (t === '=' && R.g.teclas.maior === '+' ? 'maior' : null);
    if (a) FAZ[a](); else feito = false;
  }
  if (feito) { e.preventDefault(); if (R) acordar(true); }
}, true);
addEventListener('pagehide', () => { if (R) salvar(true); });
document.addEventListener('visibilitychange', () => { if (document.hidden && R) { parar(); salvar(true); } });
