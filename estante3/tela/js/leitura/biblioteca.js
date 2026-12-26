// A biblioteca da Leitura: as visões, os filtros, as três formas de ver, mudar várias obras de uma vez, e o histórico.
import {$, api, cap, dia, diaDe, esc, faz, n, pl, recado, semAcento} from '../base.js';
import {acervo, capa, estado, falta, item, mini, rota} from '../obras.js';
import {T, cabec, ordenar, porNome, vazio, vistas} from '../telas.js';
import {arrumar} from '../arrumar.js';

export const LISTAS = ['Lendo', 'Quero ler', 'Pausado', 'Terminado', 'Larguei'];
const v = Object.assign(vistas.leitura, {ver: 'grade', visao: '', lista: '', categoria: '', tipo: '', genero: '', fonte: '', q: '', escolher: false, sel: new Set()});

const leu = s => s.lido > 0;
export const VISOES = {
  andamento: ['Em andamento', s => !['Terminado', 'Larguei', 'Pausado', 'Quero ler'].includes(s.lista) && (leu(s) || s.lista === 'Lendo')],
  novos: ['Com capítulo novo', s => leu(s) && falta(s) > 0 && !['Terminado', 'Larguei'].includes(s.lista)],
  inicio: ['Não iniciadas', s => !leu(s) && !['Terminado', 'Larguei'].includes(s.lista)],
  concluidas: ['Concluídas', s => s.lista === 'Terminado'],
  baixadas: ['Baixadas', s => s.baixados > 0],
  favoritas: ['Favoritas', s => s.favorito],
};
const ORDENS = {
  recente: (a, b) => (b.lido_em || 0) - (a.lido_em || 0) || (b.novo_desde || 0) - (a.novo_desde || 0),
  novo: (a, b) => (b.novo_desde || 0) - (a.novo_desde || 0), nome: (a, b) => -porNome(a, b), lido: (a, b) => (b.lido ?? -1) - (a.lido ?? -1), falta: (a, b) => (leu(b) ? falta(b) : -1) - (leu(a) ? falta(a) : -1),
  nota: (a, b) => (b.nota || 0) - (a.nota || 0), entrada: (a, b) => (b.entrou_em || 0) - (a.entrou_em || 0), tipo: (a, b) => (b.tipo || '').localeCompare(a.tipo || ''),
};
const NOMES = {recente: 'Lidas por último', novo: 'Capítulo novo mais recente', nome: 'Nome', falta: 'Mais capítulos para ler', nota: 'Sua nota', entrada: 'Chegaram por último'};

const escolha = (rotulo, k, ops, at) => `<div class="escolha" role="group" aria-label="${rotulo}">${ops.map(([x, t, q]) => `<button data-b="${k}:${x}" aria-pressed="${at === x}">${t}${q != null ? `<span class="num">${n(q)}</span>` : ''}</button>`).join('')}</div>`;
const seletor = (rotulo, k, ops, at) => `<label><span class="so-leitor">${rotulo}</span><select class="sel" data-bs="${k}">${ops.map(([x, t]) => `<option value="${esc(x)}"${at === x ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
const conta = f => { const m = new Map(); acervo.series.forEach(s => f(s).forEach(x => m.set(x, (m.get(x) || 0) + 1))); return m; };
export const categorias = () => [...conta(s => s.categorias).keys()].sort((a, b) => a.localeCompare(b, 'pt-BR'));
export const notas = at => [['', 'Sem nota'], ...[...new Set([...Array.from({length: 20}, (_, i) => 10 - i / 2), ...(at ? [at] : [])])].sort((a, b) => b - a).map(x => [String(x), cap(x)])];

function filtradas() {
  const q = semAcento(v.q.trim()), visao = VISOES[v.visao]?.[1];
  const nomes = q && new Set(acervo.busca.filter(([x, t]) => x.t === 'serie' && t.includes(q)).map(([x]) => x));
  return acervo.series.filter(s => (!visao || visao(s)) && (!v.lista || (v.lista === 'sem' ? !s.lista : s.lista === v.lista)) && (!v.categoria || s.categorias.includes(v.categoria)) && (!v.tipo || s.tipo === v.tipo) && (!v.genero || s.generos.includes(v.genero)) && (!v.fonte || (v.fonte === 'sem:' ? !s.fontes.length : s.fontes.includes(v.fonte))) && (!nomes || nomes.has(s)));
}
const comFiltro = () => v.visao || v.lista || v.categoria || v.tipo || v.genero || v.fonte || v.q;
/** O que está filtrado na tela agora, para o modo TV. Sem filtro, nada. */
export const naTela = () => comFiltro() ? ordenar(filtradas(), 'leitura', ORDENS) : [];
const caixa = s => `<input type="checkbox" data-b-sel="${esc(s.id)}" aria-label="Escolher ${esc(s.nome)}"${v.sel.has(s.id) ? ' checked' : ''}>`;
const resumo = s => [s.favorito && 'favorita', s.nota && `nota ${cap(s.nota)}`, s.baixados && pl(s.baixados, 'baixado', 'baixados')].filter(Boolean).join(' · ');

function barra() {
  const q = v.sel.size, cs = categorias();
  return `<b>${pl(q, 'obra escolhida', 'obras escolhidas')}</b>${q ? `${seletor('Mudar de lista', 'por-lista', [['', 'Mudar de lista…'], ...LISTAS.map(x => [x, x]), ['-', 'Sem lista']], '')}
    ${seletor('Pôr na categoria', 'por-cat', [['', 'Pôr na categoria…'], ...cs.map(x => [x, x]), ['+', 'Nova categoria…']], '')}${cs.length ? seletor('Tirar da categoria', 'sai-cat', [['', 'Tirar da categoria…'], ...cs.map(x => [x, x])], '') : ''}
    <button class="lk" data-b-fav="1">Favoritar</button><button class="lk" data-b-fav="">Tirar das favoritas</button>` : ''}<button class="lk" data-b-todas>Escolher todas</button><button class="lk" data-b-escolher>Terminar</button>`;
}

let mostradas = [];
T.leitura = e => {
  v.ver = e.tela?.leitura || v.ver;
  if (!acervo.series.length) return vazio('Nenhuma obra ainda.', 'As obras que você lê aparecem aqui.', '<div class="fazer"><a class="bt vaz" href="#/procurar">Procurar uma obra</a><a class="lk" href="#/fontes">Fontes</a><a class="lk" href="#/contas">Contas</a></div>');
  const cs = categorias(), tipos = [...conta(s => s.tipo ? [s.tipo] : [])].sort((a, b) => b[1] - a[1]), gs = [...conta(s => s.generos)].filter(([, q]) => q > 1).sort((a, b) => a[0].localeCompare(b[0]));
  const fs = [...conta(s => s.fontes)].sort((a, b) => b[1] - a[1]);
  if (v.categoria && !cs.includes(v.categoria)) v.categoria = '';
  const l = mostradas = ordenar(filtradas(), 'leitura', ORDENS), c = acervo.contas || {}, visoes = Object.entries(VISOES).map(([k, [t, f]]) => [k, t, acervo.series.filter(f).length]).filter(([k, , q]) => q || k === v.visao);
  const algum = comFiltro();
  const topo = `<div class="cab-pag"><div><h1 class="pag">Leitura</h1><p class="ap" role="status">${algum ? `${n(l.length)} de ${pl(acervo.series.length, 'obra', 'obras')}` : pl(acervo.series.length, 'obra', 'obras')}</p></div>
    ${escolha('Jeito de ver', 'ver', [['grade', 'Capas'], ['lista', 'Lista'], ['tabela', 'Tabela']], v.ver)}<a class="bt" href="#/procurar">Procurar uma obra</a></div>
  <nav class="b-cantos" aria-label="Leitura"><a class="lk" href="#/indicacoes">O que ler agora</a><a class="lk" href="#/lidos">Histórico</a><a class="lk" href="#/downloads">Downloads</a><a class="lk" href="#/contas">Contas${c.perguntas ? ` (${pl(c.perguntas, 'pergunta', 'perguntas')})` : c.vencida ? ' (entre de novo)' : ''}</a><a class="lk" href="#/repetidas">Repetidas</a><a class="lk" href="#/fontes">Fontes</a><button class="lk" data-b-sortear>Sortear uma</button><button class="lk" data-tv-abrir="leitura">Modo TV</button></nav>
  <div class="filtros">${escolha('Visão', 'visao', [['', 'Todas', acervo.series.length], ...visoes], v.visao)}</div>
  <div class="b-filtros"><input id="b-q" type="search" placeholder="Filtrar pelo nome ou autor" aria-label="Filtrar pelo nome ou autor" value="${esc(v.q)}" autocomplete="off">
    ${seletor('Lista', 'lista', [['', 'Toda lista'], ...LISTAS.map(x => [x, x]), ['sem', 'Sem lista']], v.lista)}${cs.length ? seletor('Categoria', 'categoria', [['', 'Toda categoria'], ...cs.map(x => [x, x])], v.categoria) : ''}
    ${tipos.length > 1 ? seletor('Tipo', 'tipo', [['', 'Todo tipo'], ...tipos.map(([x]) => [x, x])], v.tipo) : ''}${gs.length ? seletor('Gênero', 'genero', [['', 'Todo gênero'], ...gs.map(([x]) => [x, x])], v.genero) : ''}
    ${fs.length ? seletor('Onde você lê', 'fonte', [['', 'Toda fonte'], ...fs.map(([x, q]) => [x, `${x} (${n(q)})`]), ['sem:', 'Sem fonte']], v.fonte) : ''}
    ${v.ver !== 'tabela' ? seletor('Ordem', 'ordem', Object.entries(NOMES), NOMES[v.ordem] ? v.ordem : 'recente') : ''}${algum ? '<button class="lk" data-b="limpar:">Limpar</button>' : ''}${v.escolher ? '' : '<button class="lk" data-b-escolher>Escolher várias</button>'}${cs.length ? '<button class="lk" data-b-arrumar>Arrumar categorias</button>' : ''}</div>
  ${v.escolher ? `<div class="fazer o-barra b-barra">${barra()}</div>` : ''}`;
  if (!l.length) return topo + '<div class="vazio"><p class="tit">Nenhuma obra assim</p><p class="ap">Nenhuma obra combina com tudo o que você escolheu ao mesmo tempo.</p><button class="bt vaz" data-b="limpar:">Mostrar todas</button></div>';
  const parte = l.slice(0, vistas.mostra), mais = l.length > parte.length ? `<p id="mais" class="ap">Mostrando ${n(parte.length)} de ${n(l.length)}</p>` : '';
  if (v.ver === 'tabela') return topo + `<table class="b-tab">${cabec('leitura', [['nome', 'Nome'], ['lido', 'Parou no', 'd'], ['falta', 'Falta', 'd'], ['nota', 'Nota', 'd'], ['recente', 'Lida', 'some'], ['tipo', 'Tipo', 'some']])}<tbody>
    ${parte.map(s => `<tr><td><span class="duas">${v.escolher ? caixa(s) : mini(s)}<a href="${rota(s)}">${esc(s.nome)}</a></span></td><td class="d num">${cap(s.lido)}</td><td class="d num">${leu(s) && falta(s) ? n(falta(s)) : ''}</td><td class="d num">${cap(s.nota)}</td><td class="some">${s.lido_em ? faz(s.lido_em) : ''}</td><td class="some">${esc(s.tipo)}</td></tr>`).join('')}</tbody></table>${mais}`;
  if (v.ver === 'lista') return topo + `<ul class="b-lista">${parte.map(s => `<li>${v.escolher ? caixa(s) : ''}<span class="b-capa" aria-hidden="true">${capa(s)}</span><span><a href="${rota(s)}">${esc(s.nome)}</a><span class="nota">${estado(s)}</span><span class="nota">${esc([s.lista, s.tipo, s.autor, ...s.categorias].filter(Boolean).join(' · '))}</span></span><span class="nota b-lado">${esc(resumo(s))}</span></li>`).join('')}</ul>${mais}`;
  return topo + `<div class="grade-capas b-grade">${parte.map(s => v.escolher ? `<label class="item b-esc">${caixa(s)}${capa(s)}<span class="n">${esc(s.nome)}</span><span class="nota">${estado(s)}</span></label>` : item(s)).join('')}</div>${mais}`;
};

/* ---------- mudar ---------- */
export async function mudar(obras, texto) {
  const r = await api('/api/biblioteca', {metodo: 'PUT', corpo: {obras}});
  recado(r.antes.length ? texto(r.antes.length) : 'Já estava assim.', r.antes.length ? ['Desfazer', () => api('/api/biblioteca', {metodo: 'PUT', corpo: {obras: r.antes}})] : null);
}
const nasEscolhidas = (campos, texto) => mudar([...v.sel].map(id => ({id, ...campos})), q => `${pl(q, 'obra', 'obras')} ${texto}`);

export function novaCategoria(por, titulo = 'Nova categoria') {
  const f = $('#folha');
  f.innerHTML = `<form method="dialog" class="b-nova"><h2 class="tit" id="folha-t">${titulo}</h2><label for="b-nome">Nome</label><input id="b-nome" maxlength="60" autocomplete="off" required><div class="fazer"><button class="bt" value="sim">Pôr</button><button class="lk" value="nao" formnovalidate>Cancelar</button></div></form>`;
  f.onclose = async () => { f.onclose = null; const t = $('#b-nome', f)?.value.trim(); if (f.returnValue === 'sim' && t) try { await por(t); } catch (x) { recado(x.message); } f.returnValue = ''; };
  f.showModal();
}

function sortear() {
  const l = comFiltro() ? filtradas() : acervo.series.filter(s => !['Terminado', 'Larguei'].includes(s.lista));
  if (!l.length) return recado('Não há nenhuma obra para sortear aqui.');
  location.hash = rota(l[Math.floor(Math.random() * l.length)]);
  recado(`Sorteada entre ${pl(l.length, 'obra', 'obras')}.`, l.length > 1 ? ['Sortear outra', sortear] : null);
}

export async function clique(b, redesenha) {
  const d = b.dataset;
  if (d.b) {
    const [k, x] = d.b.split(':');
    if (k === 'limpar') Object.assign(v, {visao: '', lista: '', categoria: '', tipo: '', genero: '', fonte: '', q: ''});
    else v[k] = x;
    vistas.mostra = 100;
    // a visão dos capítulos novos começa pelos mais recentes; ao sair dela, volta a ordem de antes
    if (k === 'visao' && x === 'novos' && !v.antes) { v.antes = {ordem: v.ordem, sobe: v.sobe}; Object.assign(v, {ordem: 'novo', sobe: false}); }
    else if (v.antes && v.visao !== 'novos') { if (v.ordem === 'novo') Object.assign(v, v.antes); v.antes = null; }
    if (k === 'ver') { redesenha.estado.tela = {...redesenha.estado.tela, leitura: x}; api('/api/tela', {metodo: 'PUT', corpo: {leitura: x}}).catch(y => recado(y.message)); }
    await redesenha(k === 'limpar' ? '#b-q' : `[data-b="${d.b}"]`);
  } else if ('bEscolher' in d) { v.escolher = !v.escolher; v.sel.clear(); await redesenha('[data-b-escolher]'); }
  else if ('bTodas' in d) { v.sel = new Set(mostradas.map(s => s.id)); await redesenha('[data-b-todas]'); }
  else if ('bFav' in d) { try { await nasEscolhidas({favorito: !!d.bFav}, d.bFav ? 'nas favoritas.' : 'fora das favoritas.'); } catch (x) { recado(x.message); } }
  else if ('bSortear' in d) sortear();
  else if ('bArrumar' in d) arrumar({titulo: 'Arrumar categorias', nomes: [...conta(s => s.categorias)].sort((a, c) => a[0].localeCompare(c[0], 'pt-BR')).map(([x, q]) => [x, pl(q, 'obra', 'obras')]), url: '/api/biblioteca/categoria', volta: antes => api('/api/biblioteca', {metodo: 'PUT', corpo: {obras: antes}})});
  else if (d.bMais) { hist.antes = d.bMais; hist.juntar = true; await redesenha(); }
  else return false;
  return true;
}
document.addEventListener('change', async e => {
  const d = e.target.dataset, x = e.target.value;
  if (d?.bSel) { v.sel[e.target.checked ? 'add' : 'delete'](d.bSel); $('.b-barra').innerHTML = barra(); return; }
  if (!d?.bs) return;
  e.target.blur();
  try {
    if (d.bs === 'por-lista') await nasEscolhidas({lista: x === '-' ? '' : x}, x === '-' ? 'sem lista.' : `em ${x}.`);
    else if (d.bs === 'sai-cat') await nasEscolhidas({tirar: [x]}, `fora de ${x}.`);
    else if (d.bs === 'por-cat') { if (x === '+') { novaCategoria(t => nasEscolhidas({por: [t]}, `em ${t}.`)); $('.b-barra').innerHTML = barra(); } else await nasEscolhidas({por: [x]}, `em ${x}.`); }
    else {
      v[d.bs] = x;
      if (d.bs === 'ordem') v.sobe = x === 'nome';
      vistas.mostra = 100;
      document.dispatchEvent(new CustomEvent('redesenhar', {detail: `[data-bs="${d.bs}"]`}));
    }
  } catch (y) { recado(y.message); }
});
let espera;
document.addEventListener('input', e => {
  if (e.target.id !== 'b-q') return;
  v.q = e.target.value;
  clearTimeout(espera);
  espera = setTimeout(() => {
    const i = $('#b-q'), onde = i?.selectionStart;
    if (!i) return;
    vistas.mostra = 100;
    document.dispatchEvent(new CustomEvent('redesenhar', {detail: '#b-q'}));
    setTimeout(() => $('#b-q')?.setSelectionRange(onde, onde), 0);
  }, 140);
});

/* ---------- o histórico ---------- */
const hist = {l: [], mais: false};
T.lidos = async () => {
  const pag = (a = '') => api('/api/biblioteca/historico' + a);
  if (hist.juntar) { const u = hist.l.at(-1), r = await pag(`?antes=${u.em}&id=${u.id}`); hist.l.push(...r.lidos); hist.mais = r.mais; hist.juntar = false; }
  else { const r = await pag(); hist.l = r.lidos; hist.mais = r.mais; }
  if (!hist.l.length) return vazio('Nenhuma leitura anotada.', 'Cada capítulo que você terminar aparece aqui, com o dia.', '<a class="lk" href="#/leitura">Voltar à Leitura</a>');
  const dias = new Map();
  hist.l.forEach(x => { const d = diaDe(x.em); if (!dias.has(d)) dias.set(d, new Map()); const o = dias.get(d); if (!o.has(x.serie)) o.set(x.serie, []); o.get(x.serie).push(x); });
  const um = ([id, l]) => {
    const s = acervo.porId.get('serie' + id), cs = [...new Map(l.map(x => [x.capitulo, x])).values()].sort((a, b) => a.capitulo - b.capitulo);
    return `<li>${s ? `<span class="b-capa" aria-hidden="true">${capa(s)}</span>` : '<span></span>'}<span>${s ? `<a href="${rota(s)}">${esc(s.nome)}</a>` : esc(l[0].nome || 'Obra que não está mais aqui')}<span class="nota">${cs.length > 1 ? `capítulos ${cap(cs[0].capitulo)} a ${cap(cs.at(-1).capitulo)}` : `capítulo ${cap(cs[0].capitulo)}`}</span></span>${s && l[0].cap ? `<a class="lk b-lado" href="#/ler/${l[0].cap}">Abrir o ${cap(l[0].capitulo)}</a>` : '<span></span>'}</li>`;
  };
  return `<a class="lk" href="#/leitura">Leitura</a><h1 class="pag">Histórico</h1>${[...dias].map(([d, o]) => `<section class="b-dia"><h2 class="sub">${dia(new Date(d + 'T12:00') / 1000)}</h2><ul class="b-lista">${[...o].map(um).join('')}</ul></section>`).join('')}${hist.mais ? '<div class="fazer"><button class="lk" data-b-mais="1">Mostrar mais</button></div>' : ''}`;
};
