// Jogos: a coleção em três vistas, a página do jogo, de onde eles vêm, editar e trocar a capa.
import {$, $$, api, cap, dia, esc, faz, n, pl, recado, tempo} from './base.js';
import {LOJA, SITUACAO, acervo, capa, estado, item, jaAberto, jogar, loja, lombada, mini, nome, rota, situacao, tinta} from './obras.js';
import {T, cabec, ficha, ordenar, porNome, vazio, vistas} from './telas.js';
import {arrumar} from './arrumar.js';
import {novaCategoria} from './leitura/biblioteca.js';

const SIT = {...SITUACAO, abri: 'Já abri', nunca: 'Nunca abri'};
const sit = j => j.situacao || (j.jogado_em ? 'abri' : 'nunca');
const v = Object.assign(vistas.jogos, {ver: 'vitrine', sit: '', origem: '', colecao: '', por: 'recente', escolher: false, sel: new Set()});
const pedir = (id, resto, corpo, metodo = 'POST') => api(`/api/jogo/${encodeURIComponent(id)}${resto}`, {metodo, corpo});

const escolha = (rotulo, k, ops, at) => `<div class="escolha" role="group" aria-label="${rotulo}">${ops.map(([x, t, q]) => `<button data-j="${k}:${esc(x)}" aria-pressed="${at === x}">${t}${q != null ? `<span class="num">${n(q)}</span>` : ''}</button>`).join('')}</div>`;
const seletor = (rotulo, k, ops, at) => `<label><span class="so-leitor">${rotulo}</span><select class="sel" data-js="${k}">${ops.map(([x, t]) => `<option value="${esc(x)}"${at === x ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;

/* ---------- a coleção ---------- */
const ORDENS = {recente: (a, b) => (b.jogado_em || 0) - (a.jogado_em || 0) || b.segundos - a.segundos, nome: (a, b) => porNome(a, b), tempo: (a, b) => b.segundos - a.segundos, entrada: (a, b) => (b.entrou_em || 0) - (a.entrou_em || 0)};
const passa = j => (!v.sit || (v.sit === 'favorito' ? j.favorito : v.sit === 'versao' ? j.sai_nova : sit(j) === v.sit)) && (!v.origem || (j.loja || 'pc') === v.origem) && (!v.colecao || j.colecoes.some(c => c === v.colecao || c.startsWith(v.colecao + '/')));
const comFiltro = () => v.sit || v.origem || v.colecao;
/** O que está filtrado na tela agora, para o modo TV. Sem filtro, nada. */
export const naTela = () => comFiltro() ? acervo.jogos.filter(passa).sort((a, b) => ORDENS[v.por](a, b) || porNome(a, b)) : [];
const partesDe = l => [...new Set(l.flatMap(c => c.split('/').map((_, i, p) => p.slice(0, i + 1).join('/'))))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
const bonita = c => c.replaceAll('/', ' › ');
const caixa = j => `<input type="checkbox" data-j-sel="${esc(j.id)}" aria-label="Escolher ${esc(nome(j))}"${v.sel.has(j.id) ? ' checked' : ''}>`;
function barra() {
  const q = v.sel.size, cs = partesDe(acervo.jogos.flatMap(j => j.colecoes)), dos = partesDe(acervo.jogos.filter(j => v.sel.has(j.id)).flatMap(j => j.colecoes));
  const sel = (rotulo, k, ops) => `<label><span class="so-leitor">${rotulo}</span><select class="sel" data-j-muda="${k}">${ops.map(([x, t]) => `<option value="${esc(x)}">${esc(t)}</option>`).join('')}</select></label>`;
  return `<b>${pl(q, 'jogo escolhido', 'jogos escolhidos')}</b>${q ? `${sel('Mudar a situação', 'sit', [['', 'Mudar a situação…'], ...Object.entries(SITUACAO), ['-', 'Sem situação']])}${sel('Pôr na coleção', 'por', [['', 'Pôr na coleção…'], ...cs.map(c => [c, bonita(c)]), ['+', 'Nova coleção…']])}
    ${dos.length ? sel('Tirar da coleção', 'sai', [['', 'Tirar da coleção…'], ...dos.map(c => [c, bonita(c)])]) : ''}<button class="lk" data-j-fav="1">Favoritar</button><button class="lk" data-j-fav="">Tirar dos favoritos</button>${q > 1 ? '<button class="lk" data-j-juntar>Juntar num só</button>' : ''}` : ''}<button class="lk" data-j-todos>Escolher todos</button><button class="lk" data-j-escolher>Terminar</button>`;
}
async function mudarVarios(campos, texto) {
  const r = await api('/api/jogos', {metodo: 'PUT', corpo: {jogos: [...v.sel].map(id => ({id, ...campos}))}}), q = r.antes.length;
  recado(q ? `${pl(q, 'jogo', 'jogos')} ${texto}` : 'Já estava assim.', q ? ['Desfazer', () => api('/api/jogos', {metodo: 'PUT', corpo: {jogos: r.antes}})] : null);
}
function sortear() {
  const l = acervo.jogos.filter(j => passa(j) && !j.fora_desde);
  if (!l.length) return recado('Não há nenhum jogo para sortear aqui.');
  location.hash = rota(l[Math.floor(Math.random() * l.length)]);
  recado(`Sorteado entre ${pl(l.length, 'jogo', 'jogos')}.`, l.length > 1 ? ['Sortear outro', sortear] : null);
}
let mostrados = [];
T.jogos = e => {
  v.ver = e.tela?.jogos || v.ver;
  const todos = acervo.jogos, conta = {};
  if (!todos.length) return vazio('Nenhum jogo ainda.', 'A Estante procura os jogos instalados pelas lojas e os das pastas que você escolher.',
    '<div class="fazer"><a class="bt" href="#/origens">Escolher lojas e pastas</a><button class="lk" data-novo>Pôr um jogo pelo arquivo</button></div>');
  todos.forEach(j => { conta[sit(j)] = (conta[sit(j)] || 0) + 1; });
  const colecoes = partesDe(todos.flatMap(j => j.colecoes));
  const origens = [...new Set(todos.map(j => j.loja || 'pc'))];
  if (v.colecao && !colecoes.includes(v.colecao)) v.colecao = '';
  const fav = todos.filter(j => j.favorito).length, novas = todos.filter(j => j.sai_nova).length, filtrados = todos.filter(passa);
  const l = v.ver === 'indice' ? ordenar(filtrados, 'jogos', {recente: ORDENS.recente, tempo: ORDENS.tempo, nome: (a, b) => -porNome(a, b), situacao: (a, b) => situacao(b).localeCompare(situacao(a)), loja: (a, b) => loja(b).localeCompare(loja(a))})
    : [...filtrados].sort((a, b) => ORDENS[v.por](a, b) || porNome(a, b));
  mostrados = l;
  const total = todos.reduce((s, j) => s + (j.segundos || 0), 0);
  const topo = `<div class="cab-pag"><div><h1 class="pag">Jogos</h1><p class="ap">${pl(todos.length, 'jogo', 'jogos')}${total ? ` e ${tempo(total)} jogadas` : ''}</p></div>
    ${escolha('Jeito de ver', 'ver', [['vitrine', 'Vitrine'], ['indice', 'Índice'], ['lombadas', 'Lombadas']], v.ver)}</div>
  <nav class="b-cantos" aria-label="Jogos"><a class="lk" href="#/origens">Lojas e pastas</a><button class="lk" data-j-sortear>Sortear um</button><button class="lk" data-tv-abrir="jogos">Modo TV</button>${v.escolher ? '' : '<button class="lk" data-j-escolher>Escolher vários</button>'}${colecoes.length ? '<button class="lk" data-j-arrumar>Arrumar coleções</button>' : ''}</nav>
  <div class="filtros">${escolha('Situação', 'sit', [['', 'Todos', todos.length], ...(fav ? [['favorito', 'Favoritos', fav]] : []), ...(novas || v.sit === 'versao' ? [['versao', 'Com versão nova', novas]] : []), ...Object.keys(SIT).filter(k => conta[k]).map(k => [k, SIT[k], conta[k]])], v.sit)}
    <div class="fim">${colecoes.length ? seletor('Coleção', 'colecao', [['', 'Toda coleção'], ...colecoes.map(c => [c, c.replaceAll('/', ' › ')])], v.colecao) : ''}
    ${origens.length > 1 ? seletor('Origem', 'origem', [['', 'Toda origem'], ...origens.map(o => [o, LOJA[o] || 'Do computador'])], v.origem) : ''}
    ${v.ver !== 'indice' ? seletor('Ordem', 'por', [['recente', 'Jogados por último'], ['nome', 'Nome'], ['tempo', 'Mais tempo'], ['entrada', 'Chegaram por último']], v.por) : ''}</div></div>${v.escolher ? `<div class="fazer o-barra b-barra">${barra()}</div>` : ''}`;
  if (!l.length) return topo + '<div class="vazio"><p class="tit">Nenhum jogo assim</p><p class="ap">Nenhum jogo combina com tudo o que você escolheu ao mesmo tempo.</p><button class="bt vaz" data-j="limpar:">Mostrar todos</button></div>';
  if (v.escolher && v.ver !== 'indice') return topo + `<div class="grade-capas b-grade">${l.map(j => `<label class="item b-esc">${caixa(j)}${capa(j)}<span class="n">${esc(nome(j))}</span><span class="nota">${estado(j)}</span></label>`).join('')}</div>`;
  if (v.ver === 'lombadas') return topo + `<div class="prat">${l.map(lombada).join('')}</div>`;
  if (v.ver === 'indice') return topo + `<table class="b-tab">${cabec('jogos', [['nome', 'Nome'], ['tempo', 'Tempo', 'd'], ['recente', 'Aberto'], ['situacao', 'Situação', 'some'], ['loja', 'Origem', 'some']])}<tbody>
    ${l.map(j => `<tr><td><span class="duas">${v.escolher ? caixa(j) : mini(j)}<a href="${rota(j)}">${esc(nome(j))}</a></span></td><td class="d num">${tempo(j.segundos)}</td><td>${jaAberto(j.id) ? '<b>agora</b>' : j.fora_desde ? '<span class="erro">fora do lugar</span>' : j.jogado_em ? faz(j.jogado_em) : '<span class="ap">nunca</span>'}</td><td class="some">${situacao(j)}</td><td class="some">${loja(j)}</td></tr>`).join('')}</tbody></table>`;
  const d = !v.sit && !v.origem && !v.colecao && v.por === 'recente' && l[0].jogado_em ? l[0] : null, seg = d ? l.slice(1).filter(x => x.jogado_em).slice(0, 3) : [], resto = l.filter(x => x !== d && !seg.includes(x));
  return topo + (d ? `<section class="vitrine" aria-label="Jogados por último"><div class="destaque"><a href="${rota(d)}" aria-label="${esc(nome(d))}">${capa(d)}</a><div class="tx"><h2 class="tit">${esc(nome(d))}</h2>
      <p>${d.segundos ? `${tempo(d.segundos)} jogadas, a última ${faz(d.jogado_em)}` : `Aberto ${faz(d.jogado_em)}`}</p>${d.descricao ? `<p class="ler ap corta">${esc(d.descricao)}</p>` : ''}<div class="fazer">${jogar(d)}<a class="lk" href="${rota(d)}">Ver o jogo</a></div></div></div>
      <div class="resto">${seg.map(item).join('')}</div></section>` : '') + (resto.length ? `<section${d ? ' class="sec"' : ''}>${d ? `<div class="cab"><h2 class="sub">O resto da coleção</h2><span class="ap">${n(resto.length)}</span></div>` : ''}<div class="grade-capas">${resto.map(item).join('')}</div></section>` : '');
};

/* ---------- a página do jogo ---------- */
T.jogo = async (e, id) => {
  const j = {...await api('/api/jogo/' + encodeURIComponent(id)), t: 'jogo'}, et = j.etiquetas || {}, fora = j.tirado_em || j.guardado;
  const ses = [...j.sessoes].reverse().slice(-24), maior = Math.max(1, ...ses.map(s => s.segundos)), outras = j.fontes.slice(1);
  const linha = j.segundos ? `${tempo(j.segundos)} jogadas${j.jogado_em ? `, a última ${faz(j.jogado_em)}` : ''}` : j.jogado_em ? `Aberto ${faz(j.jogado_em)}, por menos de um minuto` : 'Você ainda não abriu este jogo';
  const dados = [['Situação', `<select class="sel" data-sit="${esc(j.id)}" aria-label="Situação">${[['', 'Sem situação'], ...Object.entries(SITUACAO)].map(([k, t]) => `<option value="${k}"${(j.situacao || '') === k ? ' selected' : ''}>${t}</option>`).join('')}</select>`],
    ['Origem', loja(j)], ['Coleções', [...(et.etiqueta || []), ...(j.colecao ? [j.colecao] : [])].map(c => esc(c.replaceAll('/', ' › '))).join('<br>')], ['Estúdio', esc(j.estudio)], ['Ano', j.ano], ['Gêneros', esc((et.genero || []).join(', '))], ['Versão', esc(j.versao)], ['Motor', esc(j.motor)],
    ['Impulse', j.wand && `${pl(j.wand.opcoes, 'opção', 'opções')} no trainer`], ['Na estante', j.entrou_em && 'desde ' + dia(j.entrou_em)]];
  const avisos = fora ? `<p class="aviso">${j.tirado_em ? `Você tirou este jogo da estante ${faz(j.tirado_em)}. O tempo e as notas continuam guardados.` : 'Este jogo foi desinstalado. Se você instalar de novo, ele volta com tudo.'}</p>`
    : j.fora_desde ? `<p class="aviso">O arquivo do jogo não está mais em <span class="cam">${esc(j.fontes[0].onde)}</span>. O tempo, as notas e a capa continuam aqui.</p>`
    : j.mudou_de_pasta && Date.now() / 1000 - j.mudou_de_pasta.em < 30 * 86400 ? `<p class="aviso">${faz(j.mudou_de_pasta.em).replace(/^./, x => x.toUpperCase())}, este jogo passou a abrir por <span class="cam">${esc(j.mudou_de_pasta.para)}</span>, que parece uma versão nova. ${jaAberto(j.id) ? '' : `<button class="lk" data-outro-jogo="${esc(j.id)}">É outro jogo</button>`}</p>` : '';
  const botoes = fora ? (j.tirado_em ? `<button class="bt" data-devolver="${esc(j.id)}">Devolver à estante</button>` : '')
    : `${jogar(j)}${j.wand && !j.fora_desde && !jaAberto(j.id) ? `<button class="bt vaz" data-jogar="${esc(j.id)}" data-wand="${j.pelo_wand ? '' : '1'}">${j.pelo_wand ? 'Jogar sem o Impulse' : 'Jogar com o Impulse'}</button>` : ''}
      ${j.fora_desde ? `<button class="bt vaz" data-tirar="${esc(j.id)}">Tirar da estante</button>` : `<button class="bt vaz" data-pasta="${esc(j.id)}">Abrir a pasta</button>`}
      <button class="lk" data-editar="${esc(j.id)}">Editar</button><button class="lk" data-capas="${esc(j.id)}">Trocar a capa</button>${j.wand ? `<button class="lk" data-jp="wand" data-id="${esc(j.id)}">Ver no Impulse</button>` : ''}`;
  const nova = j.versao_nova && j.versao_nova !== j.versao, bp = (q, t) => `<button class="lk" data-jp="${q}" data-id="${esc(j.id)}">${t}</button>`;
  return `<section class="abertura obra" style="${tinta(j)}">${capa(j)}<a class="lk volta" href="#/jogos">Jogos</a>
    <div><h1 class="capa-t">${esc(nome(j))}</h1><p class="meio">${linha}</p>${avisos}<div class="fazer">${botoes}</div>${j.descricao ? `<p class="ler${j.descricao.length > 420 ? ' longo' : ''}">${esc(j.descricao)}</p>` : ''}</div></section>
  <div class="corpo"><div><section><h2 class="sub">Suas sessões</h2>${!ses.length ? '<p class="ap">As sessões aparecem aqui depois da primeira vez que você jogar pela Estante.</p>'
    : ses.length < 8 ? `<ul class="poucas">${j.sessoes.map(s => `<li><span>${dia(s.inicio)}</span><span class="num">${s.aberta ? 'agora' : tempo(s.segundos)}</span></li>`).join('')}</ul>`
    : `<div class="barras" role="img" aria-label="${pl(ses.length, 'sessão', 'sessões')}, a mais longa com ${tempo(maior)}">${ses.map(s => `<i style="height:${s.segundos / maior * 100}%" title="${dia(s.inicio)}, ${tempo(s.segundos)}"></i>`).join('')}</div><p class="nota">${pl(j.sessoes.length, 'sessão', 'sessões')}${j.sessoes.length > 24 ? ', as últimas 24 no desenho' : ` desde ${dia(ses[0].inicio)}`}. A mais longa teve ${tempo(Math.max(...j.sessoes.map(s => s.segundos)))}.</p>`}${!jaAberto(j.id) && (j.segundos || j.zerado) ? `<div class="fazer">${j.segundos ? bp('zerar', 'Zerar o tempo') : ''}${j.zerado ? bp('voltar', 'Devolver o tempo de antes') : ''}</div>` : ''}</section>
    <section><h2 class="sub"><label for="nt">Suas notas</label></h2><textarea id="nt" data-nota="${esc(j.id)}" maxlength="5000" placeholder="Onde você parou, uma senha, uma ideia">${esc(j.nota)}</textarea></section>
    ${outras.length ? `<section><h2 class="sub">Também abre por</h2><ul class="linhas">${outras.map((f, i) => `<li class="fonte"><span><b>${esc(LOJA[f.loja] || f.nome)}</b>${f.fora ? ' <span class="erro">fora do lugar</span>' : ''}<br><span class="ap cam">${esc(f.onde)}</span></span>
      <span class="fazer">${f.fora || jaAberto(j.id) ? '' : `<button class="lk" data-jogar="${esc(j.id)}" data-fonte="${i + 1}">Jogar por aqui</button>`}<button class="lk" data-principal="${esc(j.id)}" data-n="${i}">Usar sempre</button><button class="lk" data-separar="${esc(j.id)}" data-n="${i}">Separar</button></span></li>`).join('')}</ul></section>` : ''}</div>
    <aside><h2 class="sub">Ficha</h2>${ficha(dados)}${nova ? `<p class="versao"><b>Saiu a <span class="mt">${esc(j.versao_nova)}</span></b> ${bp('tenho', 'Já atualizei')}</p>` : ''}
    <div class="fazer">${j.pagina ? bp('abrir', 'Abrir a página do jogo') + (/store\.steampowered\.com/.test(j.pagina) ? '' : bp('versao', 'Ver se há versão nova')) : ''}${bp('ler', 'Dados de uma página')}${j.dados_de === 'steam' && j.loja !== 'steam' ? bp('outro', 'Estes dados são de outro jogo') : ''}</div></aside></div>`;
};

/* ---------- de onde os jogos vêm ---------- */
T.origens = async () => {
  const o = await api('/api/origens');
  const diz = l => !l.ligada ? 'Desligada' : l.erro ? `<span class="erro">${esc(l.erro)}</span>` : l.encontrada === false ? 'Não está neste computador' : l.encontrada == null ? 'Ainda não olhei' : pl(l.jogos, 'jogo', 'jogos');
  const liga = (attr, on, t) => `<button class="liga" role="switch" aria-checked="${on}" ${attr} aria-label="${esc(t)}"><span>${on ? 'Ligado' : 'Desligado'}</span></button>`;
  const volta = (l, t) => l.length ? `<ul class="linhas">${l.map(j => `<li class="fonte"><span><a href="#/jogo/${encodeURIComponent(j.id)}"><b>${esc(j.nome)}</b></a>${j.segundos ? ` <span class="ap">${tempo(j.segundos)}</span>` : ''}</span><button class="lk" data-devolver="${esc(j.id)}">${t}</button></li>`).join('')}</ul>` : '';
  return `<div class="cab-pag"><div><h1 class="pag">Lojas e pastas</h1><p class="ap">De onde vêm os jogos da sua estante. A Estante só lê: nada nas lojas nem nos jogos é mudado.</p></div>
    <button class="bt vaz fim" data-procurar${o.procurando ? ' disabled' : ''}>${o.procurando ? 'Procurando…' : 'Procurar agora'}</button></div>
  ${o.repetidos.length ? `<section class="sec"><div class="cab"><h2 class="sub">Parecem o mesmo jogo</h2></div><ul class="linhas">${o.repetidos.map(g => `<li class="fonte"><span><b>${esc(g[0].nome)}</b><br><span class="ap">${g.map(x => LOJA[x.loja] || 'Do computador').join(' e ')}</span></span>
    <span class="fazer"><button class="lk" data-juntar="${g.map(x => esc(x.id)).join(' ')}">Juntar num só</button><button class="lk" data-juntar="${g.map(x => esc(x.id)).join(' ')}" data-nao="1">São diferentes</button></span></li>`).join('')}</ul></section>` : ''}
  ${o.trocas.length ? `<section class="sec"><div class="cab"><h2 class="sub">Versões novas nas pastas</h2></div><ul class="linhas">${o.trocas.map(x => `<li class="fonte"><span><a href="#/jogo/${encodeURIComponent(x.id)}"><b>${esc(x.nome)}</b></a> <span class="ap">${faz(x.em)}</span><br><span class="ap cam">${esc(x.para)}</span></span><button class="lk" data-outro-jogo="${esc(x.id)}" aria-label="É outro jogo: ${esc(x.nome)}">É outro jogo</button></li>`).join('')}</ul></section>` : ''}
  <section class="sec"><div class="cab"><h2 class="sub">Lojas</h2></div><ul class="linhas">${o.lojas.map(l => `<li class="fonte"><span><b>${esc(l.nome)}</b> <span class="ap">${diz(l)}</span></span>${liga(`data-loja="${l.loja}"`, l.ligada, 'Mostrar os jogos de ' + l.nome)}</li>`).join('')}</ul></section>
  <section class="sec"><div class="cab"><h2 class="sub">Pastas acompanhadas</h2></div>${o.pastas.length ? `<ul class="linhas">${o.pastas.map(p => `<li class="fonte"><span><b class="cam">${esc(p.caminho)}</b> <span class="ap">${p.existe ? pl(p.jogos, 'jogo', 'jogos') : 'a pasta não está aqui agora'}</span></span><button class="lk" data-largar="${esc(p.caminho)}">Deixar de acompanhar</button></li>`).join('')}</ul>` : '<p class="ap">Nenhuma ainda. Escolha a pasta onde você guarda jogos sem loja, e os novos entram sozinhos.</p>'}
    <div class="fazer"><button class="bt" data-pasta-nova>Acompanhar uma pasta</button><button class="lk" data-novo>Pôr um jogo pelo arquivo</button></div>
    <p class="linha-liga"><span>Usar as pastas de dentro como coleções</span>${liga('data-colecoes', o.colecoes_pastas, 'Usar as pastas de dentro como coleções')}</p></section>
  <section class="sec"><div class="cab"><h2 class="sub">Capas</h2></div><p class="ap">A Estante procura na Steam, na loja do jogo e entre as imagens que vêm com ele. O que não achar, ela procura de novo depois de um mês.</p><div class="fazer"><button class="bt vaz" data-capas-todas>Procurar as que faltam</button></div></section>
  <section class="sec"><div class="cab"><h2 class="sub">Versões</h2></div><p class="ap">Para os jogos com uma página guardada que diz a versão, a Estante lê uma página de cada vez e avisa quais mudaram.</p><div class="fazer"><button class="bt vaz" data-versoes>Ver se há versões novas</button></div></section>
  <section class="sec"><div class="cab"><h2 class="sub">Impulse</h2><span class="ap">${o.wand.instalado ? (o.wand.versao ? `v${esc(o.wand.versao)} · atualização automática` : 'instalado · atualização automática') : o.wand.baixando ? 'baixando…' : 'ainda não baixado'}</span></div>
    <p class="ap">Cliente nativo de trainers e tabelas do Cheat Engine, gerenciado e atualizado automaticamente pela Estante.</p>
    <p class="linha-liga"><span>Mostrar quais jogos têm trainer</span>${liga('data-liga-wand', o.wand.ligado, 'Mostrar quais jogos têm trainer no Impulse')}</p>
    <div class="fazer">${o.wand.instalado ? '<button class="bt vaz" data-impulse-abrir>Abrir o Impulse</button>' : ''}<button class="bt vaz" data-impulse-atualizar${o.wand.baixando ? ' disabled' : ''}>${o.wand.baixando ? 'Baixando…' : o.wand.instalado ? 'Verificar atualização' : 'Instalar Impulse'}</button></div>
    ${o.wand.erro ? `<p class="erro">${esc(o.wand.erro)}</p>` : ''}</section>
  ${o.tirados.length ? `<section class="sec"><div class="cab"><h2 class="sub">Tirados por você</h2><span class="ap">com o tempo e as notas guardados</span></div>${volta(o.tirados, 'Devolver')}</section>` : ''}
  ${o.escondidos.length ? `<section class="sec"><div class="cab"><h2 class="sub">Escondidos</h2></div>${volta(o.escondidos, 'Mostrar de novo')}</section>` : ''}`;
};

/* ---------- a folha: editar e trocar a capa ---------- */
const folha = $('#folha');
const abrirFolha = (titulo, html) => { folha.innerHTML = `<div class="cab-f"><h2 class="tit" id="folha-t">${titulo}</h2><button class="lk" data-fecha>Fechar</button></div>${html}`; if (!folha.open) folha.showModal(); };
folha.addEventListener('click', e => { if (e.target === folha || e.target.closest('[data-fecha]')) folha.close(); });

async function editar(id) {
  const j = await api('/api/jogo/' + encodeURIComponent(id)), campo = (k, t, x, extra = '') => `<label>${t}<input name="${k}" value="${esc(x)}" ${extra}></label>`;
  abrirFolha('Editar', `<form data-id="${esc(id)}">${campo('nome', 'Nome', j.nome, 'required maxlength="300"')}<div class="dois">${campo('estudio', 'Estúdio', j.estudio)}${campo('ano', 'Ano', j.ano, 'inputmode="numeric" pattern="(19|20)[0-9]{2}" title="Quatro números, como 2024"')}</div>
    ${campo('etiquetas', 'Coleções, separadas por vírgula', (j.etiquetas?.etiqueta || []).join(', '))}<label>Sobre o jogo<textarea name="descricao" maxlength="5000">${esc(j.descricao)}</textarea></label>
    ${j.abrir ? '' : campo('argumentos', 'Opções de abertura (quase nunca precisa)', j.argumentos)}
    <label class="marca-se"><input type="checkbox" name="favorito"${j.favorito ? ' checked' : ''}> Favorito</label><label class="marca-se"><input type="checkbox" name="escondido"${j.escondido ? ' checked' : ''}> Esconder das listas</label>
    ${j.wand ? `<label class="marca-se"><input type="checkbox" name="pelo_wand"${j.pelo_wand ? ' checked' : ''}> Jogar sempre com o Impulse</label>` : ''}<p class="erro" role="alert"></p>
    <div class="fazer"><button class="bt">Guardar</button>${j.abrir || j.loja ? '' : `<button type="button" class="lk" data-arquivo="${esc(id)}">Mostrar onde o jogo está</button>`}<button type="button" class="lk" data-tirar="${esc(id)}">Tirar da estante</button></div></form>`);
}
/* os dados que uma página da internet tem do jogo: primeiro mostra, depois a pessoa escolhe o que usar */
function pagina(id, url = '', m = null, erro = '') {
  const linhas = m && [['Nome', m.nome], ['Quem fez', m.estudio], ['Ano', m.ano], ['Versão', m.versao], ['Situação', m.estado], ['Motor', m.motor], ['Gêneros', m.generos.join(', ')]].map(([k, x]) => [k, x && esc(x)]);
  abrirFolha('Dados de uma página', `<form data-pagina-de="${esc(id)}" class="busca-c"><label>Endereço da página do jogo, ou de uma imagem<input name="url" type="text" inputmode="url" value="${esc(url)}" autocomplete="off" spellcheck="false" required></label><button class="bt${m ? ' vaz' : ''}">Ler</button></form>
    ${erro ? `<p class="erro" role="alert">${esc(erro)}</p>` : ''}${m ? `<form data-pagina-usar="${esc(id)}">${ficha(linhas)}${m.descricao ? `<p class="ler ap corta">${esc(m.descricao)}</p>` : ''}
    ${m.nome ? '<label class="marca-se"><input type="checkbox" name="nome"> Trocar o nome do jogo</label><label class="marca-se"><input type="checkbox" name="dados" checked> Usar os dados acima</label>' : ''}
    ${m.imagens ? `<fieldset class="p-imgs"><legend>Usar como capa</legend>${Array.from({length: m.imagens}, (_, i) => `<label><input type="radio" name="imagem" value="${i}"${!m.nome && !i ? ' checked' : ''}><img src="/api/jogo/${encodeURIComponent(id)}/pagina/${i}?v=${Date.now()}" alt="Imagem ${i + 1}" loading="lazy"></label>`).join('')}</fieldset>` : ''}
    <p class="erro" role="alert"></p><div class="fazer"><button class="bt">Usar no jogo</button></div></form>` : '<p class="ap">Serve a página do itch.io, da Steam, do F95zone ou de quem fez o jogo. A Estante lê a página uma vez e mostra o que achou, antes de mudar qualquer coisa.</p>'}`);
  $$('.p-imgs img', folha).forEach(i => { i.onerror = () => i.closest('label').remove(); });
}
folha.addEventListener('submit', async e => {
  const f = e.target, {paginaDe, paginaUsar} = f.dataset, b = $('button:not([type=button])', f);
  if (!paginaDe && !paginaUsar) return;
  e.preventDefault();
  b.disabled = true;
  if (paginaDe) {
    const url = f.url.value.trim();
    b.textContent = 'Lendo…';
    try { const m = await pedir(paginaDe, '/pagina', {url}); if (folha.open) pagina(paginaDe, url, m); } catch (x) { if (folha.open) pagina(paginaDe, url, null, x.message); }
    return;
  }
  const im = $('[name=imagem]:checked', f)?.value;
  if (!f.nome?.checked && !f.dados?.checked && !im) { b.disabled = false; $('.erro', f).textContent = 'Escolha o que usar.'; return; }
  try { await pedir(paginaUsar, '/pagina/usar', {nome: !!f.nome?.checked, dados: !!f.dados?.checked, imagem: im ? +im : null}); folha.close(); recado('Guardado.'); } catch (x) { $('.erro', f).textContent = x.message; b.disabled = false; }
});
const juntou = r => recado('Agora é um jogo só, com o tempo somado. Dá para separar na página dele.', ['Desfazer', async () => { await api('/api/jogos/desfazer-juntar', {metodo: 'POST', corpo: {ids: r.juntou}}); document.dispatchEvent(new CustomEvent('redesenhar')); recado('Voltaram a ser jogos separados, cada um com o que tinha.'); }]);
function juntarEscolhidos() {
  const l = acervo.jogos.filter(j => v.sel.has(j.id)).sort((a, b) => b.segundos - a.segundos);
  abrirFolha('Juntar num só', `<form data-juntar-varios><fieldset class="j-qual"><legend class="ap">Os tempos se somam. Qual fica com o nome, a capa e as notas?</legend>${l.map((j, i) => `<label class="marca-se"><input type="radio" name="principal" value="${esc(j.id)}"${i ? '' : ' checked'}> <span><b>${esc(nome(j))}</b> <span class="ap">${[loja(j), tempo(j.segundos)].filter(Boolean).join(', ')}</span></span></label>`).join('')}</fieldset><p class="erro" role="alert"></p><div class="fazer"><button class="bt">Juntar</button></div></form>`);
}
folha.addEventListener('submit', async e => {
  const f = e.target;
  if (!('juntarVarios' in f.dataset)) return;
  e.preventDefault();
  try {
    const r = await api('/api/jogos/juntar', {metodo: 'POST', corpo: {ids: [...v.sel], principal: $('[name=principal]:checked', f).value}});
    v.sel.clear();
    v.escolher = false;
    folha.close();
    document.dispatchEvent(new CustomEvent('redesenhar'));
    juntou(r);
  } catch (x) { $('.erro', f).textContent = x.message; }
});
folha.addEventListener('submit', async e => {
  const f = e.target;
  if (!f.dataset.id && !f.dataset.busca) return; // uma folha de outra tela
  e.preventDefault();
  if (f.dataset.busca) return capas(f.dataset.busca, f.q.value);
  const corpo = {nome: f.nome.value, estudio: f.estudio.value, ano: f.ano.value.trim() ? +f.ano.value : null, descricao: f.descricao.value, favorito: f.favorito.checked, escondido: f.escondido.checked,
    etiquetas: f.etiquetas.value.split(',').map(x => x.trim()).filter(Boolean), ...(f.argumentos && {argumentos: f.argumentos.value}), ...(f.pelo_wand && {pelo_wand: f.pelo_wand.checked})};
  try { await pedir(f.dataset.id, '', corpo, 'PATCH'); folha.close(); recado('Guardado.'); } catch (x) { $('.erro', f).textContent = x.message; }
});

async function capas(id, busca = '') {
  abrirFolha('Trocar a capa', '<p class="ap" role="status">Procurando capas…</p>');
  let r;
  try { r = await api(`/api/jogo/${encodeURIComponent(id)}/capas?busca=${encodeURIComponent(busca)}`); } catch (x) { return abrirFolha('Trocar a capa', `<p class="erro" role="alert">${esc(x.message)}</p>`); }
  if (!folha.open) return;
  abrirFolha('Trocar a capa', `<form data-busca="${esc(id)}" class="busca-c"><label>Procurar por outro nome<input name="q" value="${esc(r.termo)}" autocomplete="off"></label><button class="bt vaz">Procurar</button><label class="bt vaz arq">Usar uma imagem minha<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" data-imagem="${esc(id)}"></label></form>
    ${r.avisos.map(a => `<p class="erro">${esc(a)}</p>`).join('')}<div class="ops">${r.opcoes.map(o => `<button data-op="${o.n}" data-id="${esc(id)}"><span class="capa" style="--pp:2/3"><img src="/api/jogo/${encodeURIComponent(id)}/capas/${o.n}?v=${Date.now()}" alt="" loading="lazy"></span><span class="nota">${esc(o.de)}</span></button>`).join('')}</div>
    <p class="ap vz"${r.opcoes.length ? ' hidden' : ''}>A Estante procurou e não achou capa com esse nome. Tente outro, ou use uma imagem sua.</p>`);
  // nem todo jogo da Steam tem capa em pé: a opção que não abre sai da lista
  $$('.ops img', folha).forEach(i => { i.onerror = () => { i.closest('button').remove(); if (!$('.ops button', folha)) $('.vz', folha).hidden = false; }; });
}
document.addEventListener('change', async e => {
  const d = e.target.dataset;
  try {
    if (d.imagem && e.target.files[0]) {
      const r = await fetch(`/api/jogo/${encodeURIComponent(d.imagem)}/capa`, {method: 'POST', headers: {'X-Estante': '1', 'Content-Type': 'application/octet-stream'}, body: e.target.files[0]});
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erro || 'Essa imagem não entrou.');
      folha.close();
      recado('Capa trocada.');
    } else if ('sit' in d) { await pedir(d.sit, '', {situacao: e.target.value}, 'PATCH'); recado('Guardado.'); }
    else if (d.nota) await pedir(d.nota, '', {nota: e.target.value}, 'PATCH');
  } catch (x) { recado(x.message); }
});
// as notas se guardam enquanto você escreve
let guardaNota;
document.addEventListener('input', e => {
  const {nota} = e.target.dataset, texto = e.target.value;
  if (!nota) return;
  clearTimeout(guardaNota);
  guardaNota = setTimeout(() => pedir(nota, '', {nota: texto}, 'PATCH').catch(x => recado('A nota não ficou guardada. ' + x.message)), 700);
});

/** A pasta nova era de outro jogo: separa os dois. */
export async function outroJogo(id) {
  const r = await pedir(id, '/outro-jogo');
  recado('Agora são dois jogos, cada um na sua pasta.');
  location.hash = '#/jogo/' + r.id;
}
/* ---------- o que cada botão faz. Devolve false se o botão não é daqui ---------- */
export async function clique(b, redesenha) {
  const d = b.dataset, espera = async f => { b.disabled = true; try { return await f(); } catch (x) { recado(x.message); } finally { b.disabled = false; } };
  if (d.j) {
    const [k, x] = [d.j.slice(0, d.j.indexOf(':')), d.j.slice(d.j.indexOf(':') + 1)];
    if (k === 'limpar') Object.assign(v, {sit: '', origem: '', colecao: ''}); else v[k] = x;
    if (k === 'ver') { redesenha.estado.tela = {...redesenha.estado.tela, jogos: x}; api('/api/tela', {metodo: 'PUT', corpo: {jogos: x}}).catch(() => {}); }
    await redesenha(`[data-j="${CSS.escape(d.j)}"]`);
  } else if ('jEscolher' in d) { v.escolher = !v.escolher; v.sel.clear(); await redesenha('[data-j-escolher]'); }
  else if ('jTodos' in d) { v.sel = new Set(mostrados.map(j => j.id)); await redesenha('[data-j-todos]'); }
  else if ('jFav' in d) await espera(() => mudarVarios({favorito: !!d.jFav}, d.jFav ? 'nos favoritos.' : 'fora dos favoritos.'));
  else if ('jJuntar' in d) juntarEscolhidos();
  else if ('jSortear' in d) sortear();
  else if ('jArrumar' in d) arrumar({titulo: 'Arrumar coleções', nota: 'Uma barra põe uma coleção dentro de outra: RPG/Ação. As que vêm das pastas dos jogos só mudam lá.', url: '/api/jogos/colecao', volta: antes => api('/api/jogos', {metodo: 'PUT', corpo: {jogos: antes}}),
    ficam: q => q === 1 ? 'O jogo continua' : `Os ${n(q)} jogos continuam`, nomes: partesDe(acervo.jogos.flatMap(j => j.colecoes)).map(c => [c, pl(acervo.jogos.filter(j => j.colecoes.some(x => x === c || x.startsWith(c + '/'))).length, 'jogo', 'jogos')])});
  else if ('versoes' in d) await espera(async () => { const r = await api('/api/jogos/versoes', {metodo: 'POST'}); recado(`Olhando ${pl(r.paginas, 'página', 'páginas')}, uma de cada vez. A Estante avisa quando terminar.`); });
  else if (d.jp) await espera(async () => {
    const id = d.id;
    if (d.jp === 'ler') return pagina(id, (await api('/api/jogo/' + encodeURIComponent(id))).pagina || '');
    if (d.jp === 'wand') return pedir(id, '/wand');
    if (d.jp === 'abrir') return pedir(id, '/pagina/abrir');
    if (d.jp === 'tenho') { await pedir(id, '/versao', {tenho: true}); return recado('Anotado.'); }
    if (d.jp === 'versao') { b.textContent = 'Lendo a página…'; try { const r = await pedir(id, '/versao'); recado(r.versao === r.tenho ? `Você já tem a versão da página, ${r.versao}.` : `Saiu a ${r.versao}.`); } finally { b.textContent = 'Ver se há versão nova'; } return; }
    if (d.jp === 'outro') { await pedir(id, '/nao-e-este'); return recado('Os dados saíram. A Estante não procura mais este jogo na Steam.'); }
    await pedir(id, '/zerar', {voltar: d.jp === 'voltar'});
    recado(d.jp === 'voltar' ? 'O tempo de antes voltou.' : 'O tempo foi zerado.', d.jp === 'voltar' ? null : ['Desfazer', () => pedir(id, '/zerar', {voltar: true})]);
  });
  else if (d.jogar) await espera(async () => {
    const r = await pedir(d.jogar, '/abrir', {fonte: +(d.fonte || 0), ...('wand' in d && {wand: !!d.wand})});
    if (!r.conta) recado('Aberto. Por este atalho a Estante não consegue ver quando o jogo fecha, então o tempo não conta.');
  });
  else if (d.arquivo) await espera(async () => { const r = await pedir(d.arquivo, '/arquivo'); if (!r.desistiu) { folha.close(); recado('Pronto. O jogo abre por aí agora.'); } });
  else if (d.pasta) await espera(() => pedir(d.pasta, '/pasta'));
  else if (d.editar) await espera(() => editar(d.editar));
  else if (d.capas) await capas(d.capas);
  else if (d.op) await espera(async () => { await pedir(d.id, '/capa', {n: +d.op}); folha.close(); recado('Capa trocada. A de antes continua entre as opções.'); });
  else if (d.tirar) await espera(async () => {
    await pedir(d.tirar, '/tirar');
    folha.close();
    location.hash = '#/jogos';
    recado('O jogo saiu da estante. O tempo e as notas ficam guardados.', ['Desfazer', () => pedir(d.tirar, '/devolver')]);
  });
  else if (d.devolver) await espera(async () => { await pedir(d.devolver, '/devolver'); recado('De volta à estante.'); });
  else if (d.principal) await espera(async () => { await pedir(d.principal, '/principal', {n: +d.n}); recado('O jogo abre por aí agora.'); });
  else if (d.separar) await espera(async () => { const r = await pedir(d.separar, '/separar', {n: +d.n}); recado(r.voltou ? 'Agora são dois jogos, cada um com o tempo e as notas que tinha.' : 'Agora são dois jogos. O tempo ficou com o primeiro.'); location.hash = '#/jogo/' + r.id; });
  else if (d.outroJogo) await espera(() => outroJogo(d.outroJogo));
  else if (d.juntar) await espera(async () => { const ids = d.juntar.split(' '); const r = await api('/api/jogos/juntar', {metodo: 'POST', corpo: {ids, principal: ids[0], nao: !!d.nao}}); if (!d.nao) juntou(r); });
  else if ('novo' in d) await espera(async () => { const r = await api('/api/jogos/novo', {metodo: 'POST'}); if (r.id) { location.hash = '#/jogo/' + r.id; recado(r.novo ? 'O jogo entrou na estante.' : 'Esse jogo já estava na estante.'); } });
  else if ('pastaNova' in d) await espera(async () => { const r = await api('/api/pastas', {metodo: 'POST'}); if (!r.desistiu) recado('Procurando jogos nessa pasta.'); });
  else if (d.largar) await espera(async () => { await api('/api/pastas', {metodo: 'DELETE', corpo: {caminho: d.largar}}); recado('A Estante não acompanha mais essa pasta. Os jogos dela continuam aqui.'); });
  else if (d.loja) await espera(() => api('/api/origens', {metodo: 'PUT', corpo: {loja: d.loja, ligada: b.getAttribute('aria-checked') !== 'true'}}));
  else if ('colecoes' in d) await espera(() => api('/api/origens', {metodo: 'PUT', corpo: {colecoes_pastas: b.getAttribute('aria-checked') !== 'true'}}));
  else if ('ligaWand' in d) await espera(() => api('/api/origens', {metodo: 'PUT', corpo: {wand: b.getAttribute('aria-checked') !== 'true'}}));
  else if ('impulseAbrir' in d) await espera(async () => { await api('/api/impulse/abrir', {metodo: 'POST'}); recado('Abrindo o Impulse.'); });
  else if ('impulseAtualizar' in d) await espera(async () => {
    const antes = b.textContent; b.textContent = 'Verificando…';
    try {
      const r = await api('/api/impulse/atualizar', {metodo: 'POST'});
      recado(r.erro || (r.adiado ? 'Nova versão do Impulse baixada; será aplicada quando você fechar o Impulse.' : r.atualizou ? `Impulse atualizado para a versão ${r.versao}.` : `Impulse já está na última versão${r.versao ? ' (' + r.versao + ')' : ''}.`));
    } finally { b.textContent = antes; }
  });
  else if ('procurar' in d) await espera(() => api('/api/procurar', {metodo: 'POST'}));
  else if ('capasTodas' in d) await espera(async () => { const r = await api('/api/procurar', {metodo: 'POST', corpo: {capas: true}}); recado(r.fila ? `Procurando capa e dados de ${pl(r.fila, 'jogo', 'jogos')}. Pode levar alguns minutos.` : 'Todos os jogos já têm capa e dados.'); });
  else return false;
  return true;
}
document.addEventListener('change', async e => { const k = e.target.dataset.js; if (k) { v[k] = e.target.value; document.dispatchEvent(new CustomEvent('redesenhar', {detail: `[data-js="${k}"]`})); } });
document.addEventListener('change', async e => {
  const d = e.target.dataset, x = e.target.value;
  if (d.jSel) { v.sel[e.target.checked ? 'add' : 'delete'](d.jSel); $('.b-barra').innerHTML = barra(); return; }
  if (!d.jMuda || !x) return;
  e.target.blur();
  try {
    if (d.jMuda === 'sit') await mudarVarios({situacao: x === '-' ? '' : x}, x === '-' ? 'sem situação.' : `em “${SITUACAO[x]}”.`);
    else if (d.jMuda === 'sai') await mudarVarios({tirar: [x]}, `fora de ${bonita(x)}.`);
    else if (x === '+') { novaCategoria(t => mudarVarios({por: [t]}, `em ${bonita(t)}.`), 'Nova coleção'); $('.b-barra').innerHTML = barra(); }
    else await mudarVarios({por: [x]}, `em ${bonita(x)}.`);
  } catch (y) { recado(y.message); }
});
