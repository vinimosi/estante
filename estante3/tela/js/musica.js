// Música: a sala com a letra acompanhada, o rodapé com o verso de agora e o que já tocou.
import {$, $$, api, cap, dia, diaDe, esc, faz, n, pl, recado, tempo} from './base.js';
import {T, ficha} from './telas.js';

let tudo = {}, em = 0, segue = true, verso = null;  // em: quando a posição chegou, no relógio da página
const hora = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const mandar = (resto, corpo, metodo = 'POST') => api('/api/musica' + resto, {metodo, corpo});
const minha = () => ({chave: tudo.faixa?.chave});
const agora = () => { const f = tudo.faixa; if (!f) return 0; const p = f.posicao + (f.tocando ? (performance.now() - em) / 1000 * f.ritmo : 0); return f.duracao ? Math.min(p, f.duracao) : p; };
const linhas = () => tudo.faixa?.tipo === 'musica' && tudo.letra?.linhas || null;
const versoAgora = () => { const l = linhas(), p = agora() - (tudo.atraso || 0); return l ? l.findLastIndex(([t]) => t <= p) : -1; };

/* ---------- o que chega do programa ---------- */
const retrato = () => JSON.stringify([tudo.faixa && {...tudo.faixa, posicao: 0, tocando: 0, ritmo: 0}, tudo.letra, tudo.atraso, tudo.disco, tudo.artista, tudo.ligado, tudo.internet, tudo.motivo]);
let vez = 0;
/** Lê tudo de novo. Diz se a sala precisa ser refeita. */
export async function ler() {
  const antes = retrato(), eu = ++vez, outra = tudo.faixa?.chave;
  let t;
  try { t = await api('/api/musica'); } catch (x) { console.warn(x); return false; }
  if (eu !== vez) return false;
  tudo = t;
  em = performance.now();
  if (outra !== tudo.faixa?.chave) segue = true;
  rodape();
  return antes !== retrato();
}
/** A faixa mudou, pausou ou pulou. Pausar e pular não refazem a sala. */
export async function chegou(f) {
  const antes = tudo.faixa, igual = f && antes && ['chave', 'tipo', 'duracao', 'escolhida'].every(k => f[k] === antes[k]) && !!f.capa === !!antes.capa && f.fontes.length === antes.fontes.length;
  if (!igual) return ler();
  Object.assign(antes, f);
  em = performance.now();
  $$('.ctl').forEach(botoes);
  tique();
  return false;
}

/* ---------- botões, rodapé e o tempo correndo ---------- */
const ICONE = {anterior: 'M3 3h2v12H3zM15 3v12L6 9z', tocar: 'M4 2.5v13L15 9z', pausar: 'M4 3h3.5v12H4zM10.5 3H14v12h-3.5z', proximo: 'M13 3h2v12h-2zM3 3v12l9-6z'};
const NOME = {anterior: 'Música anterior', tocar: 'Tocar', pausar: 'Pausar', proximo: 'Próxima música'};
const controles = () => `<div class="ctl">${['anterior', 'meio', 'proximo'].map(k => `<button data-ctl="${k}"><svg viewBox="0 0 18 18" aria-hidden="true"><path d=""/></svg></button>`).join('')}</div>`;
function botoes(c) {  // só os atributos: o foco de quem usa o teclado não sai do lugar
  const f = tudo.faixa;
  if (f) for (const b of $$('button', c)) {
    const k = b.dataset.ctl === 'meio' ? (f.tocando ? 'pausar' : 'tocar') : b.dataset.ctl;
    b.dataset.acao = k;
    b.setAttribute('aria-label', NOME[k]);
    b.setAttribute('aria-disabled', !f.botoes[k]);
    $('path', b).setAttribute('d', ICONE[k]);
  }
}
let naSala = false;
function rodape() {
  const f = tudo.faixa, pe = $('.pe-pag');
  pe.hidden = naSala || !f || !['musica', 'anuncio', 'radio'].includes(f.tipo);
  if (pe.hidden) { pe.innerHTML = ''; return; }
  const marca = f.chave + f.tipo;
  if (pe.dataset.de !== marca || !pe.innerHTML) {
    pe.dataset.de = marca;
    pe.innerHTML = `<span class="q" aria-hidden="true"></span><a class="f" href="#/musica">${f.tipo === 'anuncio' ? 'Propaganda' : `${esc(f.titulo)} <span>${esc(f.artista)}</span>`}</a><span class="v"></span>${controles()}`;
  }
  botoes($('.ctl', pe));
  tique();
}
function tique() {
  const f = tudo.faixa;
  if (!f) return;
  const p = agora(), i = versoAgora(), l = linhas(), parte = (f.duracao ? p / f.duracao * 100 : 0) + '%', pe = $('.pe-pag');
  if (!pe.hidden) {
    $('.q', pe).style.width = parte;
    const t = i >= 0 ? l[i][1] : '';
    if ($('.v', pe).textContent !== t) $('.v', pe).textContent = t;
  }
  const sala = $('.sala');
  if (!sala) { verso = null; return; }
  if ($('.prog i', sala)) { $('.prog i', sala).style.width = parte; $('#t-agora').textContent = hora(p); }
  const c = $('.letra', sala);
  if (!c || !l) return;
  $('[data-volta]', sala).hidden = segue;
  if (verso === i) return;
  verso = i;
  $$('[data-verso]', c).forEach((b, k) => { b.classList.toggle('ja', k === i); k === i ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current'); if (b.tagName === 'BUTTON') b.tabIndex = k === Math.max(0, i) ? 0 : -1; });
  const b = $('.ja', c);
  if (b && segue && !c.contains($(':focus-visible'))) c.scrollTo({top: b.offsetTop - c.clientHeight / 2 + b.offsetHeight / 2, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
}
setInterval(() => { if (tudo.faixa?.tocando && !document.hidden) tique(); }, 200);
document.addEventListener('visibilitychange', () => { if (!document.hidden) tique(); });
/** A casca acabou de pôr uma tela no lugar. */
export function pintou(r) {
  naSala = r === 'musica' && !!$('.sala');
  verso = null;
  $$('.sala .ctl').forEach(botoes);
  rodape();
  tique();
}
const solta = e => { const c = e.target.closest?.('.letra'); if (c && linhas() && c.scrollHeight > c.clientHeight) { segue = false; tique(); } };
document.addEventListener('wheel', solta, {passive: true});
document.addEventListener('touchmove', solta, {passive: true});
document.addEventListener('keydown', e => {  // na letra, as setas andam pelos versos
  const b = e.target.closest?.('button[data-verso]'), d = {ArrowDown: 1, ArrowUp: -1}[e.key];
  if (!b || !d) return;
  e.preventDefault();
  const o = $(`[data-verso="${+b.dataset.verso + d}"]`);
  if (o) { b.tabIndex = -1; o.tabIndex = 0; o.focus(); }
});

/* ---------- a tela ---------- */
const SEM = {
  nao_achou: ['Esta música não tem letra aqui', 'A Estante procurou no LRCLIB e não achou. Pode ser que ninguém tenha enviado ainda.'],
  instrumental: ['Música instrumental', 'O LRCLIB diz que esta gravação não tem voz.'],
  erro: ['A letra não chegou', 'O LRCLIB não respondeu. A Estante tenta de novo daqui a pouco.'],
  sem_internet: ['A letra não foi procurada', 'A procura na internet está desligada, no fim desta página.'],
  comprida: ['Várias músicas num vídeo só', 'A letra é procurada uma música por vez. Num disco inteiro ou num set, a Estante não procura.'],
  procurando: ['Procurando a letra…', '']};
function letra() {
  const f = tudo.faixa;
  if (f.tipo === 'radio') return `<div class="sem-letra"><p class="tit">Rádio ao vivo</p><p class="ler">A Estante mostra o que está no ar, mas não sabe onde cada música começa. Isto não entra no histórico.</p></div><div class="acerta"><button class="lk" data-e-musica="false">Isto não é música</button></div>`;
  const l = tudo.letra || {}, outra = '<button class="lk" data-outra-letra>Escolher outra letra</button>';
  const genius = '<button class="lk" data-genius>Ver no Genius</button>';
  if (l.estado !== 'achou') {
    const [t, x] = SEM[l.estado] || SEM.procurando;
    return `<div class="sem-letra" role="status"><p class="tit">${t}</p>${x ? `<p class="ler">${x}</p>` : ''}</div>${l.estado === 'procurando' ? '' : `<div class="acerta">${l.estado === 'sem_internet' ? '' : `<button class="lk" data-letra-de-novo>Procurar de novo</button>${outra}`}${genius}</div>`}`;
  }
  if (!l.linhas) return `<div class="letra solta" tabindex="0" role="group" aria-label="Letra">${l.texto.split('\n').map(v => `<p>${esc(v) || '&nbsp;'}</p>`).join('')}</div>
    <div class="acerta"><span class="nota ob2">${l.outra_gravacao ? 'Esta letra é de outra gravação, por isso não acompanha a música.' : l.guardada ? 'Letra que veio da Estante 2, sem o tempo dos versos.' : 'O LRCLIB só tem esta letra sem o tempo dos versos.'}</span>${tudo.internet ? outra : ''}${genius}</div>`;
  const tag = f.botoes.posicao ? 'button' : 'p', a = tudo.atraso || 0;
  return `<div class="letra" role="group" aria-label="Letra">${l.linhas.map(([, v], i) => `<${tag} data-verso="${i}"${v ? '' : ' aria-label="Pausa"'}>${esc(v) || '…'}</${tag}>`).join('')}</div>
    <div class="acerta"><span class="nota ob2" role="status">${a ? `Letra ${cap(Math.abs(a))} s mais ${a > 0 ? 'tarde' : 'cedo'}` : 'No tempo da música'}</span><button class="lk" data-acerta="-0.5">Letra mais cedo</button><button class="lk" data-acerta="0.5">Letra mais tarde</button>${outra}<button class="lk" data-volta hidden>Voltar à linha atual</button></div>`;
}
function sala() {
  const f = tudo.faixa, c = f.capa, d = tudo.disco || {}, anuncio = f.tipo === 'anuncio';
  const cor = c && !anuncio ? `--h:${c.matiz ?? 80};--c:${c.forca ?? .01}` : '--h:80;--c:.01';
  const onde = f.fontes.length ? `<div class="fontes" role="group" aria-label="O que mostrar">${f.fontes.map(x => `<button class="lk" data-fonte="${esc(x.app)}" aria-pressed="${x.app === f.app}" title="${esc(x.titulo)}">${esc(x.fonte)}</button>`).join('')}</div>` : `<p class="nota ob2">${esc(f.fonte)}</p>`;
  if (anuncio) return `<section class="sala obra" style="${cor}"><div class="disco"><div class="fx"><h1 class="pag">Propaganda</h1><p class="ob2">A música volta depois dela. Isto não entra no histórico.</p>${controles()}${onde}</div></div><div></div></section>`;
  return `<section class="sala obra" style="${cor}"><div class="disco">${c ? `<img src="${c.src}" alt="${d.disco ? 'Capa de ' + esc(d.disco) : ''}" width="${c.largura}" height="${c.altura}">` : ''}
    <div class="fx"><h1 class="pag">${esc(f.titulo)}</h1><p class="quem">${esc(f.artista)}</p>${d.disco ? `<p class="ob2">${esc(d.disco)}${d.ano ? ', ' + d.ano : ''}</p>` : ''}
    ${f.tipo === 'radio' ? '' : `<span class="prog" aria-hidden="true"><i></i></span><div class="tempos num"><span id="t-agora"></span><span>${f.duracao ? hora(f.duracao) : ''}</span></div>`}${controles()}${onde}</div></div><div class="lado-letra">${letra()}</div></section>`;
}
const pais = c => { try { return c && c.length === 2 ? new Intl.DisplayNames('pt-BR', {type: 'region'}).of(c) : ''; } catch { return ''; } };
function sobre() {
  const f = tudo.faixa, d = tudo.disco || {}, a = tudo.artista, v = tudo.vezes;
  if (f?.tipo !== 'musica') return '';
  const lugar = [a?.lugar, pais(a?.pais)].filter((x, i, l) => x && l.indexOf(x) === i).join(', ');
  const anos = a?.tipo && a.tipo !== 'pessoa' && a.de ? (a.ate ? `${a.de} a ${a.ate}` : `desde ${a.de}`) : '';
  return `${d.disco ? `<h2 class="sub">Sobre o disco</h2>${ficha([['Nome', esc(d.disco)], ['Tipo', esc(d.tipo)], ['Ano', d.ano]])}` : ''}
    <h2 class="sub">${esc(a?.nome || f.artista)}</h2>${ficha([['O que é', a?.tipo && a.tipo !== 'pessoa' ? esc(a.tipo) : ''], ['De', esc(lugar)], ['Tempo', anos], ['Com você', v?.artista ? `${pl(v.artista, 'música tocada', 'músicas tocadas')}, a primeira ${faz(v.desde)}` : 'primeira vez'], ['Esta música', v?.musica ? pl(v.musica, 'vez', 'vezes') : '']])}
    ${a ? `<div class="links">${Object.keys(a.links).map(k => `<button class="lk" data-pagina="${esc(k)}">${esc(k)}</button>`).join('')}</div><p class="nota">Disco e artista: MusicBrainz.</p>` : ''}
    <button class="lk" data-e-musica="false">Isto não é música</button>${f.programa ? ` <button class="lk" data-e-musica="nao-programa">O ${esc(f.fonte)} não é só de música</button>` : ''}`;
}
export const agoraToca = () => tudo.faixa?.tipo === 'musica' ? tudo.faixa : null;
const chave = (k, on, t, x) => `<div class="linha-liga"><span><b>${t}</b><br><span class="nota">${x}</span></span><button class="liga" role="switch" aria-checked="${on}" aria-label="${t}" data-mu-liga="${k}"><span>${on ? 'Ligado' : 'Desligado'}</span></button></div>`;

export const chaves = m => chave('ligado', m.ligado, 'Acompanhar o que toca', 'A Estante lê o painel de mídia do Windows. Nenhuma conta é usada.') + chave('internet', m.internet, 'Procurar letra e disco', 'Envia o nome da música, do artista e do disco ao LRCLIB e ao MusicBrainz.');

T.musica = async () => {
  const h = await api('/api/musica/historico'), f = tudo.faixa, dias = {}, s = h.semana;
  h.tocou.forEach(x => (dias[diaDe(x.em)] ??= []).push(x));
  const video = f && ['video', 'duvida'].includes(f.tipo);
  const topo = f && !video ? sala() : `<div class="sem-sala"><h1 class="pag">Música</h1>${!tudo.ligado ? '<p class="ler ap">A Estante não está acompanhando o que toca. Dá para ligar no fim desta página.</p>'
    : tudo.motivo ? `<p class="erro">${esc(tudo.motivo)}</p>`
    : video ? `<p class="ler ap">${f.tipo === 'duvida' ? 'Tocando agora' : 'Um vídeo está tocando'} no ${esc(f.fonte)}: <b>${esc(f.titulo)}</b>${f.artista ? ', de ' + esc(f.artista) : ''}. ${f.tipo === 'duvida' ? 'A Estante ainda está vendo se é música.' : 'Vídeos comuns não entram no histórico.'}</p><button class="bt vaz" data-e-musica="true">Isto é música</button>${f.programa === false ? ` <button class="lk" data-e-musica="programa">O ${esc(f.fonte)} é um programa de música</button>` : ''}`
    : '<p class="ler ap">Nada tocando agora. O que você puser no Spotify, no YouTube ou em outro programa de música aparece aqui, com a letra.</p>'}</div>`;
  return `${topo}<div class="programa"><section><h2 class="sub">O que tocou</h2>${h.tocou.length ? Object.entries(dias).map(([d, l]) => `<h3 class="nota">${dia(new Date(d + 'T12:00') / 1000)}</h3><ul>${l.map(x => `<li class="toca"><span class="num ap">${new Date(x.em * 1000).toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'})}</span><b>${esc(x.titulo)}</b><span class="ap">${esc(x.artista)}</span><button class="lk" data-tirar-toca="${x.id}" aria-label="Tirar ${esc(x.titulo)} do histórico">Tirar</button></li>`).join('')}</ul>`).join('')
    : '<p class="ap">Nada ainda. Uma música entra aqui depois de tocar por 30 segundos, ou quase inteira, se for mais curta.</p>'}${h.total > h.tocou.length ? `<p class="ap nota-c">As últimas ${n(h.tocou.length)} de ${n(h.total)}. As outras estão no <a href="#/arquivo">Arquivo</a>, dia por dia.</p>` : ''}</section>
    <aside>${sobre()}${s.vezes ? `<h2 class="sub">Nos últimos 7 dias</h2>${ficha([['Tocou', pl(s.vezes, 'música', 'músicas')], ['Tempo', tempo(s.segundos)], ['Mais ouvidos', s.artistas.map(([a, q]) => `${esc(a)} <span class="ap">${q}</span>`).join('<br>')]])}` : ''}</aside></div>
    <section class="programa ajustes-mu"><div><h2 class="sub">Ajustes</h2>${chaves(tudo)}</div></section>`;
};

/* ---------- escolher outra letra ---------- */
async function outraLetra(busca = '') {
  const f = tudo.faixa, folha = $('#folha'), de = {...minha()};
  if (!f) return;
  const corpo = r => `<div class="cab-f"><h2 class="tit" id="folha-t">Escolher outra letra</h2><button class="lk" data-fechar-letra>Fechar</button></div>
    <form class="busca-c"><label>Música e artista<input name="q" value="${esc(busca || `${f.artista} ${f.titulo}`)}" autocomplete="off"></label><button class="bt">Procurar</button></form><div class="achadas" aria-live="polite">${r}</div>`;
  folha.innerHTML = corpo('<p class="ap">Procurando…</p>');
  if (!folha.open) folha.showModal();
  const form = $('form', folha);
  form.onsubmit = e => { e.preventDefault(); outraLetra(form.q.value.trim()); };
  let r;
  try {
    const l = await api('/api/musica/letra/opcoes?' + new URLSearchParams({chave: de.chave, busca}));
    r = l.length ? `<ul class="linhas">${l.map(x => `<li class="fonte"><span><b>${esc(x.nome)}</b> <span class="ap">${esc(x.artista)}</span><br><span class="nota">${[x.album && esc(x.album), x.duracao && hora(x.duracao), x.instrumental ? 'instrumental' : x.tempo ? 'com o tempo dos versos' : 'sem o tempo dos versos'].filter(Boolean).join(', ')}</span></span><button class="lk" data-usar-letra="${x.id}" data-de="${esc(de.chave)}" aria-label="Usar a letra de ${esc(x.nome)}, ${esc(x.artista)}">Usar</button></li>`).join('')}</ul><p class="nota">A sua música tem ${hora(f.duracao)}. Uma letra de duração parecida acompanha melhor.</p>`
      : '<p class="ap">O LRCLIB não tem nada com essas palavras.</p>';
  } catch (x) { r = `<p class="erro">${esc(x.message)}</p>`; }
  if (folha.open && $('.achadas', folha) && form.isConnected) $('.achadas', folha).innerHTML = r;
}

/* ---------- cliques ---------- */
export async function clique(b, redesenha) {
  const d = b.dataset, relê = async s => { await ler(); await redesenha(s); };
  const faz = async f => { try { await f(); } catch (x) { recado(x.message); } };
  if ('ctl' in d) {
    if (b.getAttribute('aria-disabled') === 'true') recado(`${tudo.faixa.fonte} não deixa usar este botão agora.`);
    else await faz(() => mandar('/controle', {acao: d.acao}));
  } else if (d.verso && b.tagName === 'BUTTON') await faz(async () => {
    const t = Math.max(0, linhas()[d.verso][0] + (tudo.atraso || 0) + .05);
    await mandar('/controle', {acao: 'posicao', segundos: t});
    tudo.faixa.posicao = t; em = performance.now(); segue = true; verso = null; tique();
  });
  else if (d.acerta) await faz(async () => {
    const a = Math.max(-60, Math.min(60, (tudo.atraso || 0) + +d.acerta));
    await mandar('/atraso', {...minha(), atraso: a});
    await relê(`[data-acerta="${d.acerta}"]`);
  });
  else if ('volta' in d) { segue = true; verso = null; $('main').focus({preventScroll: true}); tique(); }
  else if ('letraDeNovo' in d) await faz(async () => { await mandar('/letra/de-novo', minha()); recado('Procurando a letra de novo.'); });
  else if ('outraLetra' in d) await outraLetra();
  else if ('fecharLetra' in d) $('#folha').close();
  else if (d.usarLetra) await faz(async () => { await mandar('/letra', {chave: d.de, id: +d.usarLetra}); $('#folha').close(); segue = true; await relê('[data-outra-letra]'); recado('Pronto. Esta música vai usar essa letra.'); });
  else if ('genius' in d) await faz(() => mandar('/genius', minha()));
  else if (d.pagina) await faz(() => mandar('/pagina', {nome: d.pagina}));
  else if ('fonte' in d && b.closest('.fontes')) await faz(async () => { await mandar('/fonte', {app: d.fonte}); await relê(`[data-fonte="${CSS.escape(d.fonte)}"]`); });
  else if (d.eMusica) await faz(async () => {
    const todo = d.eMusica.endsWith('programa'), quem = todo ? tudo.faixa?.fonte : tudo.faixa?.artista || 'esse canal', de = {...minha(), programa: todo}, sim = d.eMusica === 'nao-programa' ? null : d.eMusica !== 'false';
    await mandar('/e-musica', {...de, sim});
    await relê('main');
    recado(sim ? `Certo. O que vier de ${quem} conta como música.` : `Certo. O que vier de ${quem} não conta mais como música.`, ['Desfazer', async () => { await mandar('/e-musica', {...de, sim: d.eMusica === 'nao-programa' ? true : null}); await relê('main'); }]);
  });
  else if (d.tirarToca) await faz(async () => {
    await mandar(`/historico/${d.tirarToca}/tirar`);
    await redesenha('main');
    recado('Tirada do histórico.', ['Desfazer', async () => { await mandar(`/historico/${d.tirarToca}/devolver`); await redesenha('main'); }]);
  });
  else if (d.muLiga) await faz(async () => { await mandar('/ajustes', {[d.muLiga]: b.getAttribute('aria-checked') !== 'true'}, 'PUT'); await relê(`[data-mu-liga="${d.muLiga}"]`); });
  else return false;
  return true;
}
