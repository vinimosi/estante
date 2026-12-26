// A página de uma obra da Leitura: as fontes dela, os capítulos e o que já foi lido.
import {$, api, cap, dia, esc, n, pl, recado, semAcento} from '../base.js';
import {acervo, estado, mini} from '../obras.js';
import {T, abertura, ficha} from '../telas.js';
import {ir} from './comum.js';
import {categorias, LISTAS, mudar, novaCategoria, notas} from './biblioteca.js';
import {daObra} from './contas.js';
import {parecidas} from './descobrir.js';
import {pediu} from './downloads.js';
import {desfazerUniao, juntar} from './procurar.js';
import {arquivo} from './listas.js';
import {abrirWebView, webview} from './confirmar.js';

const v = {serie: '', sel: new Set(), tudo: false, velhos: false, juntar: false, corrigir: false, q: '', baixa: false, baixados: {}, temBaixado: () => [...v.sel].some(i => ['completo', 'estragado'].includes(v.baixados[i]?.situacao))};
const EST = {lido: 'Lido', andamento: 'Pela metade', nao_lido: ''}, NA = {removido: 'saiu da fonte', desconhecido: 'a fonte não confirmou'};
const BAIXA = {fila: 'na fila', baixando: 'baixando', pausado: 'download pausado', erro: 'não baixou', completo: 'baixado', ausente: 'o arquivo sumiu', estragado: 'arquivo estragado'};
const daParaBaixar = s => s.fontes.some(f => !f.site && f.fonte !== 'pc' && f.sabe.includes('paginas'));
export const titulo = c => c.numero == null ? c.rotulo : `${c.temporada ? `Temporada ${c.temporada}, capítulo` : 'Capítulo'} ${cap(c.numero)}`;

function linha(c, s) {
  const e = c.edicoes.find(x => x.na_fonte === 'disponivel') || c.edicoes[0], of = e && s.fontes.find(f => f.id === e.of), t = esc(titulo(c));
  const abre = s.baixados[c.id]?.situacao === 'completo' || c.edicoes.some(x => !x.trancado && x.na_fonte !== 'removido' && s.fontes.find(f => f.id === x.of).sabe.includes('paginas')), fora = e && of.site, alvo = `#/ler/${c.id}`;
  const nota = [e?.trancado && 'trancado na fonte', !e ? 'sem fonte' : NA[e.na_fonte], [...new Set(c.edicoes.map(x => s.fontes.find(f => f.id === x.of).nome))].join(', '), e?.grupos.join(', '), e?.saiu_em && dia(e.saiu_em)].filter(Boolean).join(' · ');
  return `<li class="o-cap${c.leitura === 'lido' ? ' lido' : ''}"><input type="checkbox" data-o-sel="${c.id}" aria-label="Escolher ${t}"${v.sel.has(c.id) ? ' checked' : ''}><span class="o-n">${abre ? `<a href="${alvo}">${t}</a>` : fora ? `<button class="o-abre" data-o-abrir="${of.id}" data-ed="${e.id}" title="Abrir em ${esc(of.nome)}, no navegador">${t}</button>` : `<span>${t}</span>`}<span class="nota">${esc(nota)}</span></span><span class="ap b-tem">${[EST[c.leitura], BAIXA[s.baixados[c.id]?.situacao]].filter(Boolean).join(', ')}</span></li>`;
}
const barra = () => {
  const q = v.sel.size;
  return q ? `<b>${pl(q, 'escolhido', 'escolhidos')}</b><button class="lk" data-o-marcar="lido">Marcar como lido</button>${q === 1 ? '<button class="lk" data-o-marcar="lido" data-ate="1">Lido até aqui</button>' : ''}<button class="lk" data-o-marcar="nao_lido">Marcar como não lido</button>${v.baixa ? '<button class="lk" data-o-baixar="sel">Baixar</button>' : ''}${v.temBaixado() ? '<button class="lk" data-o-largar>Apagar os baixados</button>' : ''}<button class="lk" data-o-nenhum>Desmarcar</button>`
    : `<span class="ap">Escolha capítulos para marcar o que você leu${v.baixa ? ' ou baixar' : ''}.</span>${v.baixa ? '<button class="lk" data-o-baixar="proximos">Baixar os 5 próximos</button><button class="lk" data-o-baixar="nao_lidos">Baixar os não lidos</button>' : ''}`;
};

const iguais = () => {
  const q = semAcento(v.q.trim());
  return q.length < 2 ? '' : acervo.busca.filter(([x, t]) => x.t === 'serie' && x.id !== v.serie && t.includes(q)).slice(0, 6).map(([x]) => `<li>${mini(x)}<span>${esc(x.nome)}</span><button class="lk" data-o-com="${esc(x.id)}">É a mesma</button></li>`).join('') || '<li class="ap">Nenhuma obra da estante tem esse nome.</li>';
};

const campo = (k, rotulo, ops, at) => `<select class="sel" data-o-campo="${k}" aria-label="${rotulo}">${ops.map(([x, t]) => `<option value="${esc(x)}"${x === at ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
const cats = l => `${l.map(x => `<span class="o-cat">${esc(x)} <button class="lk" data-o-sai-cat="${esc(x)}" aria-label="Tirar da categoria ${esc(x)}">Tirar</button></span>`).join('')}${campo('cat', 'Pôr numa categoria', [['', 'Pôr numa categoria…'], ...categorias().filter(x => !l.includes(x)).map(x => [x, x]), ['+', 'Nova categoria…']], '')}`;
// as parecidas demoram um pouco mais: chegam depois que a página já está na tela
const par = {};
const buscarParecidas = id => { if (!par[id]) { par[id] = []; api('/api/indicacoes/parecidas/' + encodeURIComponent(id)).then(l => { par[id] = l; const x = $('#o-par'); if (x && v.serie === id) x.innerHTML = parecidas(l); }).catch(() => { delete par[id]; }); } return parecidas(par[id]); };
const corrigir = s => `<form class="o-corrige" data-o-dados><label>Nome<input name="nome" value="${esc(s.nome)}" maxlength="300" required autocomplete="off"></label><label>Autor<input name="autor" value="${esc(s.autor || '')}" maxlength="300" autocomplete="off"></label>
  <label>Publicação<select class="sel" name="publicacao">${['', 'Em andamento', 'Completa', 'Em hiato', 'Cancelada'].map(x => `<option value="${x}"${x === (s.publicacao || '') ? ' selected' : ''}>${x || 'Não sei'}</option>`).join('')}</select></label>
  <label>Resumo<textarea name="descricao" rows="6">${esc(s.descricao || '')}</textarea></label>
  <div class="fazer"><button class="bt">Guardar</button><button type="button" class="lk" data-o-capa>Escolher outra capa</button></div>
  ${s.mu_id ? '<p class="nota">O que você escrever aqui não é trocado pelo MangaUpdates. Se a obra de lá não é esta, use “Desligar esta obra”, em Contas, e ache a certa.</p><div class="fazer"><button type="button" class="lk" data-o-dados-mu>Buscar tudo de novo no MangaUpdates</button></div>' : ''}</form>`;
T.serie = async (e, id) => {
  if (v.serie !== id) Object.assign(v, {serie: id, sel: new Set(), tudo: false, juntar: false, corrigir: false, q: ''});
  const s = {...await api('/api/serie/' + encodeURIComponent(id)), t: 'serie'}, et = s.etiquetas || {}, suas = s.fontes.filter(f => !f.site);
  const caps = v.velhos ? s.caps : [...s.caps].reverse(), mostra = v.tudo ? caps : caps.slice(0, 200);
  v.sel = new Set([...v.sel].filter(i => s.caps.some(c => c.id === i)));
  v.baixa = !s.juntada_a && !s.tirada_em && daParaBaixar(s);
  v.baixados = s.baixados;
  const fora = s.juntada_a ? `<p class="aviso">Você juntou esta obra a <a href="#/serie/${encodeURIComponent(s.juntada_a.fica)}">${esc(s.juntada_a.nome)}</a>.</p>` : s.tirada_em ? `<p class="aviso">Você tirou esta obra da estante. O que foi lido continua guardado.</p>` : '';
  const k = s.continuar, ler = k ? `<a class="bt" href="#/ler/${k.id}">${k.metade ? 'Continuar' : 'Ler'} ${k.numero == null ? esc(k.rotulo) : `o capítulo ${cap(k.numero)}`}</a>` : '';
  const p = s.no_site, noSite = p ? `<button class="${k ? 'lk' : 'bt'}" data-o-abrir="${p.of}"${p.ed ? ` data-ed="${p.ed}"` : ''}>${p.metade ? 'Continuar' : 'Ler'} o capítulo ${cap(p.numero)} ${k ? `no ${esc(p.nome)}` : ''}</button>${k ? '' : `<span class="ap">${p.ed ? `Abre no ${esc(p.nome)}.` : `Abre a página da obra no ${esc(p.nome)}: a Estante ainda não viu o endereço desse capítulo.`}</span>`}` : '';
  const botoes = `<div class="fazer">${s.juntada_a ? `<button class="bt vaz" data-o-soltar="${s.juntada_a.id}">Separar de novo</button>` : s.tirada_em ? '<button class="bt" data-o-tirar="devolver">Devolver à estante</button>' : `${ler}${noSite}${suas.length || s.mu_id ? `<button class="${k || p ? 'lk' : 'bt'}" data-o-atualizar>Procurar capítulos novos</button>` : ''}<a class="${suas.length || k || p || s.mu_id ? 'lk' : 'bt'}" href="${ir('procurar', s.nome, {id, nome: s.nome})}">Procurar nas fontes</a><button class="lk" data-o-tirar="tirar">Tirar da estante</button>`}</div>`;
  return abertura(s, ['leitura', 'Leitura'], esc(estado(s)), fora + botoes) + `<div class="corpo"><div>
    <section><div class="cab o-cab"><h2 class="sub">${pl(s.caps.length, 'capítulo', 'capítulos')}</h2>${s.caps.length > 1 ? `<button class="lk" data-o-ordem>${v.velhos ? 'Ver do mais novo' : 'Ver do primeiro'}</button>` : ''}</div>
    ${s.caps.length ? `<div class="fazer o-barra" role="status">${barra()}</div><ul class="o-caps">${mostra.map(c => linha(c, s)).join('')}</ul>${mostra.length < caps.length ? `<div class="fazer"><button class="lk" data-o-tudo>Mostrar todos os ${n(caps.length)}</button></div>` : ''}` : '<p class="ap">Nenhum capítulo conhecido. Procure esta obra numa fonte e ligue a ela.</p>'}</section>
    <section><h2 class="sub">O que você leu</h2>${s.leituras.length ? `<ul class="poucas">${s.leituras.slice(0, 30).map(l => `<li><span>Capítulo ${cap(l.capitulo)}</span><span class="ap">${dia(l.em)}</span></li>`).join('')}</ul>` : '<p class="ap">Nenhuma leitura anotada desta obra.</p>'}</section></div>
    <aside><h2 class="sub">Ficha</h2>${s.tirada_em ? '' : `<button class="lk" data-o-fav="${s.favorito ? '' : '1'}">${s.favorito ? 'Favorita. Tirar das favoritas' : 'Pôr nas favoritas'}</button>`}${ficha([['Lista', {cru: campo('lista', 'Lista', [['', 'Sem lista'], ...LISTAS.map(x => [x, x]), ...(s.lista && !LISTAS.includes(s.lista) ? [[s.lista, s.lista]] : [])], s.lista || '')}], ['Sua nota', {cru: campo('nota', 'Sua nota', notas(s.nota), s.nota ? String(s.nota) : '')}], ['Categorias', {cru: cats(et.etiqueta || [])}], ['Parou no', cap(s.lido)], ['Saiu até o', cap(s.disponivel)], ['Tipo', s.tipo], ['Autoria', s.autor], ['Ano', s.ano], ['Publicação', s.publicacao], ['Gêneros', (et.genero || []).join(', ')]].map(([k, x]) => [k, x?.cru ?? esc(x)]))}
    ${s.tirada_em ? '' : daObra(s)}
    <h2 class="sub o-fontes">Fontes</h2>${s.fontes.length ? `<ul class="linhas">${s.fontes.map(f => `<li><b>${esc(f.nome)}</b>${f.site ? ' <span class="ap">no navegador</span>' : ''}${f.titulo && f.titulo !== s.nome ? `<span class="nota f-uma">${esc(f.titulo)}</span>` : ''}${f.situacao === 'incompleta' ? '<span class="nota erro f-uma">A última lista veio incompleta. Nada foi dado como removido.</span>' : ''}${!f.site && f.fonte !== 'pc' ? webview(f.fonte, 'lk', 'Abrir no WebView', f.endereco || '') + ' ' : ''}${f.abre ? `<button class="lk" data-o-abrir="${f.id}">Abrir no site</button> ` : ''}${f.sua && s.fontes.length > 1 ? `<button class="lk" data-o-separar="${f.id}">Separar desta obra</button>` : ''}</li>`).join('')}</ul>` : '<p class="ap">Nenhuma.</p>'}
    ${s.juntas.length ? `<h2 class="sub o-fontes">Juntas nesta</h2><ul class="linhas">${s.juntas.map(u => `<li>${esc(u.nome)} <button class="lk" data-o-soltar="${u.id}">Separar</button></li>`).join('')}</ul>` : ''}
    ${s.tirada_em ? '' : `<div class="fazer o-mais">${s.mu_id ? '' : `<a class="lk" href="${ir('catalogo', s.nome, 1, {id, nome: s.nome})}">Achar no MangaUpdates</a>`}<button class="lk" data-o-corrigir aria-expanded="${v.corrigir}">Corrigir os dados</button><button class="lk" data-o-juntar aria-expanded="${v.juntar}">Juntar com outra obra</button></div>${v.corrigir ? corrigir(s) : ''}${v.juntar ? `<label class="nota" for="o-q">Qual obra da estante é a mesma?</label><input id="o-q" type="search" value="${esc(v.q)}" autocomplete="off"><ul class="linhas o-ache">${iguais()}</ul>` : ''}`}</aside></div><div id="o-par">${s.tirada_em ? '' : buscarParecidas(id)}</div>`;
};

export async function clique(b, redesenha) {
  const d = b.dataset, url = '/api/leitura/' + encodeURIComponent(v.serie), post = (fim, corpo = {}) => api(url + fim, {metodo: 'POST', corpo});
  const faz = async (diz, f) => {
    const antes = b.textContent;
    b.disabled = true;
    if (diz) b.textContent = diz;
    try { await f(); await redesenha(); } catch (x) { recado(x.message); } finally { b.disabled = false; b.textContent = antes; }
  };
  const obra = campos => mudar([{id: v.serie, ...campos}], () => 'Guardado.');
  if ('oFav' in d) await faz('', () => obra({favorito: !!d.oFav}));
  else if (d.oSaiCat) await faz('', () => obra({tirar: [d.oSaiCat]}));
  else if (d.oMarcar) await faz('', async () => {
    const r = await post('/marcar', {caps: [...v.sel], leitura: d.oMarcar, ate_aqui: !!d.ate});
    v.sel.clear();
    recado(r.mudaram ? `${pl(r.mudaram, 'capítulo marcado', 'capítulos marcados')}.` : 'Já estava assim.', r.mudaram ? ['Desfazer', () => api('/api/leitura/desfazer', {metodo: 'POST', corpo: {volta: r.volta}})] : null);
  });
  else if (d.oBaixar) await faz('', async () => {
    const r = await api('/api/downloads/pedir', {metodo: 'POST', corpo: {serie: v.serie, ...(d.oBaixar === 'sel' ? {caps: [...v.sel]} : {quais: d.oBaixar})}});
    v.sel.clear();
    pediu(r);
  });
  else if ('oLargar' in d) await faz('', async () => {
    const ids = [...v.sel].map(i => v.baixados[i]).filter(x => ['completo', 'estragado'].includes(x?.situacao)).map(x => x.id);
    recado(`${pl(ids.length, 'arquivo vai', 'arquivos vão')} para a Lixeira.`, ['Mandar', async () => { const r = await api('/api/downloads/apagar', {metodo: 'POST', corpo: {ids}}); v.sel.clear(); recado(`${pl(r.foram, 'capítulo foi', 'capítulos foram')} para a Lixeira.`); await redesenha(); }]);
  });
  else if ('oNenhum' in d) { v.sel.clear(); await redesenha(); }
  else if ('oOrdem' in d) { v.velhos = !v.velhos; await redesenha('[data-o-ordem]'); }
  else if ('oTudo' in d) { v.tudo = true; await redesenha(); }
  else if ('oAtualizar' in d) await faz('Procurando…', async () => {
    const r = await post('/atualizar');
    const pede = r.falhas.find(f => ['verificacao', 'abrir_site', 'venceu', 'http'].includes(f.codigo));
    v.espera = pede?.id;
    recado(
      r.falhas.length ? `${r.falhas[0].fonte}: ${r.falhas[0].frase}` : r.incompletas.length ? `A lista de ${r.incompletas[0]} veio incompleta. Nada foi dado como removido.` : r.novos ? `${pl(r.novos, 'capítulo novo', 'capítulos novos')}.` : 'Nenhum capítulo novo.',
      pede ? ['Abrir no WebView', () => abrirWebView(pede.id)] : null,
    );
  });
  else if (d.oTirar) await faz('', async () => {
    const tirar = d.oTirar === 'tirar';
    await post('/tirar', {devolver: !tirar});
    recado(tirar ? 'Obra tirada da estante.' : 'Obra de volta à estante.', tirar ? ['Desfazer', () => post('/tirar', {devolver: true})] : null);
  });
  else if (d.oAbrir) { try { await api('/api/leitura/abrir', {metodo: 'POST', corpo: {obra_fonte: +d.oAbrir, edicao: d.ed ? +d.ed : null}}); recado('Aberto no navegador.'); } catch (x) { recado(x.message); } }
  else if (d.oSoltar) await faz('', async () => { await desfazerUniao([+d.oSoltar]); recado('As duas obras voltaram a ser separadas.'); });
  else if ('oCorrigir' in d) { v.corrigir = !v.corrigir; await redesenha(v.corrigir ? '.o-corrige input' : '[data-o-corrigir]'); }
  else if ('oCapa' in d) { const f = await arquivo('image/jpeg,image/png,image/webp'); if (f) await faz('Guardando…', async () => { await api(url + '/capa', {metodo: 'POST', bruto: f}); recado('Capa trocada.'); }); }
  else if ('oDadosMu' in d) await faz('Buscando…', async () => { await post('/dados'); recado('Os dados vieram de novo do MangaUpdates.'); });
  else if ('oJuntar' in d) { v.juntar = !v.juntar; await redesenha(v.juntar ? '#o-q' : '[data-o-juntar]'); }
  else if (d.oCom) await faz('', async () => { await juntar(v.serie, [d.oCom]); Object.assign(v, {juntar: false, q: ''}); });
  else if (d.oSeparar) await faz('', async () => { const r = await api('/api/leitura/separar', {metodo: 'POST', corpo: {obra_fonte: +d.oSeparar}}); recado('Agora são duas obras.', ['Ver a outra', () => { location.hash = '#/serie/' + r.id; }]); });
  else return false;
  return true;
}
// a pessoa resolveu no site o que a fonte desta obra pedia: a procura que parou por isso continua
document.addEventListener('confirmado', e => {
  if (v.espera !== e.detail || !location.hash.startsWith('#/serie/')) return;
  v.espera = null;
  $('[data-o-atualizar]')?.click();
});
document.addEventListener('submit', async e => {
  if (!('oDados' in e.target.dataset)) return;
  e.preventDefault();
  const f = e.target.elements;
  try {
    await mudar([{id: v.serie, ...Object.fromEntries(['nome', 'autor', 'publicacao', 'descricao'].map(k => [k, f[k].value]))}], () => 'Guardado.');
    v.corrigir = false;
    document.activeElement?.blur();
    document.dispatchEvent(new CustomEvent('redesenhar'));
  } catch (x) { recado(x.message); }
});
document.addEventListener('change', async e => {
  const k = e.target.dataset?.oCampo, x = e.target.value;
  if (k) {
    const por = campos => mudar([{id: v.serie, ...campos}], () => 'Guardado.');
    e.target.blur();
    try {
      if (k === 'cat' && x === '+') { e.target.value = ''; novaCategoria(t => por({por: [t]})); } else await por(k === 'cat' ? {por: [x]} : k === 'nota' ? {nota: x ? +x : null} : {lista: x});
    } catch (y) { recado(y.message); }
    return;
  }
  const i = +e.target.dataset?.oSel;
  if (!i) return;
  v.sel[e.target.checked ? 'add' : 'delete'](i);
  $('.o-barra').innerHTML = barra();  // só a barra: redesenhar a lista inteira tiraria a pessoa do lugar
});
document.addEventListener('input', e => { if (e.target.id === 'o-q') { v.q = e.target.value; $('.o-ache').innerHTML = iguais(); } });
