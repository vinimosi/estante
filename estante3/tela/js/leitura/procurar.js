// Achar obras: em várias fontes de uma vez, no MangaUpdates, e as que estão repetidas na estante.
import {$, api, cap, esc, n, pl, recado} from '../base.js';
import {mini} from '../obras.js';
import {T, ficha} from '../telas.js';
import {idioma, imagem, ir, nota} from './comum.js';
import {jeito} from './confirmar.js';

const v = {chave: '', id: 0, erro: '', digitado: '', aberto: false, todas: new Set(), fica: {}, parecidas: null};
const L = '/api/leitura';
const redesenhar = foco => document.dispatchEvent(new CustomEvent('redesenhar', {detail: foco}));
const paraQual = p => p ? `<p class="aviso">Procurando para <a href="#/serie/${encodeURIComponent(p.id)}">${esc(p.nome)}</a>. Ao achar a mesma obra, ligue as duas.</p>` : '';
const jeitos = (qual, texto, para) => `<div class="escolha" role="group" aria-label="Onde procurar"><a href="${ir('procurar', texto, para)}"${qual === 'fontes' ? ' aria-current="page"' : ''}>Nas suas fontes</a><a href="${ir('catalogo', texto, 1, para)}"${qual === 'mu' ? ' aria-current="page"' : ''}>No MangaUpdates</a></div>`;
const caixa = (qual, texto, para) => `<form class="f-linha" data-p="${qual}" data-para="${esc(JSON.stringify(para || null))}"><label for="p-q">Nome da obra</label><input id="p-q" type="search" value="${esc(v.digitado)}" autocomplete="off" spellcheck="false"><button class="bt">Procurar</button></form>`;
const capaDe = src => `<span class="capa" style="--pp:7/10">${src ? `<img src="${esc(src)}" alt="" loading="lazy" decoding="async">` : ''}</span>`;

/* ---------- em várias fontes ---------- */
function umaFonte(f, para) {
  const l = v.todas.has(f.fonte) ? f.obras : f.obras.slice(0, 12), nome = `<h2 class="sub">${esc(f.nome)} <span class="ap">${esc(idioma(f.idioma))}</span></h2>`;
  const diz = f.situacao === 'procurando' ? '<span class="ap">Procurando…</span>' : f.situacao === 'parada' ? '<span class="ap">Parada antes de responder.</span>' : f.situacao === 'falhou' ? `<span class="erro">${esc(f.erro)}</span>`
    : `<span class="ap">${f.obras.length ? pl(f.obras.length, 'obra', 'obras') : 'Não achou.'}${f.obras.length && f.com !== v.texto ? `, com o nome “${esc(f.com)}”` : ''}</span>`;
  return `<section class="sec p-fonte"><div class="cab">${nome}${diz}${f.situacao === 'falhou' ? jeito(f.codigo, f.fonte, 'lk') : ''}${f.situacao === 'falhou' || f.situacao === 'parada' ? `<button class="lk" data-p-denovo="${esc(f.fonte)}">Tentar de novo</button>` : ''}</div>
    ${l.length ? `<div class="grade-capas">${l.map(o => `<a class="item" href="${ir('nafonte', f.fonte, {url: o.url, titulo: o.titulo, capa: o.capa, memo: o.memo}, para)}">${capaDe(o.capa && imagem(f.fonte, '', o.capa, true))}<span class="n">${esc(o.titulo)}</span>${o.na_estante ? '<span class="nota">Na estante</span>' : ''}</a>`).join('')}</div>` : ''}
    ${l.length < f.obras.length ? `<div class="fazer"><button class="lk" data-p-todas="${esc(f.fonte)}">Mostrar as ${n(f.obras.length)}</button></div>` : ''}</section>`;
}

T.procurar = async (e, id) => {
  const [texto = '', para = null] = id ? JSON.parse(id) : [], chave = JSON.stringify([texto, para?.id || '']);
  if (v.chave !== chave) {
    Object.assign(v, {chave, texto, id: 0, erro: '', digitado: texto, todas: new Set()});
    if (texto) try { v.id = (await api(L + '/procura', {metodo: 'POST', corpo: {texto, serie: para?.id}})).id; } catch (x) { v.erro = x.message; }
  }
  const {procura, fontes} = await api(L + '/procura'), minha = procura?.id === v.id ? procura : null, dentro = fontes.filter(f => f.dentro).length, faltam = minha?.fontes.filter(f => f.situacao === 'procurando').length;
  const onde = fontes.length ? `<details class="p-onde"${v.aberto ? ' open' : ''}><summary>Procurar em ${n(dentro)} de ${pl(fontes.length, 'fonte', 'fontes')}</summary><div>${fontes.map(f => `<label class="f-se"><input type="checkbox" data-p-dentro="${esc(f.id)}"${f.dentro ? ' checked' : ''}> ${esc(f.nome)} <span class="ap">${esc(idioma(f.idioma))}</span></label>`).join('')}</div></details>`
    : '<p class="ap">Você ainda não tem nenhuma fonte.</p>';
  const como = v.erro ? `<p class="erro" role="alert">${esc(v.erro)}</p>` : !texto ? '' : !minha ? (v.id ? '<div class="vazio"><p class="ap">Outra procura tomou o lugar desta.</p><button class="bt vaz" data-p-outra>Procurar de novo</button></div>' : '')
    : `<div class="fazer p-como"><span class="ap" role="status">${faltam ? `${n(minha.fontes.length - faltam)} de ${pl(minha.fontes.length, 'fonte respondeu', 'fontes responderam')}.` : 'Todas as fontes responderam ou pararam.'}</span>${faltam ? '<button class="lk" data-p-parar>Parar</button>' : ''}</div>${minha.fontes.map(f => umaFonte(f, para)).join('')}`;
  return `<div class="cab-pag"><h1 class="pag">Procurar uma obra</h1><a class="lk" href="#/fontes">Fontes</a></div>${paraQual(para)}${jeitos('fontes', texto, para)}${caixa('procurar', texto, para)}${onde}${como}`;
};

/* ---------- no MangaUpdates ---------- */
const capaMu = nome => nome && `${L}/catalogo/capa?` + new URLSearchParams({nome});
T.catalogo = async (e, id) => {
  const [texto = '', pagina = 1, para = null] = id ? JSON.parse(id) : [], chave = 'mu' + id;
  if (v.chave !== chave) Object.assign(v, {chave, digitado: texto});
  let r = {obras: []}, erro = '';
  if (texto) try { r = await api(`${L}/catalogo?` + new URLSearchParams({texto, pagina})); } catch (x) { erro = x.message; }
  return `<div class="cab-pag"><h1 class="pag">Procurar uma obra</h1></div>${paraQual(para)}${jeitos('mu', texto, para)}<p class="ap">O MangaUpdates sabe os nomes, os resumos e até onde cada obra foi. Os capítulos vêm das suas fontes.</p>${caixa('catalogo', texto, para)}
  ${erro ? `<p class="erro" role="alert">${esc(erro)}</p>` : texto && !r.obras.length ? '<p class="ap" role="status">O MangaUpdates não achou nada com esse nome.</p>' : ''}
  ${r.obras.length ? `<div class="grade-capas">${r.obras.map(o => `<a class="item" href="${ir('nomu', o.mu_id, para)}">${capaDe(capaMu(o.capa))}<span class="n">${esc(o.titulo)}</span><span class="nota">${esc([o.tipo, o.ano, o.na_estante && 'na estante'].filter(Boolean).join(', '))}</span></a>`).join('')}</div>` : ''}
  <div class="fazer f-pag">${pagina > 1 ? `<a class="lk" href="${ir('catalogo', texto, pagina - 1, para)}">Página anterior</a>` : ''}${r.mais ? `<a class="lk" href="${ir('catalogo', texto, pagina + 1, para)}">Próxima página</a>` : ''}</div>`;
};
T.nomu = async (e, id) => {
  const [mu, para = null] = JSON.parse(id), o = await api(`${L}/catalogo/${+mu}`), par = v.parecidas?.mu === mu && !o.na_estante ? v.parecidas.lista : null;
  const procurar = `<a class="lk" href="${ir('procurar', o.titulo, o.na_estante ? {id: o.na_estante, nome: o.titulo} : para)}">Procurar nas suas fontes</a>`;
  const botoes = o.na_estante ? `<a class="bt vaz" href="#/serie/${encodeURIComponent(o.na_estante)}">Ver na estante</a>${procurar}`
    : para ? `<button class="bt" data-p-mu="${mu}" data-ligar="${esc(para.id)}">É a mesma: ligar a ${esc(para.nome)}</button>`
      : par ? `<div><p><b>Já há na estante uma obra com este nome.</b> É a mesma?</p><div class="fazer">${par.map(p => `<button class="bt vaz" data-p-mu="${mu}" data-ligar="${esc(p.id)}">É a mesma: ligar a ${esc(p.nome)}</button>`).join('')}<button class="lk" data-p-mu="${mu}" data-nova="1">Não, guardar separada</button></div></div>`
        : `<button class="bt" data-p-mu="${mu}">Guardar na estante</button>${procurar}`;
  return `<div class="cab-pag"><h1 class="pag">${esc(o.titulo)}</h1><a class="lk" href="${ir('catalogo', o.titulo, 1, para)}">MangaUpdates</a></div><div class="f-obra"><div>${capaDe(capaMu(o.capa))}</div><div>${o.descricao ? `<p class="ler">${esc(o.descricao)}</p>` : '<p class="ap">Sem resumo.</p>'}
    ${ficha([['Tipo', o.tipo], ['Autoria', o.autor], ['Arte', o.artista !== o.autor && o.artista], ['Ano', o.ano], ['Publicação', o.situacao], ['Saiu até o', o.ultimo && cap(o.ultimo)], ['Nota', o.nota && nota(o.nota, o.votos)], ['Gêneros', o.generos.join(', ')], ['Outros nomes', o.outros_nomes.slice(0, 8).join(', ')]].map(([k, x]) => [k, x && esc(x)]))}
    <div class="fazer f-guardar">${botoes}</div></div></div>`;
};

/* ---------- repetidas ---------- */
const PORQUE = {nome: 'mesmo nome', codigo: 'mesmo código no MangaUpdates ou no AniList', pagina: 'mesma página no site'};
T.repetidas = async () => {
  const g = await api(L + '/repetidas');
  return `<div class="cab-pag"><div><h1 class="pag">Obras repetidas</h1><p class="ap">${g.length ? `${pl(g.length, 'caso que parece ser a mesma obra', 'casos que parecem ser a mesma obra')}. A Estante só sugere: quem junta é você, e dá para desfazer.` : 'Nenhuma obra parece repetida.'}</p></div><a class="lk" href="#/leitura">Leitura</a></div>
  ${g.slice(0, 40).map(x => {
    const ids = x.obras.map(o => o.id), chave = ids.join('|'), melhor = [...x.obras].sort((a, b) => (b.lido || 0) - (a.lido || 0) || !!b.capa - !!a.capa)[0].id, fica = ids.includes(v.fica[chave]) ? v.fica[chave] : melhor;
    return `<fieldset class="p-rep"><legend class="so-leitor">Qual delas fica</legend><p class="nota">${esc(x.porque.map(p => PORQUE[p]).join(', '))}</p>${x.obras.map(o => `<label class="p-uma"><input type="radio" name="${esc(chave)}" value="${esc(o.id)}" data-p-fica="${esc(chave)}"${o.id === fica ? ' checked' : ''}>${mini({...o, t: 'serie'})}<span><b>${esc(o.nome)}</b><span class="nota f-uma">${esc([o.lido ? `lida até o ${cap(o.lido)}` : 'não começada', o.lista].filter(Boolean).join(', '))}</span></span></label>`).join('')}
    <div class="fazer"><button class="bt vaz" data-p-juntar="${esc(chave)}">Juntar na escolhida</button><button class="lk" data-p-nao="${esc(chave)}">Não são a mesma</button></div></fieldset>`;
  }).join('')}${g.length > 40 ? `<p class="ap">Estes são os primeiros 40. Os outros aparecem conforme você resolve.</p>` : ''}`;
};

export const desfazerUniao = unioes => api(L + '/juntar/desfazer', {metodo: 'POST', corpo: {unioes}});
export async function juntar(fica, com) {
  const r = await api(`${L}/${encodeURIComponent(fica)}/juntar`, {metodo: 'POST', corpo: {com}});
  recado(r.separados ? 'Obras juntadas. Elas contam os capítulos de jeitos diferentes, então eles ficaram separados.' : 'Obras juntadas.', ['Desfazer', () => desfazerUniao(r.unioes)]);
}
export async function clique(b, redesenha) {
  const d = b.dataset, manda = (fim, corpo = {}, metodo = 'POST') => api(L + fim, {metodo, corpo});
  const faz = async f => { b.disabled = true; try { await f(); await redesenha(); } catch (x) { recado(x.message); } finally { b.disabled = false; } };
  if (d.pDenovo) await faz(() => manda('/procura/de-novo', {fonte: d.pDenovo}));
  else if ('pParar' in d) await faz(() => manda('/procura/parar'));
  else if ('pOutra' in d) { v.chave = ''; await redesenha(); }
  else if (d.pTodas) { v.todas.add(d.pTodas); await redesenha(); }
  else if (d.pMu) await faz(async () => {
    const r = await manda('/catalogo/' + d.pMu, {ligar: d.ligar, nova: !!d.nova});
    if (r.parecidas) { v.parecidas = {mu: +d.pMu, lista: r.parecidas}; return; }
    v.parecidas = null;
    location.hash = '#/serie/' + encodeURIComponent(r.id);
    recado(d.ligar ? 'Obra ligada ao MangaUpdates.' : 'Obra guardada na estante. Para ler, procure ela nas suas fontes.');
  });
  else if (d.pJuntar) await faz(async () => { const ids = d.pJuntar.split('|'), fica = b.closest('fieldset').querySelector(':checked').value; await juntar(fica, ids.filter(i => i !== fica)); });
  else if (d.pNao) await faz(async () => { await manda('/repetidas/nao', {ids: d.pNao.split('|')}); recado('Certo. A Estante não sugere mais essas.'); });
  else return false;
  return true;
}
// a pessoa confirmou na janela do site: a fonte que parou por isso procura de novo
document.addEventListener('confirmado', e => { if (v.id && location.hash.startsWith('#/procurar')) api(L + '/procura/de-novo', {metodo: 'POST', corpo: {fonte: e.detail}}).catch(() => {}); });
document.addEventListener('input', e => { if (e.target.id === 'p-q') v.digitado = e.target.value; });
document.addEventListener('change', async e => {
  const d = e.target.dataset || {};
  if (d.pFica) v.fica[d.pFica] = e.target.value;
  if (d.pDentro) try { await api(L + '/procura/fontes', {metodo: 'PUT', corpo: {fonte: d.pDentro, dentro: e.target.checked}}); redesenhar(`[data-p-dentro="${CSS.escape(d.pDentro)}"]`); } catch (x) { recado(x.message); }
});
document.addEventListener('toggle', e => { if (e.target.matches?.('.p-onde')) v.aberto = e.target.open; }, true);
document.addEventListener('submit', e => {
  const f = e.target, qual = f.dataset.p;
  if (!qual) return;
  e.preventDefault();
  const t = v.digitado.trim(), para = JSON.parse(f.dataset.para), h = qual === 'procurar' ? ir('procurar', t, para) : ir('catalogo', t, 1, para);
  document.activeElement?.blur();  // com o cursor na caixa, a tela espera para se redesenhar
  if (location.hash === h) { v.chave = ''; redesenhar(); } else location.hash = h;
});
