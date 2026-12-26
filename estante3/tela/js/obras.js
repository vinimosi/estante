// Jogos e séries: o acervo na memória da tela, nomes, capas e o que se diz de cada obra.
import {$$, api, cap, esc, faz, n, pl, semAcento, tempo} from './base.js';

export const acervo = {jogos: [], series: [], porId: new Map(), abertos: new Map()};
export const guardarAbertos = l => { acervo.abertos = new Map(l.map(a => [a.id, {...a, lido: Date.now()}])); };
export async function lerAcervo() {
  const d = await api('/api/acervo');
  for (const j of d.jogos) j.t = 'jogo';
  for (const s of d.series) s.t = 'serie';
  acervo.jogos = d.jogos;
  acervo.series = d.series;
  acervo.contas = d.contas;
  acervo.porId = new Map([...d.jogos, ...d.series].map(x => [x.t + x.id, x]));
  acervo.busca = [...d.jogos.map(x => [x, semAcento(`${nome(x)} ${x.nome} ${x.estudio || ''}`), 'Jogo']),
    ...d.series.map(x => [x, semAcento([x.nome, x.autor || '', ...x.nomes].join(' ')), x.tipo || 'Leitura'])];
}

const hash = t => [...String(t)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
// o nome da pasta de um jogo costuma vir grudado e com a versão: "MeuJogo-0.5-pc" vira "Meu Jogo"
// O que veio da loja, o que você escreveu e o que já tem espaço ("Half-Life 2") aparece como está.
const pontos = t => t.replace(/(\d) (?=\d)/g, '$1.');  // a versão de uma pasta pode ter ficado "0 95"
export const nome = x => x.t !== 'jogo' || x.escrito || /\s/.test(pontos(x.nome)) ? x.nome : pontos(x.nome).replace(/([a-z])([A-Z][a-z])/g, '$1 $2')
  .replace(/[-_ ]*(update ?\d+|v?\d+\.\d+[\w.]*(-pc)?)$/i, '').replace(/[_-](?=\w)/g, ' ').trim() || x.nome;
export const rota = x => `#/${x.t}/${encodeURIComponent(x.id)}`;
export const falta = s => s.disponivel > (s.lido || 0) ? Math.max(1, Math.floor(s.disponivel) - Math.floor(s.lido || 0)) : 0;

export const SITUACAO = {jogando: 'Jogando', quero: 'Quero jogar', zerei: 'Zerei', larguei: 'Larguei'};
export const LOJA = {steam: 'Steam', gog: 'GOG', epic: 'Epic', ea: 'EA', ubisoft: 'Ubisoft', battlenet: 'Battle.net', xbox: 'Xbox'};
export const situacao = j => SITUACAO[j.situacao] || (j.jogado_em ? 'Já abri' : 'Nunca abri');
export const loja = j => LOJA[j.loja] || 'Do computador';

export const tinta = x => `--h:${x.matiz ?? hash(x.nome) % 360};--c:${x.largura ? x.forca : .06}`;
/* Três formas: imagem inteira; capa deitada (imagem em cima, título embaixo); sem imagem, capa só de letra. */
export function capa(x) {
  const pp = x.t === 'jogo' ? '2/3' : '7/10', t = nome(x), src = `/capas/${encodeURIComponent(x.capa)}`;
  const maior = Math.max(...t.split(/\s+/).map(p => p.length)), cq = Math.min(19, 84 / (maior * .6), 58 / Math.sqrt(t.length) * 1.12);
  if (x.largura && x.largura / x.altura < 1.05) return `<span class="capa" style="--pp:${pp}"><img src="${src}" alt="" loading="lazy" decoding="async"></span>`;
  if (x.largura) return `<span class="capa deitada obra" style="--pp:${pp};${tinta(x)}"><img src="${src}" alt="" loading="lazy" decoding="async"><b aria-hidden="true" style="font-size:${Math.min(cq, 13).toFixed(1)}cqw">${esc(t)}</b></span>`;
  return `<span class="capa tipo obra ${['', 'baixo', 'fio'][hash(x.nome) % 3]}" style="--pp:${pp};${tinta(x)}"><b aria-hidden="true" style="font-size:${cq.toFixed(1)}cqw;font-stretch:${maior > 11 ? 78 : 100}%">${esc(t)}</b></span>`;
}
export const mini = x => `<span class="mini" aria-hidden="true">${capa(x)}</span>`;

export function estado(x) {
  if (x.t === 'jogo') return acervo.abertos.has(x.id) ? 'aberto agora' : x.fora_desde ? 'fora do lugar' : tempo(x.segundos) || (x.jogado_em ? 'aberto ' + faz(x.jogado_em) : 'nunca aberto');
  const f = falta(x);
  if (x.lido == null) return x.disponivel ? pl(Math.floor(x.disponivel), 'capítulo', 'capítulos') : 'não começada';
  return f ? `${n(f)} ${f > 1 ? 'novos' : 'novo'} depois do ${cap(x.lido)}` : `em dia, cap. ${cap(x.lido)}`;
}

export const item = x => `<a class="item" href="${rota(x)}">${capa(x)}<span class="n">${esc(nome(x))}</span><span class="nota${x.fora_desde ? ' erro' : ''}">${estado(x)}</span></a>`;
/* lombada: a obra vista de lado. Largura é quanto do seu tempo está ali; o pé, as horas ou o capítulo; a fita, o que falta ler */
export function lombada(x) {
  const w = Math.round(30 + Math.min(38, Math.log2(1 + (x.t === 'jogo' ? (x.segundos || 0) / 60 : (x.lido || 0) * 4)) * 3.9)), f = x.t === 'serie' && x.lido != null ? falta(x) : 0, t = nome(x);
  const al = 190 + hash(x.id) % 4 * 10, util = al - (f ? 55 : 32), linhas = s => Math.floor((w - 6) / (s * 1.06)) || 1;
  const s = [20, 17, 15, 13].find(s => t.length * s * .5 <= util * linhas(s) * (linhas(s) > 1 ? .82 : 1)) || 13;
  const pe = x.t === 'jogo' ? (x.segundos >= 3600 ? Math.round(x.segundos / 3600) + 'h' : '') : cap(x.lido);
  return `<a class="lom obra" href="${rota(x)}" title="${esc(t)}" aria-label="${esc(t)}, ${estado(x)}" style="${tinta(x)};width:${w}px;height:${al}px">${f ? `<span class="mt">${f > 99 ? '99+' : f}</span>` : ''}<b style="font-size:${s}px"><span style="-webkit-line-clamp:${linhas(s)}">${esc(t)}</span></b><span class="pe num">${pe}</span></a>`;
}

/* ---------- jogar ---------- */
export const jaAberto = id => acervo.abertos.get(id);
export function tempoAberto(id) {
  const a = jaAberto(id);
  if (!a) return '';
  if (a.desde == null) return 'Abrindo…';
  const s = a.segundos + (Date.now() - a.lido) / 1000;
  return `Aberto há ${s < 60 ? 'menos de 1 min' : tempo(s)}`;
}
export const jogar = (j, classe = 'bt') => jaAberto(j.id) ? `<span class="ja-aberto" data-aberto="${esc(j.id)}" role="status">${tempoAberto(j.id)}</span>`
  : j.fora_desde ? `<button class="${classe}" data-arquivo="${esc(j.id)}">Mostrar onde o jogo está</button>` : `<button class="${classe}" data-jogar="${esc(j.id)}">Jogar</button>`;
setInterval(() => $$('[data-aberto]').forEach(e => { const t = tempoAberto(e.dataset.aberto); if (t && e.textContent !== t) e.textContent = t; }), 5000);
