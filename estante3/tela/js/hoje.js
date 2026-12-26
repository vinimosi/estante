// Hoje e o Arquivo: a edição do dia, que fala do que está parado, e as de antes, um mês por vez.
import {api, cap, dia, diaDe, esc, faz, n, pl, tempo} from './base.js';
import {acervo, capa, falta, jogar, lombada, mini, nome, rota} from './obras.js';
import {T, novaVersao, vazio} from './telas.js';
import * as Musica from './musica.js';

const PARADAS = ['Terminado', 'Larguei', 'Pausado'];
const nesta = (d, op) => new Date(d + 'T12:00').toLocaleDateString('pt-BR', op);

/* ---------- a manchete ---------- */
function manchete(s, d) {
  const p = d.aqui || d.site, k = p?.numero ?? null, f = falta(s), lido = Math.floor(s.lido || 0);
  if (d.aqui?.metade || d.site?.metade) return `Você parou no meio do&nbsp;<span class="mt">${k == null ? esc(p.rotulo) : cap(k)}</span>.`;
  if (s.lido == null) return `Falta começar o&nbsp;<span class="mt">${cap(k ?? 1)}</span>.`;
  return `Você parou no&nbsp;${cap(s.lido)}. ${f > 1 ? `Já saíram <span class="mt">mais ${n(f)}</span>.` : f ? `O&nbsp;<span class="mt">${cap(k ?? lido + 1)}</span> já&nbsp;saiu.` : 'Está em dia.'}`;
}
function ler(d) {
  const p = d.aqui || d.site;
  if (!p) return '';
  const q = p.numero == null ? esc(p.rotulo) : `o ${cap(p.numero)}`, verbo = p.metade ? 'Continuar' : 'Ler';
  return d.aqui ? `<a class="bt" href="#/ler/${p.id}">${verbo} ${q}</a>` : `<button class="bt" data-o-abrir="${p.of}"${p.ed ? ` data-ed="${p.ed}"` : ''}>${verbo} ${q}</button><span class="ap">Abre no ${esc(p.nome)}.</span>`;
}

const doJogo = (j, grande) => {
  const aberto = acervo.abertos.has(j.id), diz = `${esc(nome(j))} ${aberto ? 'está aberto agora' : `está parado ${faz(j.jogado_em)}`}`, quanto = j.segundos ? `<p class="${grande ? 'meio' : 'ap'}">Você jogou ${tempo(j.segundos)} até agora.</p>` : '';
  if (grande) return `<section class="princ" aria-label="Para continuar"><a href="${rota(j)}" aria-label="${esc(nome(j))}">${capa(j)}</a><div><h2 class="capa-t">${diz}.</h2>${quanto}${j.descricao ? `<p class="ler ap corta">${esc(j.descricao)}</p>` : ''}<div class="fazer">${jogar(j)}<a class="lk" href="${rota(j)}">Ver o jogo</a></div></div></section>`;
  const emPe = j.largura && j.largura / j.altura < 1.05;
  return `<div class="h-jogo">${emPe ? `<img class="h-recorte" src="/capas/${encodeURIComponent(j.capa)}" alt="" loading="lazy">` : ''}<h2 class="sub">${diz}</h2>${quanto}<div class="fazer">${jogar(j, 'bt vaz')}<a class="lk" href="${rota(j)}">Ver o jogo</a></div></div>`;
};
function daMusica() {
  const f = Musica.agoraToca();
  return f ? `<div class="duas h-mus">${f.capa ? `<a href="#/musica" class="capa" style="--pp:1" aria-label="Abrir a música"><img src="${f.capa.src}" alt=""></a>` : '<span></span>'}<div><p class="sub"><a href="#/musica">${esc(f.titulo)}</a></p><p class="ap">${esc(f.artista)}${f.artista ? ', ' : ''}${f.tocando ? 'tocando agora' : 'em pausa'}</p></div></div>` : '';
}

T.hoje = async e => {
  const {jogos, series, abertos} = acervo, hoje = nesta(diaDe(Date.now() / 1000), {weekday: 'long', day: 'numeric', month: 'long'}).replace(/^./, c => c.toUpperCase());
  const jogados = jogos.filter(x => x.jogado_em).sort((a, b) => b.jogado_em - a.jogado_em), lidas = series.filter(x => x.lido_em).sort((a, b) => b.lido_em - a.lido_em);
  const j = jogos.find(x => abertos.has(x.id)) || jogados.find(x => !x.fora_desde && !['zerei', 'larguei'].includes(x.situacao));
  const segue = lidas.filter(x => !PARADAS.includes(x.lista)), s = segue.find(falta) || segue[0];
  const d = await api('/api/hoje' + (s ? '?serie=' + encodeURIComponent(s.id) : ''));
  const chegou = segue.filter(x => falta(x) && x !== s && x.lido > 0).sort((a, b) => (b.novo_desde || 0) - (a.novo_desde || 0));
  const mao = [...jogados.map(x => [x, x.jogado_em]), ...lidas.map(x => [x, x.lido_em])].sort((a, b) => b[1] - a[1]).filter(([x]) => x !== s && x !== j).slice(0, 18).map(([x]) => x);
  const nunca = jogos.filter(x => !x.jogado_em && !x.fora_desde && x.descricao), ach = nunca[new Date().getDate() % nunca.length], mus = daMusica();
  const lado = [s && j ? doJogo(j) : '', mus].filter(Boolean).join('');
  const abre = s ? `<div class="princ"><a href="${rota(s)}" aria-label="${esc(s.nome)}">${capa(s)}</a><div><p class="sub h-nome">${esc(s.nome)}</p><h2 class="capa-t">${manchete(s, d)}</h2><div class="fazer">${ler(d)}<a class="lk" href="${rota(s)}">Ver a obra</a></div></div></div>` : j ? doJogo(j, true)
    : `<div class="branco"><h2 class="capa-t">${jogos.length || series.length ? `${pl(jogos.length, 'jogo', 'jogos')} e ${pl(series.length, 'obra', 'obras')} na sua estante.` : 'Sua estante ainda está em branco.'}</h2><p class="ler ap">O que você jogar, ler e ouvir aparece aqui.</p><div class="fazer">${jogos.length || series.length ? '<a class="bt" href="#/jogos">Escolher um jogo</a><a class="lk" href="#/leitura">Escolher uma obra</a>' : '<a class="bt" href="#/comeco">Preparar a estante</a>'}</div></div>`;
  const linha = x => { const l = [x.jogou.length && `jogou ${x.jogou.slice(0, 2).map(y => esc(nome({...y, t: 'jogo'}))).join(' e ')}${x.jogou.length > 2 ? ` e mais ${x.jogou.length - 2}` : ''}`, x.leu && `leu ${pl(x.leu, 'capítulo', 'capítulos')}`, x.ouviu && `ouviu ${pl(x.ouviu, 'música', 'músicas')}`].filter(Boolean); return `<li><a class="ap" href="#/arquivo/${x.dia}">${nesta(x.dia, {day: 'numeric', month: 'short'}).replace('.', '')}</a><span>${l.join(', ')}</span></li>`; };
  return `<h1 class="tit data">${hoje}</h1>${novaVersao(e.atualizacao)}${e.boas_vindas ? '<p class="h-prepara">A sua estante ainda está sendo preparada. <a href="#/comeco">Continuar</a></p>' : ''}
  <section class="h-abre${lado ? '' : ' so'}" aria-label="Para continuar">${abre}${lado ? `<div class="h-lado">${lado}</div>` : ''}</section>
  ${chegou.length ? `<section class="sec"><div class="cab"><h2 class="sub">Saiu capítulo</h2><span class="ap">${pl(chegou.length, 'outra obra', 'outras obras')} com algo novo</span><a class="lk" href="#/leitura/novos">Ver todas</a></div><div class="indice">${chegou.slice(0, 15).map(x => `<a href="${rota(x)}"><span class="n">${esc(x.nome)}</span><span class="q num"><span class="ap">do ${cap(x.lido)}</span> <span class="mt">+${n(falta(x))}</span></span></a>`).join('')}</div></section>` : ''}
  ${mao.length ? `<section class="sec"><div class="cab"><h2 class="sub">Na sua mão</h2><span class="ap">o que você abriu por último</span></div><div class="prat">${mao.map(lombada).join('')}</div></section>` : ''}
  ${ach || d.dias.length ? `<section class="sec h-fim">${ach ? `<div class="achado"><a href="${rota(ach)}" aria-label="${esc(nome(ach))}">${capa(ach)}</a><div><h2 class="tit">${esc(nome(ach))} nunca saiu da estante</h2><p class="ler ap corta">${esc(ach.descricao)}</p>${jogar(ach, 'lk')}</div></div>` : ''}
    ${d.dias.length ? `<div><div class="cab"><h2 class="sub">Seus últimos dias</h2><a class="lk" href="#/arquivo">Ver o Arquivo</a></div><ul class="h-dias">${d.dias.map(linha).join('')}</ul></div>` : ''}</section>` : ''}`;
};

/* ---------- o Arquivo ---------- */
const nomeDoMes = m => nesta(m + '-01', {month: 'long', year: 'numeric'}).replace(/^./, c => c.toUpperCase());
let abertos = new Set();  // as colunas que a pessoa abriu inteiras: um redesenho não fecha
T.arquivo = async (e, id = '') => {
  const a = await api('/api/arquivo?mes=' + encodeURIComponent(id.slice(0, 7))), dias = new Map(), nomes = new Map([...a.jogou.map(j => ['jogo' + j.id, j.nome]), ...a.leu.map(l => ['serie' + l.id, l.nome])]);
  if (!a.mes) return vazio('Nenhum dia guardado ainda.', 'O que você jogar, ler e ouvir fica aqui, um dia por vez.');
  const no = (t, k) => { const d = diaDe(t); if (!dias.has(d)) dias.set(d, {leu: new Map(), jogou: new Map(), ouviu: new Map()}); return dias.get(d)[k]; };
  const soma = (m, k, f) => m.set(k, f(m.get(k)));
  a.leu.forEach(l => soma(no(l.em, 'leu'), l.id, v => [...(v || []), l.capitulo]));
  a.jogou.forEach(j => soma(no(j.em, 'jogou'), j.id, v => (v || 0) + j.segundos));
  a.ouviu.forEach(m => soma(no(m.em, 'ouviu'), `${m.titulo}\n${m.artista || ''}`, v => (v || 0) + 1));
  const obra = (t, x0, texto) => { const x = acervo.porId.get(t + x0); return `<li>${x ? mini(x) : ''}<span>${x ? `<a href="${rota(x)}">${esc(nome(x))}</a>` : esc(nomes.get(t + x0) || 'Uma obra que já saiu da Estante')}<br><span class="ap">${texto}</span></span></li>`; };
  const col = (d, t, l, so) => { const k = d + t, cabem = so ? 12 : 6, corte = l.length > cabem + 1 && !abertos.has(k); if (so && !l.length) return ''; return `<div>${l.length ? `<h3>${t}</h3><ul>${(corte ? l.slice(0, cabem) : l).join('')}</ul>${corte ? `<button class="lk" data-h-mais="${k}">Mais ${n(l.length - cabem)}</button>` : ''}` : ''}</div>`; };
  const caps = l => { const u = [...new Set(l)].sort((x, y) => x - y); return u.length > 1 ? `${cap(u[0])} a ${cap(u.at(-1))}` : u[0] == null ? 'um capítulo' : 'cap. ' + cap(u[0]); };
  const i = a.meses.findIndex(m => m.mes === a.mes), vai = (m, t) => m ? `<a class="lk" href="#/arquivo/${m.mes}">${t}</a>` : '', m = a.meses[i], leu = new Set(a.leu.map(l => l.id + ' ' + l.capitulo)).size, jogou = a.jogou.reduce((s, x) => s + x.segundos, 0);
  return `<div class="cab-pag"><div><h1 class="pag">Arquivo</h1><p class="ap">${[leu && pl(leu, 'capítulo', 'capítulos'), jogou && `${tempo(jogou)} de jogo`, m.ouviu && pl(m.ouviu, 'música', 'músicas')].filter(Boolean).join(', ')}</p></div>
    <nav class="fim h-meses" aria-label="Mês">${vai(a.meses[i + 1], 'Mês anterior')}<label><span class="so-leitor">Mês</span><select class="sel" data-h-mes>${a.meses.map(x => `<option value="${x.mes}"${x.mes === a.mes ? ' selected' : ''}>${nomeDoMes(x.mes)}</option>`).join('')}</select></label>${vai(a.meses[i - 1], 'Mês seguinte')}</nav><a class="lk" href="#/numeros">Os seus números</a></div>
  ${[...dias].sort((x, y) => y[0].localeCompare(x[0])).map(([d, o]) => { const so = [o.leu, o.jogou, o.ouviu].filter(x => x.size).length === 1; return `<section class="edicao${so ? ' so-uma' : ''}"${d === id ? ' data-ir' : ''}><div><h2 class="sub">${dia(new Date(d + 'T12:00') / 1000)}</h2><p class="ap">${nesta(d, {weekday: 'long'})}</p></div>
    ${col(d, 'Leu', [...o.leu].map(([x, l]) => obra('serie', x, caps(l))), so)}${col(d, 'Jogou', [...o.jogou].map(([x, s]) => obra('jogo', x, tempo(s))), so)}
    ${col(d, 'Ouviu', [...o.ouviu].map(([k, q]) => { const [t, ar] = k.split('\n'); return `<li><span>${esc(t)}<br><span class="ap">${esc(ar)}${q > 1 ? `${ar ? ', ' : ''}${q} vezes` : ''}</span></span></li>`; }), so)}</section>`; }).join('')}`;
};

export async function clique(b, redesenha) {
  if (!b.dataset.hMais) return false;
  abertos.add(b.dataset.hMais);
  await redesenha();
  return true;
}
document.addEventListener('change', e => { if ('hMes' in e.target.dataset) { const m = e.target.value; e.target.blur(); location.hash = '#/arquivo/' + m; } });
