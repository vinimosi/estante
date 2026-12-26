// As contas (MangaUpdates e MyAnimeList): entrar, o que está combinado, as perguntas quando os dois lados discordam, e o que só está lá.
import {$, api, cap, dia, esc, n, pl, recado, semAcento} from '../base.js';
import {acervo, mini, rota} from '../obras.js';
import {T, vazio} from '../telas.js';

const v = {fora: [], perg: {}, manual: null, q: '', aceito: false};
const POR = 100, hora = t => new Date(t * 1000).toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'});
const endereco = chave => `/api/contas/${chave}`;
const post = (chave, fim, corpo = {}) => api(endereco(chave) + fim, {metodo: 'POST', corpo});

const entrarMU = c => `<form class="c-entrar" data-c-entrar="mu"><label for="c-u">Usuário</label><input id="c-u" name="usuario" autocomplete="username" required value="${esc(c.usuario || '')}"><label for="c-s">Senha</label><input id="c-s" name="senha" type="password" autocomplete="current-password" required>
  <p class="nota">A senha serve só para entrar e não fica guardada. O que fica é o acesso que o MangaUpdates devolve, protegido pelo Windows neste computador.</p><div class="fazer"><button class="bt">Entrar</button></div></form>`;
const volta = () => `http://127.0.0.1:${location.port}/volta/mal`;
const entrarMAL = c => `<p class="ler">Você entra no site do MyAnimeList, no navegador, e a Estante nunca vê a sua senha. Antes disso, ele pede que você registre a Estante como um aplicativo seu. É de graça e só precisa ser feito uma vez.</p>
  <ol class="c-passos"><li>Abra <a href="https://myanimelist.net/apiconfig" target="_blank" rel="noreferrer">a página de aplicativos do MyAnimeList</a> e crie um.</li><li>Em “App Type”, escolha “other”.</li><li>Em “App Redirect URL”, ponha exatamente <code>${volta()}</code> <button class="lk" data-c-copiar>Copiar</button></li><li>Salve, e cole aqui o “Client ID” que ele mostrar.</li></ol>
  <form class="c-entrar" data-c-entrar="mal"><label for="c-c">Client ID</label><input id="c-c" name="cliente" autocomplete="off" spellcheck="false" required value="${esc(c.cliente || '')}">
  <details class="c-priv"><summary>O que a Estante guarda e o que ela manda</summary>${v.privacidade.split(/\n\s*\n/).map(p => `<p>${esc(p)}</p>`).join('')}</details>
  <label class="f-se"><input type="checkbox" name="aceito"${v.aceito ? ' checked' : ''}> Li e concordo</label><div class="fazer"><button class="bt">Entrar pelo navegador</button></div></form>`;

function uma(c) {
  const entrar = c.chave === 'mu' ? entrarMU(c) : entrarMAL(c);
  if (!c.ligada) return `<section class="sec c-conta"><h2 class="sub">${c.nome}</h2><p class="ap">Não está ligada.</p>${c.chave === 'mal' ? '' : '<p class="ler">O capítulo onde você parou, a lista e a sua nota ficam iguais aqui e no site.</p>'}${entrar}</section>`;
  const estado = c.vencida ? '<p class="aviso" role="status">O acesso venceu. Entre de novo para continuar. O que você leu aqui está guardado e vai quando você entrar.</p>'
    : `<p class="ap" role="status">${c.fazendo ? 'Sincronizando…' : c.erro ? `<span class="erro">${esc(c.erro)}</span>` : c.ultima ? `Última vez ${dia(c.ultima) === dia(Date.now() / 1000) ? 'hoje' : 'em ' + dia(c.ultima)}, às ${hora(c.ultima)}` : 'Ligada'}${c.esperando ? `. ${pl(c.esperando, 'mudança espera', 'mudanças esperam')} para ir` : ''}</p>`;
  const li = (q, texto, acao) => q ? `<li><span>${texto}</span>${acao}</li>` : '';
  return `<section class="sec c-conta"><h2 class="sub">${c.nome}</h2><p>Conta de <b>${esc(c.usuario)}</b></p>${estado}${c.vencida ? entrar : ''}
    ${c.trazendo ? `<p class="ap" role="status">Trazendo obras: ${n(c.trazendo[0])} de ${n(c.trazendo[1])}</p>` : ''}
    <ul class="linhas c-linhas">
      ${li(c.perguntas, `<b>${pl(c.perguntas, 'diferença espera', 'diferenças esperam')} a sua decisão</b>`, `<a class="bt" href="#/perguntas/${c.chave}">Decidir</a>`)}
      <li><span>${pl(c.ligadas, 'obra ligada', 'obras ligadas')}, ${n(c.la)} na sua lista de lá</span></li>
      ${li(c.faltam, `${pl(c.faltam, 'obra daqui não está', 'obras daqui não estão')} na sua lista de lá`, `<button class="lk" data-c-por="${c.chave}" data-q="${c.faltam}">Pôr ${c.faltam > 1 ? 'todas' : 'ela'} lá</button>`)}
      ${li(c.fora, `${pl(c.fora, 'obra está só', 'obras estão só')} na lista de lá`, `<a class="lk" href="#/sola/${c.chave}">Ver</a>`)}
      ${li(c.repetidas.length, `${pl(c.repetidas.length, 'código está', 'códigos estão')} em mais de uma obra daqui. Elas ficam sem sincronizar até você juntar ou desligar uma`, '<a class="lk" href="#/repetidas">Ver as repetidas</a>')}
    </ul>
    ${c.recusadas.length ? `<details><summary>${pl(c.recusadas.length, 'obra que ele recusou', 'obras que ele recusou')}</summary><ul class="linhas">${c.recusadas.map(r => `<li><a href="#/serie/${encodeURIComponent(r.id)}">${esc(r.nome)}</a> <span class="ap">${esc(r.motivo || 'sem dizer o motivo')}</span></li>`).join('')}</ul></details>` : ''}
    <div class="fazer">${c.vencida ? '' : `<button class="bt vaz" data-c-ja="${c.chave}"${c.fazendo ? ' disabled' : ''}>Sincronizar agora</button>`}<button class="lk" data-c-sair="${c.chave}">Sair da conta</button></div></section>`;
}
T.contas = async () => {
  v.privacidade ??= await fetch('/tela/privacidade.txt').then(r => r.text());
  const l = await api('/api/contas');
  return `<a class="lk" href="#/leitura">Leitura</a><h1 class="pag">Contas</h1><p class="ler ap">O que você lê vai para a conta, e o que você lê em outro lugar vem para cá. Quando os dois lados discordam, a Estante pergunta e nunca escolhe sozinha.</p>${l.map(uma).join('')}
  <section class="sec"><h2 class="sub">Lista em arquivo</h2><p class="ap">Para levar a sua lista a outro lugar, ou trazer uma sem ligar conta nenhuma.</p><a class="lk" href="#/listas">Guardar ou trazer um arquivo</a></section>`;
};

/* ---------- as perguntas ---------- */
const TITULOS = {
  cap_la: s => `Você está mais adiante no ${s}`, cap_aqui: () => 'Você está mais adiante na Estante', cap_so_la: s => `Só o ${s} tem capítulos lidos`, cap_so_aqui: () => 'Só a Estante tem capítulos lidos',
  lista: () => 'As listas são diferentes', nota_so_la: s => `Só o ${s} tem a sua nota`, nota_so_aqui: () => 'Só a Estante tem a sua nota', nota_la: s => `A nota no ${s} é maior`, nota_aqui: () => 'A nota na Estante é maior', saiu: s => `Não estão mais na sua lista do ${s}`,
};
const diz = (campo, x) => campo === 'lista' ? x || 'sem lista' : campo === 'nota' ? (x ? `nota ${cap(x)}` : 'sem nota') : x ? `capítulo ${cap(x)}` : 'nada lido';
T.perguntas = async (e, chave) => {
  const [g, contas] = await Promise.all([api(endereco(chave) + '/perguntas'), api('/api/contas')]), nome = contas.find(c => c.chave === chave).nome;
  v.perg = g;
  const ks = Object.keys(TITULOS).filter(k => g[k]?.length);
  if (!ks.length) return vazio('Nada para decidir.', `A Estante e o ${nome} concordam em tudo.`, '<a class="lk" href="#/contas">Contas</a>');
  const botoes = (k, i, x) => k === 'saiu' ? `<button class="lk" data-c-resp="${k}:${i}:aqui">Pôr de novo lá</button><button class="lk" data-c-resp="${k}:${i}:la">Deixar fora</button>`
    : `<button class="lk" data-c-resp="${k}:${i}:aqui"><span class="so-leitor">Ficar com </span>Estante: ${esc(diz(x.campo, x.valores[0]))}</button><button class="lk" data-c-resp="${k}:${i}:la"><span class="so-leitor">Ficar com </span>${nome}: ${esc(diz(x.campo, x.valores[1]))}</button>`;
  return `<a class="lk" href="#/contas">Contas</a><h1 class="pag">O que fica valendo?</h1><p class="ler ap">Escolha um dos dois valores. Ele passa a valer aqui e no ${nome}. Dá para responder um grupo inteiro de uma vez.</p>
  ${ks.map(k => `<section class="sec"><div class="cab"><h2 class="sub">${TITULOS[k](nome)}</h2><span class="ap">${n(g[k].length)}</span></div>
    ${g[k].length > 1 ? `<div class="fazer c-todas"><button class="bt vaz" data-c-todas="${k}:aqui">${k === 'saiu' ? 'Pôr todas de novo' : 'Em todas, o da Estante'}</button><button class="bt vaz" data-c-todas="${k}:la">${k === 'saiu' ? 'Deixar todas fora' : `Em todas, o do ${nome}`}</button></div>` : ''}
    <ul class="c-perg">${g[k].slice(0, POR).map((x, i) => { const s = acervo.porId.get('serie' + x.serie); return `<li>${s ? mini(s) : '<span></span>'}<a href="#/serie/${encodeURIComponent(x.serie)}">${esc(x.nome)}</a><span class="fazer">${botoes(k, i, x)}</span></li>`; }).join('')}</ul>${g[k].length > POR ? `<p class="ap">Mostrando ${POR}. Os botões de cima valem para as ${n(g[k].length)}.</p>` : ''}</section>`).join('')}`;
};

/* ---------- o que só está lá ---------- */
const achadas = () => { const q = semAcento(v.q.trim()); return q.length < 2 ? '' : acervo.busca.filter(([x, t]) => x.t === 'serie' && t.includes(q)).slice(0, 6).map(([x]) => `<li>${mini(x)}<span>${esc(x.nome)}</span><button class="lk" data-c-par="${esc(x.id)}" data-cod="${v.manual}">É esta</button></li>`).join('') || '<li class="ap">Nenhuma obra da estante tem esse nome.</li>'; };
T.sola = async (e, chave) => {
  const [l, contas] = await Promise.all([api(endereco(chave) + '/fora'), api('/api/contas')]), c = contas.find(x => x.chave === chave);
  v.fora = l; v.chave = chave;
  if (!l.length) return vazio('Nada só lá.', `Tudo o que está na sua lista do ${c.nome} já está na estante.`, '<a class="lk" href="#/contas">Contas</a>');
  const ps = l.filter(x => x.parecidas.length), resto = l.filter(x => !x.parecidas.length), iguais = ps.filter(x => x.parecidas.length === 1);
  const linha = x => `<li><span><b>${esc(x.titulo)}</b><span class="nota">${esc([x.lista, x.cap && `capítulo ${cap(x.cap)}`, x.nota && `nota ${cap(x.nota)}`].filter(Boolean).join(' · '))}</span></span><span class="fazer">${x.parecidas.map(id => { const s = acervo.porId.get('serie' + id); return s ? `<button class="lk" data-c-par="${esc(id)}" data-cod="${x.codigo}">É ${esc(s.nome)}</button>` : ''; }).join('')}<button class="lk" data-c-manual="${x.codigo}" aria-expanded="${v.manual === x.codigo}">É outra daqui</button><button class="lk" data-c-trazer="${x.codigo}"${c.trazendo ? ' disabled' : ''}>Pôr na estante</button></span>
    ${v.manual === x.codigo ? `<span class="c-ache"><label class="nota" for="c-q">Qual obra da estante é esta?</label><input id="c-q" type="search" value="${esc(v.q)}" autocomplete="off"><ul class="linhas o-ache">${achadas()}</ul></span>` : ''}</li>`;
  const grupo = (t, x, acao) => x.length ? `<section class="sec"><div class="cab"><h2 class="sub">${t}</h2><span class="ap">${n(x.length)}</span></div>${acao}<ul class="c-fora">${x.slice(0, 200).map(linha).join('')}</ul>${x.length > 200 ? `<p class="ap">Mostrando 200 de ${n(x.length)}.</p>` : ''}</section>` : '';
  return `<a class="lk" href="#/contas">Contas</a><h1 class="pag">Só no ${c.nome}</h1>${c.trazendo ? `<p class="ap" role="status">Trazendo obras: ${n(c.trazendo[0])} de ${n(c.trazendo[1])}</p>` : ''}
    ${grupo('Têm o mesmo nome de uma obra daqui', ps, iguais.length > 1 ? `<div class="fazer c-todas"><button class="bt vaz" data-c-iguais>Ligar as ${n(iguais.length)} de nome igual</button></div>` : '')}
    ${grupo('Não estão na estante', resto, resto.length > 1 && !c.trazendo ? `<div class="fazer c-todas"><button class="bt vaz" data-c-trazer="todas">Pôr as ${n(resto.length)} na estante</button><span class="ap">Uma por vez, com um segundo entre elas.</span></div>` : '')}`;
};

/* ---------- na página da obra ---------- */
export const daObra = s => (s.contas || []).length ? `<h2 class="sub o-fontes">Contas</h2><ul class="linhas">${s.contas.map(c => `<li><b>${c.nome}</b> ${c.codigo ? `<span class="nota f-uma">${c.perguntas ? `<a href="#/perguntas/${c.chave}">Espera a sua decisão</a>` : c.la ? esc([c.la.lista, diz('cap', c.la.cap), c.la.nota && diz('nota', c.la.nota)].filter(Boolean).join(' · ')) : c.ligada ? 'Fora da sua lista de lá' : 'Ligada, sem conta'}</span><button class="lk" data-c-desligar="${c.chave}" data-serie="${esc(s.id)}">Desligar esta obra</button>`
  : `<span class="nota f-uma">Não ligada a uma obra de lá</span><button class="lk" data-c-achar="${esc(s.id)}" data-nome="${esc(s.nome)}">Achar no ${c.nome}</button><ul class="linhas c-achou"></ul>`}</li>`).join('')}</ul>` : '';

/* ---------- cliques e formulários ---------- */
export async function clique(b, redesenha) {
  const d = b.dataset;
  const faz = async f => { b.disabled = true; try { await f(); } catch (x) { recado(x.message); } finally { b.disabled = false; } };
  if (d.cJa) await faz(async () => { await post(d.cJa, '/sincronizar'); recado('Sincronizando.'); });
  else if (d.cSair) recado('Sair apaga o acesso deste computador. O que você leu continua aqui e lá.', ['Sair', async () => { await post(d.cSair, '/sair'); await redesenha(); }]);
  else if (d.cPor) recado(`${pl(+d.q, 'obra entra', 'obras entram')} na sua lista de lá, com o capítulo e a nota.`, ['Pôr', async () => { await post(d.cPor, '/por'); recado('A Estante está pondo as obras na sua lista.'); }]);
  else if ('cCopiar' in d) await faz(async () => { await navigator.clipboard.writeText(volta()); recado('Endereço copiado.'); });
  else if (d.cResp) {
    const [k, i, fica] = d.cResp.split(':'), x = v.perg[k][+i];
    await faz(async () => { const r = await post(location.hash.split('/')[2], '/responder', {respostas: [{...x, fica}]}); if (!r.valeram) recado('O valor mudou enquanto você decidia. Veja de novo.'); await redesenha(); });
  } else if (d.cTodas) {
    const [k, fica] = d.cTodas.split(':'), l = v.perg[k], chave = location.hash.split('/')[2];
    recado(`${b.textContent}: ${pl(l.length, 'obra', 'obras')}.`, ['Confirmar', async () => { const r = await post(chave, '/responder', {respostas: l.map(x => ({...x, fica}))}); recado(`${pl(r.valeram, 'resposta guardada', 'respostas guardadas')}.`); await redesenha(); }]);
  } else if (d.cPar) await faz(async () => { await post(v.chave, '/ligar', {pares: [[d.cPar, +d.cod]]}); v.manual = null; recado('Obra ligada.'); await redesenha(); });
  else if ('cIguais' in d) await faz(async () => {
    const pares = v.fora.filter(x => x.parecidas.length === 1).map(x => [x.parecidas[0], x.codigo]);
    b.textContent = 'Ligando…';
    let q = 0, falhou = '', seguidas = 0;
    for (const p of pares) try { await post(v.chave, '/ligar', {pares: [p]}); q++; seguidas = 0; } catch (x) { falhou = x.message; if (++seguidas > 2) break; }
    recado(`${pl(q, 'obra ligada', 'obras ligadas')}.${falhou ? ` ${pares.length - q} não: ${falhou}` : ''}`);
    await redesenha();
  });
  else if (d.cManual) { v.manual = v.manual === +d.cManual ? null : +d.cManual; v.q = ''; await redesenha(v.manual ? '#c-q' : null); }
  else if (d.cTrazer) await faz(async () => { await post(v.chave, '/trazer', {codigos: d.cTrazer === 'todas' ? v.fora.filter(x => !x.parecidas.length).map(x => x.codigo) : [+d.cTrazer]}); recado('Pondo na estante.'); });
  else if (d.cDesligar) recado('A obra deixa de sincronizar. Nada muda na sua lista de lá.', ['Desligar', async () => { await post(d.cDesligar, '/desligar', {serie: d.serie}); await redesenha(); }]);
  else if (d.cAchar) await faz(async () => {
    const l = await api('/api/contas/mal/procurar?texto=' + encodeURIComponent(d.nome));
    $('.c-achou').innerHTML = l.map(x => `<li><span>${esc(x.titulo)} <span class="ap">${esc([x.tipo, x.ano].filter(Boolean).join(', '))}</span></span> <button class="lk" data-c-esta="${x.codigo}" data-serie="${esc(d.cAchar)}">É esta</button></li>`).join('') || '<li class="ap">Nada com esse nome.</li>';
  });
  else if (d.cEsta) await faz(async () => { await post('mal', '/ligar', {pares: [[d.serie, +d.cEsta]]}); recado('Obra ligada.'); await redesenha(); });
  else return false;
  return true;
}
document.addEventListener('submit', async e => {
  const chave = e.target.dataset.cEntrar;
  if (!chave) return;
  e.preventDefault();
  const f = e.target, b = $('.bt', f), t = b.textContent, corpo = chave === 'mu' ? {usuario: f.usuario.value, senha: f.senha.value} : {cliente: f.cliente.value, aceito: f.aceito.checked};
  b.disabled = true; b.textContent = 'Entrando…';
  try {
    await post(chave, '/entrar', corpo);
    if (chave === 'mu') { f.senha.value = ''; document.activeElement?.blur(); document.dispatchEvent(new CustomEvent('redesenhar')); }
    else recado('Termine de entrar na página que abriu no navegador.');
  } catch (x) { recado(x.message); } finally { b.disabled = false; b.textContent = t; }
});
document.addEventListener('change', e => { if (e.target.name === 'aceito') v.aceito = e.target.checked; });
document.addEventListener('input', e => { if (e.target.id === 'c-q') { v.q = e.target.value; $('.c-ache .o-ache').innerHTML = achadas(); } });
