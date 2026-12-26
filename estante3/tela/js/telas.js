// Cada tela devolve o HTML dela. As que precisam de mais dados são assíncronas.
import {api, dia, esc, faz, n, pl} from './base.js';
import {capa, nome, tinta} from './obras.js';

export const ETAPAS = {copiando: 'Copiando os arquivos da Estante 2', jogos: 'Guardando os jogos', series: 'Guardando as séries', historico: 'Guardando o histórico',
  capas: 'Trazendo as capas', conferindo: 'Conferindo item por item'};
export const vistas = {jogos: {ordem: 'recente', sobe: false}, leitura: {ordem: 'recente', sobe: false, lista: ''}, mostra: 100};

export const porNome = (a, b) => nome(a).localeCompare(nome(b), 'pt-BR', {numeric: true});
export const cabec = (tela, cols) => `<thead><tr>${cols.map(([k, t, cls = '']) => {
  const v = vistas[tela], on = v.ordem === k;
  return `<th class="${cls}" ${on ? `aria-sort="${v.sobe ? 'ascending' : 'descending'}"` : ''}><button data-ordem="${tela}:${k}">${t}</button></th>`;
}).join('')}</tr></thead>`;
export const ordenar = (lista, tela, ordens) => {
  const {ordem, sobe} = vistas[tela], r = [...lista].sort((a, b) => ordens[ordem](a, b) || porNome(a, b));
  return sobe ? r.reverse() : r;
};
export const vazio = (titulo, texto, acao = '') => `<div class="vazio"><h1 class="tit">${titulo}</h1><p class="ap">${texto}</p>${acao}</div>`;

/* ---------- antes de ter dados, enquanto traz e quando algo falha ---------- */
const TIPO = {sozinha: 'guardada sozinha', pedida: 'guardada por você', antes: 'de antes de voltar a uma cópia'};
const hora = t => new Date(t * 1000).toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'});
const linhasDeCopia = l => l.length ? `<ul class="linhas">${l.map(c => `<li class="fonte"><span><b>${esc(dia(c.em))}, às ${hora(c.em)}</b> <span class="ap">${TIPO[c.tipo]}, ${n(Math.max(1, Math.round(c.tamanho / 1e5)) / 10)} MB</span></span><button class="lk" data-voltar-copia="${esc(c.nome)}" data-quando="${esc(dia(c.em))}, às ${hora(c.em)}">Voltar a esta</button></li>`).join('')}</ul>` : '<p class="ap">Nenhuma cópia ainda.</p>';
const doZero = (e, classe, t) => e.situacao === 'vazia' ? `<div class="fazer"><button class="${classe}" data-do-zero>${t}</button></div>` : '';
export function semDados(e) {
  if (e.trazendo) return e.trazendo.etapa === 'voltando' ? vazio('Voltando à cópia.', 'Leva alguns segundos.') : andamento(e.trazendo);
  const motivo = e.problema || e.falha || (e.conferencia && !e.conferencia.certo ? 'A conferência achou diferenças, então nada foi trocado.' : '');
  const aviso = motivo ? `<p class="erro" role="alert">${esc(motivo)}</p>` : '';
  const dif = e.conferencia && !e.conferencia.certo ? conferencia(e.conferencia) : '';
  const copias = e.situacao === 'problema' && e.copias.length ? `<section class="sec"><h2 class="sub">As cópias de segurança</h2><p class="ler ap">Escolha uma para a Estante voltar a como estava naquele momento. O arquivo que não abriu continua guardado na pasta de dados.</p>${linhasDeCopia(e.copias)}</section>` : '';
  if (copias) return `<div class="branco"><h1 class="capa-t">Os dados desta Estante não abriram.</h1>${aviso}</div>${copias}${e.tem_antiga ? '<section class="sec"><h2 class="sub">Ou começar dos dados da Estante 2</h2><div class="fazer"><button class="bt vaz" data-trazer>Trazer os dados</button></div></section>' : ''}`;
  if (!e.tem_antiga) return `<div class="branco"><h1 class="capa-t">Sua estante ainda está em branco.</h1>${aviso}<p class="ler ap">Ela guarda os seus jogos, o que você lê e o que você ouve, só neste computador. Os jogos das lojas entram sozinhos; o resto você escolhe.</p>${doZero(e, 'bt', 'Começar')}</div>`;
  return `<div class="branco"><h1 class="capa-t">${e.situacao === 'problema' ? 'Os dados desta Estante não abriram.' : 'Sua estante ainda está em branco.'}</h1>${aviso}
    <p class="ler ap">Os dados da Estante 2 estão neste computador. A Estante 3 traz uma cópia dos jogos, das séries, do histórico e das capas, e confere tudo item por item. Os da Estante 2 só são lidos: ficam como estão.</p>
    <div class="fazer"><button class="bt" data-trazer>Trazer os dados</button>${e.situacao === 'vazia' ? '<button class="lk" data-do-zero>Começar sem eles</button>' : ''}</div></div>${dif}`;
}
export function andamento(t) {
  const passos = Object.keys(ETAPAS), i = passos.indexOf(t.etapa);
  return `<div class="branco" aria-busy="true"><h1 class="capa-t">Trazendo a sua estante.</h1>
    <ol class="passos">${passos.map((p, k) => `<li class="${k < i ? 'feito' : k === i ? 'ja' : ''}"${k === i ? ' aria-current="step"' : ''}>${ETAPAS[p]}${k === i && t.parte ? ` <span class="num">${Math.round(t.parte * 100)}%</span>` : k < i ? '<span class="so-leitor"> (pronto)</span>' : ''}</li>`).join('')}</ol>
    <span class="prog" aria-hidden="true"><i style="width:${Math.round((Math.max(0, i) + (t.parte || 0)) / passos.length * 100)}%"></i></span></div>`;
}
export const abrindo = () => '<p class="ap abrindo" role="status">Abrindo a estante…</p>';
export const falhou = t => vazio('Isto não abriu.', esc(t), '<button class="bt" data-de-novo>Tentar de novo</button>');

function conferencia(c) {
  return `<section class="sec"><div class="cab"><h2 class="sub">A conferência</h2><span class="ap">${dia(c.quando)}, às ${new Date(c.quando * 1000).toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'})}</span></div>
    <div class="rola"><table class="conta"><thead><tr><th scope="col">O que</th><th scope="col" class="d">Estante 2</th><th scope="col" class="d">Estante 3</th><th scope="col"><span class="so-leitor">Resultado</span></th></tr></thead><tbody>
    ${c.itens.map(i => `<tr><td>${esc(i.nome)}</td><td class="d num">${n(i.antes)}</td><td class="d num">${n(i.agora)}</td><td>${i.antes === i.agora ? '<span class="certo">igual</span>' : '<span class="erro">diferente</span>'}</td></tr>`).join('')}</tbody></table></div>
    <p class="ap nota-c">${c.diferencas.length ? `<span class="erro">Diferenças achadas: ${c.diferencas.map(esc).join('; ')}</span>` : 'Além das contagens, refiz os dados antigos a partir dos novos e comparei cada valor. Nenhuma diferença.'}</p>
    ${c.letras_estragadas ? `<p class="ap nota-c">${pl(c.letras_estragadas, 'letra guardada estava estragada e será buscada', 'letras guardadas estavam estragadas e serão buscadas')} de novo.</p>` : ''}
    ${c.capas_que_ja_faltavam ? `<p class="ap nota-c">${pl(c.capas_que_ja_faltavam, 'capa já não existia', 'capas já não existiam')} na Estante 2.</p>` : ''}
    ${c.de_fora.length ? `<h3 class="sub fica">O que ficou só na Estante 2</h3><ul class="linhas">${c.de_fora.map(f => `<li><b>${esc(f.nome)}</b> <span class="ap">${esc(f.motivo)}</span></li>`).join('')}</ul>` : ''}</section>`;
}

/* ---------- telas ---------- */
export const T = {};
// a versão nova: o que está acontecendo com ela, em uma linha
export const novaVersao = a => !a ? '' : a.agora === 'programa' ? `<p class="ap" role="status">Baixando a versão nova: ${a.parte}%. A Estante fecha, troca o programa e abre de novo.</p>`
  : (a.erro ? `<p class="erro" role="alert">${esc(a.erro)}</p>` : '') + (a.nova ? `<div class="fazer v-nova" role="status"><span>Saiu a versão ${esc(a.nova.versao)}.</span>${a.instalada ? '<button class="bt vaz" data-atualizar>Atualizar agora</button>' : '<span class="ap">Baixe o instalador na página da Estante no GitHub.</span>'}</div>` : '');

T.dados = async e => `<h1 class="pag">Os seus dados</h1>${versao(e.atualizacao)}${e.conferencia ? conferencia(e.conferencia) : '<p class="ap">Esta estante não veio da Estante 2.</p>'}
  <section class="sec"><h2 class="sub">Cópias de segurança</h2><p class="ler ap">Uma vez por dia a Estante guarda uma cópia dos dados, e ficam as dez últimas. As que você pedir ficam até você tirar. As capas e os capítulos baixados não entram.</p>
    <div class="fazer"><button class="bt vaz" data-guardar-copia>Guardar uma agora</button><button class="lk" data-pasta-copias>Abrir a pasta</button></div>${linhasDeCopia(await api('/api/copias'))}</section>
  ${aDois(e)}`;
// a passagem da Estante 2: enquanto ela estiver instalada, dá para trazer de novo ou tirar o programa dela
const aDois = e => {
  const o = e.atualizacao?.outra, pode = e.tem_antiga && e.atualizacao?.pode_trazer, trazer = t => pode ? `<button class="bt vaz" data-trazer>${t}</button>` : '';
  if (o?.tipo === '3') return `<section class="sec"><h2 class="sub">Há duas Estantes 3 neste computador</h2><p class="ler ap">A outra está em ${esc(o.lugar)}. As duas usam os mesmos dados, então uma basta: feche a Estante e tire “${esc(o.nome)}” em Configurações do Windows, Aplicativos.</p></section>`;
  if (o && o.trouxe) return `<section class="sec"><h2 class="sub">A Estante 2</h2><p class="ler ap">${o.usada_depois ? 'Você usou a Estante 2 depois de trazer os dados. Traga de novo antes de tirar o programa dela: o que você jogou e mudou na Estante 3 continua valendo.' : 'O programa dela ainda está neste computador, e os dados já estão aqui. Você pode tirar o programa: os dados da Estante 2 ficam guardados na pasta dela.'}</p>
    <div class="fazer">${o.usada_depois ? trazer('Trazer de novo') + '<button class="lk" data-tirar-a-2>Tirar mesmo assim</button>' : '<button class="bt vaz" data-tirar-a-2>Tirar o programa da Estante 2</button>' + (pode ? '<button class="lk" data-trazer>Trazer os dados de novo</button>' : '')}</div></section>`;
  return pode ? `<section class="sec"><h2 class="sub">Trazer da Estante 2</h2><p class="ler ap">Os dados da Estante 2 estão neste computador. O que você jogou e mudou na Estante 3 continua valendo, e os dados que estão aqui são guardados com a data antes da troca.</p>
    <div class="fazer">${trazer('Trazer os dados')}</div></section>` : '';
};

const versao = a => !a ? '' : `<section class="sec"><h2 class="sub">Versão</h2><p class="ap">Esta é a Estante ${esc(a.versao)}. ${a.ultima ? `Olhou se havia uma nova ${esc(faz(a.ultima))}.` : 'Ela olha uma vez por dia se há uma nova.'}</p>${novaVersao(a)}
    ${a.nova || a.agora ? '' : '<div class="fazer"><button class="bt vaz" data-ver-versao>Ver se há versão nova</button></div>'}</section>`;

// os valores chegam prontos para a página: quem chama passa pelo esc()
export const ficha = pares => `<dl class="ficha">${pares.filter(([, v]) => v || v === 0).map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
export const abertura = (o, volta, linha, fim = '') => `<div class="abertura obra" style="${tinta(o)}">${capa(o)}<a class="lk volta" href="#/${volta[0]}">${volta[1]}</a>
  <div><h1 class="capa-t">${esc(nome(o))}</h1><p class="ap">${linha}</p>${o.descricao ? `<p class="ler${o.descricao.length > 420 ? ' longo' : ''}">${esc(o.descricao)}</p>` : ''}${fim}</div></div>`;
