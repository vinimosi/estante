// Os capítulos baixados: a fila, o que precisa de atenção, o espaço que ocupam e a pasta deles.
import {$, api, cap, esc, n, pl, recado} from '../base.js';
import {T} from '../telas.js';
import {jeito} from './confirmar.js';

const v = {certeza: '', tudo: false};
const SIT = {fila: 'Na fila', baixando: 'Baixando', pausado: 'Pausado', erro: 'Não deu certo'};
const PROB = {ausente: 'O arquivo não está mais na pasta.', estragado: 'O arquivo mudou ou não abre.'};
export const peso = b => b == null ? '' : b >= 1e9 ? `${cap((b / 1e9).toFixed(1).replace('.0', ''))} GB` : `${n(Math.max(1, Math.round(b / 1e6)))} MB`;
const nome = x => x.numero == null ? x.rotulo : `${x.temporada ? `Temporada ${x.temporada}, capítulo` : 'Capítulo'} ${cap(x.numero)}`;
const conta = x => x.paginas ? `${n(x.prontas)} de ${pl(x.paginas, 'página', 'páginas')}` : '';
const obra = x => `<a class="lk" href="#/serie/${encodeURIComponent(x.serie)}">${esc(x.nome)}</a>`;
// o que manda arquivo para a Lixeira pede um segundo clique no mesmo botão
const certeza = (chave, diz, certo) => `<button class="lk" data-b-certeza="${esc(chave)}">${v.certeza === chave ? certo : diz}</button>`;

function naFila(x, i, l) {
  const parado = x.situacao === 'pausado' || x.situacao === 'erro', espera = x.situacao === 'fila', antes = l[i - 1]?.situacao === 'fila', depois = l[i + 1]?.situacao === 'fila', t = esc(`${nome(x)} de ${x.nome}`);
  return `<li class="b-um" data-b-id="${x.id}"><span><b>${esc(nome(x))}</b> ${obra(x)}<span class="nota f-uma"><span class="b-sit">${SIT[x.situacao]}</span><span class="b-conta">${conta(x) && ', ' + conta(x)}</span>${x.fonte ? ` · ${esc(x.fonte)}` : ''}</span>${x.erro ? `<span class="erro nota f-uma">${esc(x.erro)}${x.jeito ? ' ' + jeito(x.jeito, x.jeito_fonte, 'lk') : ''}</span>` : ''}
    ${x.paginas ? `<progress max="${x.paginas}" value="${x.prontas}" aria-label="${t}"></progress>` : ''}</span>
    <span class="fazer">${espera && antes ? `<button class="lk" data-b-mover="cima" data-id="${x.id}" aria-label="Subir ${t}">Subir</button>` : ''}${espera && depois ? `<button class="lk" data-b-mover="baixo" data-id="${x.id}" aria-label="Descer ${t}">Descer</button>` : ''}
    ${parado ? `<button class="lk" data-b-ids="continuar" data-id="${x.id}">${x.situacao === 'erro' ? 'Tentar de novo' : 'Continuar'}</button>` : `<button class="lk" data-b-ids="pausar" data-id="${x.id}">Pausar</button>`}<button class="lk" data-b-ids="cancelar" data-id="${x.id}">Cancelar</button></span></li>`;
}

T.downloads = async () => {
  const d = await api('/api/downloads'), a = d.achados, soma = d.obras.reduce((t, o) => t + o.bytes, 0), caps = d.obras.reduce((t, o) => t + o.capitulos, 0), mostra = v.tudo ? d.fila : d.fila.slice(0, 60);
  const paradas = d.fila.filter(x => x.situacao === 'erro' || x.situacao === 'pausado'), andando = d.fila.length > paradas.length;
  const atencao = [
    a.fora ? `<p class="erro">A pasta dos capítulos não está no lugar. Se ela fica num disco de fora, ligue o disco e confira de novo.</p>` : '',
    d.problemas.length ? `<ul class="linhas">${d.problemas.slice(0, 60).map(x => `<li class="b-um"><span><b>${esc(nome(x))}</b> ${obra(x)}<span class="nota f-uma">${PROB[x.problema]}</span></span><span class="fazer"><button class="lk" data-b-denovo="${x.cap}" data-serie="${esc(x.serie)}">Baixar de novo</button><button class="lk" data-b-ids="esquecer" data-id="${x.id}">Tirar da lista</button></span></li>`).join('')}</ul>` : '',
    a.quantos_soltos ? `<details class="p-onde"><summary>${pl(a.quantos_soltos, 'arquivo na pasta que a Estante não conhece', 'arquivos na pasta que a Estante não conhece')}</summary><ul>${a.soltos.map(x => `<li class="nota cam">${esc(x)}</li>`).join('')}</ul><p class="ap">A Estante não mexe neles.</p></details>` : '',
    a.sobras.length ? `<p>${pl(a.sobras.length, 'download interrompido deixou páginas soltas', 'downloads interrompidos deixaram páginas soltas')} na pasta. ${certeza('sobras', 'Mandar para a Lixeira', 'Clique de novo para mandar')}</p>` : ''].join('');
  return `<div class="cab-pag"><div><h1 class="pag">Downloads</h1><p class="ap">${caps ? `${pl(caps, 'capítulo guardado', 'capítulos guardados')}, ${peso(soma)}` : 'Capítulos guardados para ler sem internet.'}</p></div><a class="lk" href="#/leitura">Leitura</a></div>
  ${d.motivo ? `<p class="erro" role="alert">${esc(d.motivo)}</p>` : ''}
  ${d.tarefa ? `<div class="b-tarefa" role="status"><p><b>${esc(d.tarefa.nome)}</b> <span class="b-conta">${d.tarefa.total ? `${n(d.tarefa.feitos)} de ${n(d.tarefa.total)}` : ''}</span></p><progress${d.tarefa.total ? ` max="${d.tarefa.total}" value="${d.tarefa.feitos}"` : ''} aria-label="${esc(d.tarefa.nome)}"></progress></div>`
    : d.copiar.capitulos ? `<div class="f-visto"><p class="ler">A Estante 2 já tem ${pl(d.copiar.capitulos, 'capítulo baixado', 'capítulos baixados')} (${peso(d.copiar.bytes)}). Dá para copiar para cá; os de lá continuam onde estão.</p><div class="fazer"><button class="bt" data-b-faz="copiar">Copiar para cá</button></div></div>` : ''}
  <section class="sec"><div class="cab"><h2 class="sub">Fila</h2>${d.fila.length ? `<span class="ap">${pl(d.fila.length, 'capítulo', 'capítulos')}${d.parados ? ', tudo pausado' : ''}</span>` : ''}${d.parados || d.motivo ? '<button class="lk" data-b-faz="continuar">Continuar</button>' : andando ? '<button class="lk" data-b-faz="pausar">Pausar tudo</button>' : ''}</div>
    ${d.fila.length ? `<ul class="linhas b-fila">${mostra.map(naFila).join('')}</ul><div class="fazer">${d.fila.length > mostra.length ? `<button class="lk" data-b-tudo>Mostrar os ${n(d.fila.length)}</button>` : ''}${paradas.length > 1 ? `<button class="lk" data-b-varios="${paradas.map(x => x.id).join()}">Tentar de novo os ${n(paradas.length)} parados</button>` : ''}</div>`
      : '<p class="ap">Nada na fila. Escolha os capítulos na página da obra.</p>'}</section>
  ${atencao ? `<section class="sec"><div class="cab"><h2 class="sub">Precisa de atenção</h2></div>${atencao}</section>` : ''}
  ${d.obras.length ? `<section class="sec"><div class="cab"><h2 class="sub">Guardados</h2></div><ul class="linhas">${d.obras.map(o => `<li class="b-um"><span><a class="lk" href="#/serie/${encodeURIComponent(o.id)}"><b>${esc(o.nome)}</b></a><span class="nota f-uma">${pl(o.capitulos, 'capítulo', 'capítulos')}, ${peso(o.bytes)}${o.lidos ? `, ${pl(o.lidos, 'já lido', 'já lidos')}` : ''}</span></span>
    <span class="fazer">${o.lidos && o.lidos < o.capitulos ? certeza('lidos ' + o.id, 'Apagar os lidos', `Clique de novo: ${n(o.lidos)} para a Lixeira`) : ''}${certeza('todos ' + o.id, 'Apagar todos', `Clique de novo: ${n(o.capitulos)} para a Lixeira`)}</span></li>`).join('')}</ul></section>` : ''}
  <section class="sec"><div class="cab"><h2 class="sub">Pasta</h2></div><p class="cam">${esc(d.pasta)}</p><p class="ap">${d.livre == null ? 'O disco não respondeu.' : `${peso(d.livre)} livres no disco.`} Os capítulos são arquivos CBZ, que abrem em outros leitores de quadrinhos.</p>
    ${d.antiga ? `<div class="f-visto"><p class="ler">Os arquivos da pasta antiga continuam em <span class="cam">${esc(d.antiga)}</span>.</p><div class="fazer">${certeza('antiga', 'Mandar os de lá para a Lixeira', 'Clique de novo para mandar')}<button class="lk" data-b-faz="deixar">Deixar lá</button></div></div>` : ''}
    <div class="fazer"><button class="lk" data-b-faz="mostrar">Abrir a pasta</button><button class="lk" data-b-faz="pasta"${d.tarefa ? ' disabled' : ''}>Mudar de pasta</button><button class="lk" data-b-faz="conferir"${d.tarefa ? ' disabled' : ''}>Conferir os arquivos</button></div></section>`;
};

export function pediu(r) {
  const nao = [r.trancados && pl(r.trancados, 'está trancado na fonte', 'estão trancados na fonte'), r.sem_fonte && pl(r.sem_fonte, 'não tem fonte para baixar', 'não têm fonte para baixar')].filter(Boolean).join('; ');
  recado((r.entraram ? `${pl(r.entraram, 'capítulo entrou', 'capítulos entraram')} na fila.` : r.ja ? 'Já está baixado ou na fila.' : 'Nada para baixar.') + (nao ? ` ${nao[0].toUpperCase()}${nao.slice(1)}.` : ''), r.entraram ? ['Ver a fila', () => { location.hash = '#/downloads'; }] : null);
}

export async function clique(b, redesenha) {
  const d = b.dataset, post = (fim, corpo = {}) => api('/api/downloads/' + fim, {metodo: 'POST', corpo}), foram = r => recado(`${pl(r.foram, 'capítulo foi', 'capítulos foram')} para a Lixeira.`);
  const faz = async f => { b.disabled = true; try { await f(); await redesenha(); } catch (x) { b.disabled = false; recado(x.message); } };
  if (d.bCerteza) {
    if (v.certeza !== d.bCerteza) {
      v.certeza = d.bCerteza;
      await redesenha(`[data-b-certeza="${CSS.escape(d.bCerteza)}"]`);
      setTimeout(() => { if (v.certeza === d.bCerteza) { v.certeza = ''; if (location.hash === '#/downloads') redesenha(); } }, 6000);
      return true;
    }
    const [oque, ...resto] = d.bCerteza.split(' '), serie = resto.join(' ');
    v.certeza = '';
    await faz(async () => {
      if (oque === 'sobras') await post('sobras');
      else if (oque === 'antiga') await post('pasta/antiga');
      else foram(await post('apagar', {serie, lidos: oque === 'lidos'}));
    });
  } else if (d.bIds) await faz(() => post(d.bIds, {ids: [+d.id]}));
  else if (d.bVarios) await faz(() => post('continuar', {ids: d.bVarios.split(',').map(Number)}));
  else if (d.bMover) await faz(() => post('mover', {id: +d.id, para: d.bMover}));
  else if (d.bDenovo) await faz(async () => pediu(await post('pedir', {serie: d.serie, caps: [+d.bDenovo]})));
  else if ('bTudo' in d) { v.tudo = true; await redesenha(); }
  else if (d.bFaz) await faz(() => d.bFaz === 'deixar' ? post('pasta/antiga', {deixar: true}) : post(d.bFaz));
  else return false;
  return true;
}

// uma página a mais não redesenha a tela: só o número e a barra mudam
export function andou(x) {
  const e = x.tarefa ? $('.b-tarefa') : $(`[data-b-id="${x.id}"]`), feitos = x.tarefa ? x.tarefa.feitos : x.prontas, total = x.tarefa ? x.tarefa.total : x.paginas, p = e && $('progress', e);
  if (!e) return;
  if (p) { p.max = total; p.value = feitos; }
  $('.b-conta', e).textContent = x.tarefa ? `${n(feitos)} de ${n(total)}` : `, ${conta(x)}`;
}
