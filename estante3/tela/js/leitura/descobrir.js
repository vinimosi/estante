// O que ler agora: no clima de quê, a escolha da semana e a retrospectiva. E os números das duas estantes.
import {api, cap, dia, esc, n, pl, tempo} from '../base.js';
import {acervo, capa, estado, mini, rota} from '../obras.js';
import {T} from '../telas.js';
import {ir} from './comum.js';

const v = {clima: '', vistos: [], ref: ''};
const daqui = x => x?.id && acervo.porId.get('serie' + x.id);
const MU = 'https://cdn.mangaupdates.com/';
// sem internet, a capa de fora não chega: a letra, que está por baixo, volta a aparecer
document.addEventListener('error', e => { const i = e.target; if (i.matches?.('img[data-d-img]')) { i.closest('.capa').className = 'capa tipo obra'; i.nextElementSibling.hidden = false; i.remove(); } }, true);
const imagem = x => { const s = daqui(x); return s ? capa(s) : letra(x); };
const letra = x => { const l = capa({t: 'serie', id: x.chave || x.nome, nome: x.nome}); return x.capa?.startsWith(MU) ? l.replace(/class="capa[^"]*"/, 'class="capa"').replace('<b ', `<img data-d-img src="/api/leitura/catalogo/capa?nome=${encodeURIComponent(x.capa.slice(MU.length))}" alt="" loading="lazy"><b hidden `) : l; };
const alvo = x => daqui(x) ? rota(daqui(x)) : x.mu_id ? ir('nomu', x.mu_id) : ir('procurar', x.nome);
const cartao = (x, acao = '') => { const s = daqui(x); return `<div class="d-uma"><a href="${alvo(x)}" aria-label="${esc(x.nome)}">${imagem(x)}</a><div><h3 class="tit">${esc(x.nome)}</h3><p class="ap">${esc(x.motivo)}.</p><p class="nota">${esc([s ? estado(s) : 'não está na estante', x.tipo, x.nota && `nota ${x.nota} de 100 entre os leitores`].filter(Boolean).join(' · '))}</p><div class="fazer"><a class="bt" href="${alvo(x)}">${s ? 'Ver a obra' : x.mu_id ? 'Ver o que é' : 'Procurar nas fontes'}</a>${acao}</div></div></div>`; };

const MES = r => { const [a, m] = r.split('-'); return new Date(+a, m - 1, 15).toLocaleDateString('pt-BR', {month: 'long', year: 'numeric'}); };
T.indicacoes = async () => {
  const [d, r, c] = await Promise.all([api('/api/indicacoes'), api(`/api/indicacoes/retrospectiva?ref=${v.ref}`), v.clima && api(`/api/indicacoes/clima/${v.clima}?${v.vistos.map(x => 'pular=' + encodeURIComponent(x)).join('&')}`)]);
  v.atual = c?.item?.chave;
  const anos = [...new Set(r.meses.map(m => m.slice(0, 4)))].reverse();
  const lista = l => `<ul class="linhas">${l.map(x => { const s = daqui(x); return `<li class="d-li">${s ? mini(s) : ''}<span>${s ? `<a href="${rota(s)}">${esc(x.nome)}</a>` : esc(x.nome)}</span><span class="ap">${pl(x.capitulos, 'capítulo', 'capítulos')}</span></li>`; }).join('')}</ul>`;
  return `<a class="lk" href="#/leitura">Leitura</a><h1 class="pag">O que ler agora</h1>
  <section class="sec"><h2 class="sub">No clima de quê?</h2><div class="escolha" role="group" aria-label="Clima">${d.climas.map(x => `<button data-d-clima="${x.chave}" aria-pressed="${v.clima === x.chave}">${x.nome}</button>`).join('')}</div>
    <div aria-live="polite">${c ? c.item ? cartao(c.item, c.total > 1 ? '<button class="lk" data-d-outra>Outra</button>' : '') : '<p class="ap">Nenhuma obra sua combina com esse clima ainda.</p>' : ''}</div></section>
  ${d.semana ? `<section class="sec"><h2 class="sub">A escolha da semana</h2>${cartao(d.semana)}</section>` : ''}
  <section class="sec"><div class="cab"><h2 class="sub">A sua leitura em ${esc(r.nome)}</h2>${r.meses.length ? `<label class="d-qual"><span class="so-leitor">Período</span><select class="sel" data-d-ref>${anos.map(a => `<option value="${a}"${r.ref === a ? ' selected' : ''}>O ano de ${a}</option>`).join('')}${[...new Set([r.ref, ...r.meses])].filter(m => m.includes('-')).sort().reverse().map(m => `<option value="${m}"${r.ref === m ? ' selected' : ''}>${MES(m)}</option>`).join('')}</select></label>` : ''}</div>
    ${r.capitulos ? `<p class="meio">${pl(r.capitulos, 'capítulo', 'capítulos')} de ${pl(r.series, 'obra', 'obras')}, em ${pl(r.dias, 'dia', 'dias')}.${r.dia_top ? ` O dia de mais leitura foi ${dia(new Date(r.dia_top.data + 'T12:00') / 1000)}, com ${n(r.dia_top.capitulos)}.` : ''}</p>${r.generos.length ? `<p class="ap">O que mais apareceu: ${esc(r.generos.join(', '))}.</p>` : ''}
      <div class="d-duas"><div><h3 class="sub">Mais lidas</h3>${lista(r.mais_lidas)}</div>${r.comecadas.length ? `<div><h3 class="sub">Começadas</h3>${lista(r.comecadas)}</div>` : ''}</div>` : '<p class="ap">Nenhuma leitura anotada nesse período.</p>'}</section>`;
};

/* parecidas, na página da obra: só aparece quando há alguma */
export const parecidas = l => l.length ? `<section class="sec d-par"><h2 class="sub">Parecidas</h2><div class="grade-capas">${l.map(x => `<a class="item" href="${alvo(x)}">${imagem(x)}<span class="n">${esc(x.nome)}</span><span class="nota">${daqui(x) ? estado(daqui(x)) : 'não está na estante'}</span></a>`).join('')}</div></section>` : '';

/* ---------- os números ---------- */
function semanas(l, valor, rotulo) {
  const maior = Math.max(1, ...l.map(x => x.valor)), d = t => new Date(t * 1000).toLocaleDateString('pt-BR', {day: 'numeric', month: 'short'}).replace('.', '');
  return `<figure class="d-sem"><figcaption class="sub">${rotulo}</figcaption><div class="d-barras" role="img" aria-label="${rotulo}. ${l.map(x => `Semana de ${d(x.inicio)}: ${valor(x.valor) || 'nada'}`).join('. ')}">${l.map((x, i) => `<span class="d-b" title="Semana de ${d(x.inicio)}: ${valor(x.valor) || 'nada'}"><i style="height:${x.valor ? Math.max(2, Math.round(x.valor / maior * 100)) : 0}%">${x.valor === maior && x.valor ? `<b>${valor(x.valor)}</b>` : ''}</i><small>${i % 3 === 0 || i === l.length - 1 ? d(x.inicio) : ''}</small></span>`).join('')}</div>
    <details><summary>Ver em tabela</summary><table class="conta"><thead><tr><th scope="col">Semana de</th><th scope="col" class="d">Total</th></tr></thead><tbody>${[...l].reverse().map(x => `<tr><td>${d(x.inicio)}</td><td class="d num">${valor(x.valor) || '0'}</td></tr>`).join('')}</tbody></table></details></figure>`;
}
T.numeros = async () => {
  const {leitura: l, jogos: j} = await api('/api/numeros');
  const topo = (t, x, valor) => x.length ? `<div><h3 class="sub">${t}</h3><ol class="linhas">${x.map(y => { const o = acervo.porId.get((valor === tempo ? 'jogo' : 'serie') + y.id); return `<li class="d-li">${o ? mini(o) : ''}<span>${o ? `<a href="${rota(o)}">${esc(y.nome)}</a>` : esc(y.nome)}</span><span class="ap num">${valor(y.valor)}</span></li>`; }).join('')}</ol></div>` : '';
  const caps = x => x ? pl(x, 'capítulo', 'capítulos') : '';
  const fatos = l => `<dl class="d-fatos">${l.map(([k, x]) => `<div><dt>${k}</dt><dd>${x}</dd></div>`).join('')}</dl>`;
  return `<a class="lk" href="#/arquivo">Arquivo</a><h1 class="pag">Os seus números</h1>
  <section class="sec"><h2 class="tit">Leitura</h2>${fatos([['Capítulos lidos', n(l.capitulos)], ['Obras começadas', `${n(l.comecadas)} de ${n(l.series)}`], ['Nos últimos 7 dias', n(l.semana)], ['Nos últimos 30 dias', n(l.mes)]])}
    <div class="d-duas">${semanas(l.por_semana, caps, 'Capítulos por semana')}${topo('Mais lidas no histórico', l.top, caps)}</div>${l.desde ? `<p class="ap">Os dias são anotados desde ${dia(l.desde)}. O que você leu antes conta só no total.</p>` : ''}</section>
  <section class="sec"><h2 class="tit">Jogos</h2>${fatos([['Tempo jogado', tempo(j.total) || 'nada ainda'], ['Jogos abertos', `${n(j.jogados)} de ${n(j.jogos)}`], ['Nos últimos 7 dias', tempo(j.semana) || 'nada'], ['Nos últimos 30 dias', tempo(j.mes) || 'nada']])}
    <div class="d-duas">${semanas(j.por_semana, tempo, 'Tempo jogado por semana')}${topo('Mais jogados', j.top, tempo)}</div>${j.desde ? `<p class="ap">Cada sessão é anotada desde ${dia(j.desde)}. O tempo de antes conta só no total.</p>` : ''}</section>`;
};

export async function clique(b, redesenha) {
  const d = b.dataset;
  if (d.dClima) { Object.assign(v, {clima: v.clima === d.dClima ? '' : d.dClima, vistos: []}); await redesenha(`[data-d-clima="${d.dClima}"]`); }
  else if ('dOutra' in d) { v.vistos.push(v.atual); await redesenha('[data-d-outra]'); }
  else return false;
  return true;
}
document.addEventListener('change', e => { if ('dRef' in e.target.dataset) { v.ref = e.target.value; e.target.blur(); document.dispatchEvent(new CustomEvent('redesenhar', {detail: '[data-d-ref]'})); } });
