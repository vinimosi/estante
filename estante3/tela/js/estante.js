// A casca: navegação, tema, canal de avisos e as teclas que valem em qualquer tela.
import {$, $$, Falha, api, recado, tempo} from './base.js';
import {acervo, guardarAbertos, lerAcervo} from './obras.js';
import {T, abrindo, andamento, falhou, semDados, vistas} from './telas.js';
import {clique, outroJogo} from './jogos.js';
import * as Achar from './achar.js';
import * as Hoje from './hoje.js';
import * as Ajustes from './ajustes.js';
import * as Tv from './tv.js';
import * as Musica from './musica.js';
import * as Fontes from './leitura/fontes.js';
import * as Obra from './leitura/obra.js';
import * as Procurar from './leitura/procurar.js';
import * as Baixar from './leitura/downloads.js';
import * as Biblioteca from './leitura/biblioteca.js';
import * as Contas from './leitura/contas.js';
import * as Listas from './leitura/listas.js';
import * as Descobrir from './leitura/descobrir.js';
import * as Leitor from './leitura/leitor.js';
import {chegou as confirmacao} from './leitura/confirmar.js';

const ABAS = [['hoje', 'Hoje'], ['jogos', 'Jogos'], ['leitura', 'Leitura'], ['musica', 'Música'], ['arquivo', 'Arquivo']];
const PAI = {jogo: 'jogos', serie: 'leitura', dados: 'ajustes', comeco: 'hoje', origens: 'jogos', fontes: 'leitura', listas: 'leitura', repositorio: 'leitura', fonte: 'leitura', nafonte: 'leitura', amostra: 'leitura', procurar: 'leitura', catalogo: 'leitura', nomu: 'leitura', repetidas: 'leitura', downloads: 'leitura', contas: 'leitura', perguntas: 'leitura', sola: 'leitura', lidos: 'leitura', indicacoes: 'leitura', numeros: 'arquivo'}, CHEIAS = ['jogo', 'serie'];
const m = $('main'), rolagem = {};
let estado = {}, atual = null, vez = 0, origem = null, clicou = false, navegou = 0, ficou = false, apertado = false;

const partes = () => { const [, r = '', id = ''] = (location.hash || '#/hoje').split('/'); return [r === 'ler' || Object.hasOwn(T, r) ? r : 'hoje', decodeURIComponent(id)]; };
function abas(r) {
  $('.topo nav').innerHTML = ABAS.map(([k, t]) => `<a href="#/${k}"${(PAI[r] || r) === k ? ' aria-current="page"' : ''}>${t}</a>`).join('');
  const c = $('.conf');
  (PAI[r] || r) === 'ajustes' ? c.setAttribute('aria-current', 'page') : c.removeAttribute('aria-current');
}
function por(html, r, topo) {
  m.className = CHEIAS.includes(r) || r === 'musica' ? 'cheia' : '';
  m.innerHTML = html;
  m.scrollTop = topo;
  Musica.pintou(r);
  vigiar();
  document.title = (r === 'hoje' ? '' : ($('h1', m)?.textContent || '') + ' · ') + 'Estante 3';
}

async function desenhar({manter = false, quieto = false} = {}) {
  Tv.mudouRota(partes()[0]);
  if (partes()[0] === 'ler' && estado.situacao === 'pronta' && !estado.trazendo) {  // o leitor fica por cima: a tela de baixo não muda
    if (!manter) { vez++;  // a que ainda carregava não se pinta por trás: volta inteira quando o leitor fechar
      if (atual != null && !Leitor.aberto()) rolagem[atual] = m.scrollTop; clicou = false; await Leitor.abrir(partes()[1], {semVolta: !navegou}); }
    return;
  }
  Leitor.fechar();
  const minha = ++vez, [r, id] = partes(), semAcervo = estado.situacao !== 'pronta';
  if (!manter && atual != null) rolagem[atual] = m.scrollTop;
  const topo = manter ? m.scrollTop : clicou ? 0 : rolagem[location.hash] || 0, de = origem;
  if (!manter && atual !== location.hash) vistas.mostra = 100;
  abas(r);
  $('.topo nav').hidden = $('.achar-b').hidden = $('.conf').hidden = semAcervo;
  let html;
  const espera = setTimeout(() => { if (minha === vez && !manter) por(abrindo(), 'hoje', 0); }, 350);  // só aparece se demorar
  try {
    html = semAcervo ? semDados(estado) : estado.trazendo ? andamento(estado.trazendo) : await T[r](estado, id);
  } catch (e) {
    console.warn(e);
    html = falhou(e.message);
  }
  clearTimeout(espera);
  if (minha !== vez) return;  // a pessoa já foi para outra tela
  if (quieto ? ocupado() : manter && apertado) { ficou = true; return; }  // a pessoa pode ter começado a escrever enquanto os dados vinham
  const escrito = quieto ? escritos() : [];
  if (!manter) foco = null;
  const pinta = () => { if (minha === vez) { por(html, semAcervo ? '' : r, manter ? m.scrollTop : topo); escrito.forEach(devolver); if (!manter && !topo) $('[data-ir]', m)?.scrollIntoView(); focar(); } };  // a animação pinta depois: até lá pode haver um desenho mais novo
  if (de?.isConnected && document.startViewTransition && !manter && CHEIAS.includes(r) && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    de.style.viewTransitionName = 'capa';
    document.startViewTransition(() => { de.style.viewTransitionName = ''; pinta(); });
  } else pinta();
  atual = location.hash;
  origem = null;
  clicou = false;
  if (!manter && !Tv.aberto()) m.focus({preventScroll: true});
}

// o que a pessoa já escreveu num campo, e ainda não mandou, não se perde quando a tela se redesenha sozinha
const escritos = () => $$('input[id], textarea[id]', m).filter(x => !['checkbox', 'radio', 'file'].includes(x.type) && x.value !== x.defaultValue).map(x => [x.id, x.value, x.defaultValue]);
const devolver = ([id, texto, era]) => { const x = document.getElementById(id); if (x && m.contains(x) && x.defaultValue === era) x.value = texto; };
let foco = null;
const focar = () => { const x = foco && $(foco); if (x) { foco = null; x.focus({preventScroll: true}); } };

// lista grande: desenha mais 100 quando a rolagem chega perto do fim
let olho;
function vigiar() {
  olho?.disconnect();
  const f = $('#mais');
  if (!f) return;
  olho = new IntersectionObserver(e => { if (e[0].isIntersecting) { olho.disconnect(); vistas.mostra += 100; desenhar({manter: true}); } }, {root: m, rootMargin: '900px'});
  olho.observe(f);
}

async function comecar() {
  try {
    estado = await api('/api/estado');
    guardarAbertos(estado.abertos);
    if (estado.situacao === 'pronta') await Promise.all([lerAcervo(), Musica.ler()]);
    await desenhar();
  } catch (e) {
    por(falhou(e.message), 'hoje', 0);
  }
}

/* ---------- canal do programa ---------- */
let caiu = false;
const canal = new EventSource('/api/avisos');
canal.addEventListener('oi', () => { $('#sem-programa').hidden = true; if (caiu) comecar(); caiu = false; });
canal.addEventListener('error', () => { caiu = true; setTimeout(() => { if (caiu) $('#sem-programa').hidden = false; }, 1500); });
canal.addEventListener('trazendo', e => { estado.trazendo = JSON.parse(e.data); por(andamento(estado.trazendo), '', 0); });
canal.addEventListener('trouxe', async e => {
  const {certo} = JSON.parse(e.data);
  await comecar();
  if (certo) { location.hash = '#/dados'; recado('Os dados chegaram, e a conferência bateu em tudo.'); }
  else if (estado.situacao === 'pronta') recado(estado.falha || 'A conferência achou diferenças. Os dados de antes continuam valendo.');
});
canal.addEventListener('abertos', e => { guardarAbertos(JSON.parse(e.data).lista); Tv.mudou(); depois(); });
canal.addEventListener('fechou', e => { const f = JSON.parse(e.data); recado(f.segundos >= 30 ? `${f.nome}: ${tempo(f.segundos)} nesta sessão.` : f.visto ? `${f.nome} fechou.` : `A Estante não viu ${f.nome} abrir. Nenhum tempo foi contado.`); mudou(); });
canal.addEventListener('recado', e => { const {texto, jogo, ver} = JSON.parse(e.data); recado(texto, jogo ? ['É outro jogo', () => outroJogo(jogo)] : ver ? ['Ver', () => { location.hash = '#/' + ver; }] : null); });
canal.addEventListener('procurando', () => { if (partes()[0] === 'origens') depois(); });
canal.addEventListener('mudou', () => mudou());
let juntaContas;
canal.addEventListener('contas', () => { clearTimeout(juntaContas); juntaContas = setTimeout(async () => {
  if (['contas', 'perguntas', 'sola'].includes(partes()[0])) depois();
  // a Leitura só diz se há perguntas ou acesso vencido: basta isto, sem ler o acervo inteiro de novo
  const l = await api('/api/contas').catch(() => null), antes = JSON.stringify(acervo.contas);
  if (!l) return;
  acervo.contas = {perguntas: l.reduce((a, c) => a + c.perguntas, 0), vencida: l.some(c => c.vencida)};
  if (partes()[0] === 'leitura' && JSON.stringify(acervo.contas) !== antes) depois();
}, 150); });
canal.addEventListener('atualizacao', async () => { estado.atualizacao = await api('/api/atualizacao').catch(() => estado.atualizacao); if (['', 'hoje', 'fontes', 'dados'].includes(partes()[0] || '')) depois(); });
canal.addEventListener('confirmacao', e => confirmacao(JSON.parse(e.data)));
canal.addEventListener('motor', () => { if (partes()[0] === 'fontes') depois(); });
let juntaProcura;
canal.addEventListener('procura', () => { clearTimeout(juntaProcura); juntaProcura = setTimeout(() => { if (partes()[0] === 'procurar') depois(); }, 120); });
let juntaBaixou;
canal.addEventListener('baixou', () => { clearTimeout(juntaBaixou); juntaBaixou = setTimeout(() => { if (['downloads', 'serie'].includes(partes()[0])) depois(); }, 200); });
canal.addEventListener('baixando', e => { if (partes()[0] === 'downloads') Baixar.andou(JSON.parse(e.data)); });
const naMusica = () => ['musica', 'hoje'].includes(partes()[0]);
canal.addEventListener('tocando', async e => { if (estado.situacao === 'pronta' && await Musica.chegou(JSON.parse(e.data).faixa) && naMusica()) depois(); });
canal.addEventListener('musica', async () => { if (await Musica.ler() && naMusica()) depois(); });
canal.addEventListener('tocou', () => { if (partes()[0] === 'musica') depois(); });
addEventListener('pagehide', () => canal.close());

/* algo mudou no programa: lê de novo e redesenha, sem atrapalhar quem está escrevendo ou escolhendo */
let junta;
function mudou() {
  clearTimeout(junta);
  junta = setTimeout(async () => { if (estado.situacao === 'pronta') try { await lerAcervo(); Tv.mudou(); depois(); } catch (x) { console.warn(x); } }, 150);
}
// trocar a tela entre apertar e soltar um botão engole o clique: espera soltar
const solto = () => { if (apertado) setTimeout(() => { apertado = false; if (ficou) depois(); }, 0); };
addEventListener('pointerdown', () => { apertado = true; }, true);
for (const x of ['pointerup', 'pointercancel', 'dragend']) addEventListener(x, solto, true);
addEventListener('blur', e => { if (e.target === window) solto(); });
addEventListener('click', () => { if (apertado) { apertado = false; if (ficou) setTimeout(depois, 0); } }, true);
addEventListener('keydown', e => { if (e.key === ' ' && e.target.matches?.('button')) apertado = true; }, true);
addEventListener('keyup', solto, true);
const ocupado = () => apertado || $('#folha').open || Achar.aberto() || document.activeElement?.matches('main textarea, main select, main input:not([type=checkbox])');
async function depois() {
  if (ocupado()) { ficou = true; return; }
  ficou = false;
  if (estado.trazendo || estado.situacao !== 'pronta') return;
  const a = document.activeElement, marca = m.contains(a) && a !== m && [a.tagName, a.getAttribute('href'), a.textContent, JSON.stringify(a.dataset)].join('|');
  await desenhar({manter: true, quieto: true});
  if (marca && (document.activeElement === document.body || document.activeElement === m)) $$('a, button', m).find(x => [x.tagName, x.getAttribute('href'), x.textContent, JSON.stringify(x.dataset)].join('|') === marca)?.focus({preventScroll: true});
}
document.addEventListener('focusout', () => setTimeout(() => { if (ficou) depois(); }, 0));
$('#folha').addEventListener('close', () => setTimeout(() => { if (ficou) depois(); }, 0));

/* ---------- cliques, escolhas e teclas ---------- */
// o foco pedido espera a pintura: outro desenho pode passar na frente deste
const denovo = async s => { foco = s || null; await desenhar({manter: true}); focar(); };
Object.defineProperty(denovo, 'estado', {get: () => estado});
denovo.comecar = () => comecar();
document.addEventListener('redesenhar', e => denovo(e.detail));
addEventListener('hashchange', () => { navegou++; desenhar(); });
document.addEventListener('click', async e => {
  const a = e.target.closest('a[href^="#/"]');
  if (a) { clicou = true; origem = $('.capa', a.closest('tr') || a); if (a.closest('dialog')) { origem = null; Achar.fechar(); } return; }
  const b = e.target.closest('button');
  if (!b) return;
  const d = b.dataset;
  if (await Musica.clique(b, denovo) || await Fontes.clique(b, denovo) || await Obra.clique(b, denovo) || await Procurar.clique(b, denovo) || await Baixar.clique(b, denovo) || await Biblioteca.clique(b, denovo) || await Contas.clique(b, denovo) || await Listas.clique(b, denovo) || await Descobrir.clique(b, denovo) || await Hoje.clique(b, denovo) || await Ajustes.clique(b, denovo) || await clique(b, denovo)) return;
  if ('achar' in d) Achar.achar();
  else if ('tvAbrir' in d) Tv.abrir(d.tvAbrir);
  else if ('deNovo' in d) comecar();
  else if (d.ordem) {
    const [tela, k] = d.ordem.split(':'), v = vistas[tela];
    v.sobe = v.ordem === k ? !v.sobe : false;
    v.ordem = k;
    denovo(`[data-ordem="${d.ordem}"]`);
  } else if ('atualizar' in d) {
    try { await api('/api/atualizacao', {metodo: 'POST'}); } catch (x) { recado(x.message); }
  } else if ('verVersao' in d) {
    b.disabled = true;
    try { estado.atualizacao = await api('/api/atualizacao/ver', {metodo: 'POST'}); recado(estado.atualizacao.nova ? `Saiu a versão ${estado.atualizacao.nova.versao}.` : 'Você já tem a versão mais nova.'); } catch (x) { recado(x.message); }
    b.disabled = false;
    depois();
  } else if ('guardarCopia' in d) {
    b.disabled = true;
    try { await api('/api/copias', {metodo: 'POST', corpo: {}}); await desenhar(); recado('Cópia guardada.'); } catch (x) { b.disabled = false; recado(x.message); }
  } else if ('pastaCopias' in d) {
    try { await api('/api/copias/pasta', {metodo: 'POST', corpo: {}}); } catch (x) { recado(x.message); }
  } else if ('voltarCopia' in d) {
    if (!d.certeza) { b.dataset.certeza = 1; b.textContent = `Confirmar: voltar a ${d.quando}`; return; }
    por(semDados({trazendo: {etapa: 'voltando'}}), '', 0);
    try { await api('/api/copias/voltar', {metodo: 'POST', corpo: {nome: d.voltarCopia}}); recado('Os dados voltaram a essa cópia. Os de antes também ficaram guardados.'); }
    catch (x) { recado(x.message); }
    await comecar();
  } else if ('tirarA-2' in d) {
    b.disabled = true;
    try { await api('/api/atualizacao/tirar-a-2', {metodo: 'POST'}); recado('O desinstalador da Estante 2 abriu. Responda na janela dele.'); } catch (x) { recado(x.message); }
    b.disabled = false;
  } else if ('trazer' in d) {
    b.disabled = true;
    try { await api('/api/trazer', {metodo: 'POST'}); } catch (x) { b.disabled = false; recado(x.message); }
  }
});
// nenhum pedido que falhou fica calado, mesmo que o botão tenha esquecido de avisar
addEventListener('unhandledrejection', e => { if (e.reason instanceof Falha) recado(e.reason.message); });
document.addEventListener('change', async e => {
  if (e.target.id !== 'tema') return;
  aplicarTema(e.target.value);
  if (estado.situacao === 'pronta') try { await api('/api/tela', {metodo: 'PUT', corpo: {tema: e.target.value}}); } catch (x) { recado('O tema mudou, mas não ficou guardado. ' + x.message); }
});
document.addEventListener('keydown', e => {
  const digita = e.target.matches('input, textarea, select');
  if ((e.ctrlKey && e.key.toLowerCase() === 'k') || (e.key === '/' && !digita)) { e.preventDefault(); Achar.achar(); }
  else if (e.key === 'Escape' && !Achar.aberto() && !$('#folha').open && !digita && CHEIAS.includes(partes()[0])) { if (navegou) history.back(); else location.hash = '#/' + PAI[partes()[0]]; }
});
comecar();
