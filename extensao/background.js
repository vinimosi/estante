// Estante - Leitura: fica no navegador e avisa a Estante (no seu computador) qual capítulo você abriu.
// Só conversa com a Estante em 127.0.0.1. Nada vai para a internet.
const BASE = 'http://127.0.0.1:8766';
const NAVEGADOR = /Edg\//.test(navigator.userAgent) ? 'edge' : 'chrome';
const VERSAO = chrome.runtime.getManifest().version;  // a Estante avisa quando a extensão da pasta é mais nova

// Regras usadas até a Estante mandar as dela (são as mesmas que vêm com a Estante).
const PADRAO = [
  {chave: 'comix', nome: 'Comix', dominio: 'comix.ws', antigos: ['comix.to'],
   capitulo: '^/title/(?<slug>[^/]+)/\\d+-chapter-(?<num>\\d+(?:\\.\\d+)?)', serie: '^/title/(?<slug>[^/]+?)/?$',
   lista: {endereco: '/user?tab=titles', caminho: '^/user/?$', parametro: 'tab=titles', cartao: "a.card[href^='/title/']",
           titulo: '.card__title', capitulos: '.card__ch', proxima: "button[aria-label='Next page']", pagina_ativa: '.npager__num.is-active'},
   atualizacoes: {endereco: '/', codigo: 'hid', numero: 'latestChapter'}, paginas: '.rpage-page',
   busca: {campo: 'form.search__form input', resultado: '.search-pop a.search-pop__item-link', codigo_no_endereco: true, espera: 8}},
  {chave: 'asura', nome: 'Asura Scans', dominio: 'asurascans.com', antigos: ['asuracomic.net'],
   capitulo: '^/(?:comics|series)/(?<slug>[^/]+?)(?:-(?=[a-f]*\\d)[0-9a-f]{8})?/chapter/(?<num>\\d+(?:\\.\\d+)?)',
   serie: '^/(?:comics|series)/(?<slug>[^/]+?)(?:-(?=[a-f]*\\d)[0-9a-f]{8})?/?$', atualizacoes: {endereco: '/'}},
  {chave: 'demonic', nome: 'Demonic Scans', dominio: 'demonicscans.org', antigos: [],
   capitulo: '^/title/(?<slug>[^/]+)/chapter/(?<num>\\d+(?:\\.\\d+)?)',
   capitulo_extra: '^/chaptered\\.php\\?(?=.*\\bmanga=(?<slug>\\d+))(?=.*\\bchapter=(?<num>\\d+(?:\\.\\d+)?))',
   serie: '^/manga/(?<slug>[^/?]+?)/?$', atualizacoes: {endereco: '/lastupdates.php'}},
];
const GENERICO = '(?:chapter|chapitre|capitulo|cap[ií]tulo|episode|ch)[-_/ ]?(?<num>\\d+(?:\\.\\d+)?)';

// uma coisa de cada vez, para a fila de capítulos guardados não se perder
let corrente = Promise.resolve();
const emOrdem = fn => (corrente = corrente.then(fn, fn));

// quem vem da Estante 2 pode ter leituras que ela não chegou a receber: passam para a 3, uma vez só. Se a 3 já respondeu a esta
// extensão, ela tem a fila dela, e a da 2 é repetida
const herdar = () => emOrdem(async () => {
  const v = await chrome.storage.local.get(['fila', 'listas', 'fila3', 'listas3', 'vistas']);
  if (!(v.vistas || {})[BASE]) {
    const tem = v.fila3 || [], igual = (a, b) => a.url === b.url && a.quando === b.quando;
    if (v.fila) await chrome.storage.local.set({fila3: [...v.fila.filter(a => !tem.some(b => igual(a, b))), ...tem].slice(-500)});
    if (v.listas && !v.listas3) await chrome.storage.local.set({listas3: v.listas});
  }
  await chrome.storage.local.remove(['fila', 'listas', 'regrasDe', 'vistas']);
});
herdar();

// pergunta com POST: só assim o navegador diz qual extensão é, e a Estante recusa as outras
const JEITO = {method: 'POST', headers: {'X-Estante-Extensao': '1'}, cache: 'no-store'};
async function perguntar(caminho) {
  try {
    const r = await fetch(BASE + caminho, JEITO);
    return r.ok ? await r.json() : null;
  } catch (e) { return null; /* fechada */ }
}

async function pegarSites() {
  const j = await perguntar('/api/leitura/sites?v=' + VERSAO + '&nav=' + NAVEGADOR);
  if (j) {
    await chrome.storage.local.set({sites: j.sites, bases: j.bases || {}, generico: j.generico, estanteVista: Date.now()});
    return j.sites;
  }
  const v = await chrome.storage.local.get(['sites']);  // Estante fechada: usa o que já sabe
  if (!v.sites) await chrome.storage.local.set({sites: PADRAO, generico: GENERICO});
  return v.sites || PADRAO;
}

const padroes = s => [s.dominio, ...(s.antigos || [])].filter(Boolean).flatMap(d => [`*://${d}/*`, `*://*.${d}/*`]);

async function registrarScripts() {
  const sites = await pegarSites();
  const origens = [...new Set(sites.flatMap(padroes))];
  // endereços antigos são usados só se já tiverem autorização; o aviso de autorizar é só para o endereço atual
  const atuais = new Set(sites.flatMap(s => s.dominio ? [`*://${s.dominio}/*`] : []));
  const permitidas = [];
  for (const o of origens) {
    try { if (await chrome.permissions.contains({origins: [o]})) permitidas.push(o); } catch (e) {}
  }
  try { await chrome.scripting.unregisterContentScripts({ids: ['estante']}); } catch (e) {}
  if (permitidas.length) {
    await chrome.scripting.registerContentScripts([{
      id: 'estante', js: ['conteudo.js', 'modo_leitura.js'], matches: permitidas, runAt: 'document_idle', persistAcrossSessions: true,
    }]);
  }
  const faltando = origens.filter(o => !permitidas.includes(o) && atuais.has(o));
  await chrome.storage.local.set({faltando});
  await chrome.action.setBadgeText({text: faltando.length ? '!' : ''});
  if (faltando.length) await chrome.action.setBadgeBackgroundColor({color: '#e5a00d'});
}

function enviar(dados) {
  const quando = Date.now();
  return emOrdem(async () => {
    let {fila3: fila = []} = await chrome.storage.local.get('fila3');
    // posição dentro do capítulo: só a mais recente importa
    if (dados.posicao || dados.terminou) fila = fila.filter(x => !(x.url === dados.url && (x.posicao || x.terminou) && !x.lendo));
    fila.push({...dados, quando});
    await chrome.storage.local.set({fila3: fila.slice(-500)});
  }).then(esvaziar);
}

const esvaziar = () => emOrdem(async () => {
  const r = await entregar();
  if (r.ultimo) await chrome.storage.local.set({ultimo: r.ultimo});
  return r;
});
async function entregar() {
  const {fila3: fila = []} = await chrome.storage.local.get('fila3');
  if (!fila.length) return {pendentes: 0};
  const ficam = [];  // a Estante não conseguiu guardar agora: tenta de novo na próxima vez
  let ultimo = null, i = 0;
  for (; i < fila.length; i++) {
    const item = fila[i];
    try {
      const r = await fetch(BASE + '/api/leitura/progresso', {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-Estante-Extensao': '1', 'X-Estante-Navegador': NAVEGADOR, 'X-Estante-Versao': VERSAO},
        body: JSON.stringify(item),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok && j.ok && j.capitulo) ultimo = {...j, quando: item.quando};
      // só sai da fila o que a Estante guardou (ok) ou o que ela não entende (400). Com um arquivo de dados estragado
      // (409) ou outro programa respondendo no lugar dela, o capítulo espera.
      if (!(r.ok && j.ok) && r.status !== 400) ficam.push(item);
    } catch (e) {
      break;  // Estante fechada: o resto fica guardado e vai quando ela abrir
    }
    // grava a cada capítulo entregue: se o navegador ou a Estante fechar no meio, a entrega continua daqui, sem repetir
    await chrome.storage.local.set({fila3: [...ficam, ...fila.slice(i + 1)]});
  }
  return {pendentes: ficam.length + fila.length - i, ultimo};
}

// ---------------------------------------------------------------- a sua lista num site (Comix: Followed Titles)
// Cada página da lista vai para a Estante, que liga as séries ao endereço delas no site. Com a Estante fechada,
// as páginas ficam guardadas e vão quando ela abrir.
async function postarLista(dados) {
  const r = await fetch(BASE + '/api/leitura/lista-site', {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Estante-Extensao': '1'}, body: JSON.stringify(dados),
  });
  if (!r.ok) throw new Error('Estante respondeu ' + r.status);
  return r.json();
}
function enviarLista(dados) {
  return emOrdem(async () => {
    try { return await postarLista(dados); } catch (e) { /* Estante fechada: guarda */ }
    const {listas3: listas = []} = await chrome.storage.local.get('listas3');
    await chrome.storage.local.set({listas3: [...listas, dados].slice(-80)});
    return {guardada: true};
  });
}
function esvaziarListas() {
  return emOrdem(async () => {
    const {listas3: listas = []} = await chrome.storage.local.get('listas3');
    if (!listas.length) return;
    let i = 0;
    try { for (; i < listas.length; i++) await postarLista(listas[i]); } catch (e) { /* fechada: o resto espera */ }
    await chrome.storage.local.set({listas3: listas.slice(i)});
  });
}

// ---------------------------------------------------------------- como o Mihon: olha os sites de tempos em tempos
// A cada 12 horas, pega na Estante a lista de séries e olha devagar (5 por minuto, com pausas) a página de cada uma
// nos sites onde você lê, para saber em que site cada capítulo novo saiu primeiro. Usa o seu próprio navegador,
// então funciona mesmo com a proteção dos sites. Se um site pedir verificação, ele é pulado até a próxima volta.
const INTERVALO_VERIF = 12 * 3600e3;  // a volta completa ficou mais espaçada: as novidades vêm das páginas de atualizações
let verificando = false;

const rxi = s => { try { return new RegExp(s, 'i'); } catch (e) { return null; } };
function entenderPath(site, path) {
  let m;
  for (const regra of [site.capitulo, site.capitulo_extra]) {
    const c = regra && rxi(regra);
    if (c && (m = path.match(c))) return {tipo: 'capitulo', slug: m.groups.slug, num: parseFloat(m.groups.num)};
  }
  const s = site.serie && rxi(site.serie);
  if (s && (m = path.match(s))) return {tipo: 'serie', slug: m.groups.slug};
  return null;
}
function capitulosDoHtml(html, base, site, slug) {
  const host = new URL(base).hostname, achados = [];
  const re = /(?:href\s*=\s*|"[A-Za-z]*[Uu]rl"\s*:\s*)["']([^"'<>\s]+)["']/g;
  let m;
  while ((m = re.exec(html))) {
    let u;
    try { u = new URL(m[1].replace(/&amp;/g, '&').replace(/\\\//g, '/'), base); } catch (e) { continue; }
    if (u.hostname !== host) continue;
    const i = entenderPath(site, u.pathname + u.search);
    if (i && i.tipo === 'capitulo' && isFinite(i.num)) achados.push({i, url: u.href});
  }
  let mesmos = achados.filter(x => x.i.slug === slug);
  if (!mesmos.length) {  // o site usa outro código para a série nos links de capítulo: vale o que mais aparece
    const conta = {};
    achados.forEach(x => { conta[x.i.slug] = (conta[x.i.slug] || 0) + 1; });
    const maior = Object.keys(conta).sort((a, b) => conta[b] - conta[a])[0];
    mesmos = maior && conta[maior] >= 3 ? achados.filter(x => x.i.slug === maior) : [];
  }
  const unicos = {};
  mesmos.forEach(x => { unicos[x.i.num] = x.url; });
  return Object.entries(unicos).map(([n, url]) => ({n: parseFloat(n), url}));
}
// Como o Mihon: cada site tem a sua fila e vai devagar (uma página por vez, com pausa), mas os sites andam
// ao mesmo tempo. Pega até `porSite` itens de cada site, na ordem da lista; devolve os que ficaram para depois.
// `fazer` responde se chegou a pedir a página ao site (só aí vem a pausa antes do próximo do mesmo site).
async function emCadaSite(itens, porSite, fazer, pausa) {
  const grupos = {}, resto = [];
  for (const it of itens) {
    let host;
    try { host = new URL(it.url).hostname; } catch (e) { continue; }
    const g = grupos[host] || (grupos[host] = []);
    if (g.length < porSite) g.push(it); else resto.push(it);
  }
  await Promise.all(Object.entries(grupos).map(async ([host, lista]) => {
    for (let i = 0; i < lista.length; i++) {
      const pediu = await fazer(lista[i], host);
      if (pediu && i < lista.length - 1) await new Promise(res => setTimeout(res, pausa()));
    }
  }));
  return resto;
}

async function verificarSites() {
  if (verificando) return;
  verificando = true;
  try {
    const agora = Date.now();
    let {verif = null, ultimaVerif = 0, sites = []} = await chrome.storage.local.get(['verif', 'ultimaVerif', 'sites']);
    if (!verif || !verif.lista.length) {
      if (agora - ultimaVerif < INTERVALO_VERIF) return;
      const lista = await perguntar('/api/leitura/para-verificar');
      if (!lista) return;  // Estante fechada: tenta no próximo minuto
      verif = {lista, bloqueados: [], total: lista.length};
      await chrome.storage.local.set({ultimaVerif: agora});
    }
    const regras = Object.fromEntries(sites.map(s => [s.chave, s]));
    verif.lista = await emCadaSite(verif.lista.filter(it => regras[it.site]), 5, async (it, host) => {
      if (verif.bloqueados.includes(host)) return false;
      if (!(await chrome.permissions.contains({origins: [`*://${host}/*`]}).catch(() => false))) return false;
      try {
        const r = await fetch(it.url, {credentials: 'include'});
        const html = r.ok ? await r.text() : '';
        if (!r.ok || (html.length < 60000 && /challenge-platform|cf-chl|Just a moment/i.test(html))) { verif.bloqueados.push(host); return true; }
        const caps = capitulosDoHtml(html, r.url, regras[it.site], it.slug);
        if (caps.length) await enviar({url: r.url, capitulos: caps, verificacao: true});
      } catch (e) { /* site fora do ar: segue */ }
      return true;
    }, () => 1500 + Math.random() * 3500);
    await chrome.storage.local.set({verif});
  } finally {
    verificando = false;
  }
}

// ---------------------------------------------------------------- capítulos novos perto da hora em que saem
// A cada 15 minutos, olha só a página de últimas atualizações de cada site (uma página por site, como uma pessoa
// faria) e compara com a lista das suas séries, guardada aqui para funcionar mesmo com a Estante fechada.
// Capítulo novo vai para a fila da Estante (entregue quando ela abrir) e, se você está lendo a série, vira um aviso.
const INTERVALO_ATUALIZACOES = 15 * 60e3;
let olhandoAtualizacoes = false;

async function pegarMinhas() {
  const minhas = await perguntar('/api/leitura/minhas');
  if (minhas) await chrome.storage.local.set({minhas, minhasEm: Date.now()});  // com a Estante fechada, segue com a lista guardada
}

// itens de uma página de atualizações: {slug, bloco, codigo, n, url}
function itensDaPagina(html, base, site) {
  const at = site.atualizacoes || {};
  const itens = [];
  if (at.codigo && at.numero) {  // dados das séries embutidos na página (Comix): código da série e último capítulo
    const re = new RegExp(`"${at.codigo}"\\s*:\\s*"([a-z0-9]+)"(?:(?!"${at.codigo}")[\\s\\S]){0,4000}?"${at.numero}"\\s*:\\s*([\\d.]+)`, 'g');
    let m;
    while ((m = re.exec(html))) itens.push({codigo: m[1], n: parseFloat(m[2])});
    return itens;
  }
  // links da página, na ordem: o link de uma série abre um bloco, e os capítulos logo depois são dela
  const host = new URL(base).hostname, re = /href\s*=\s*["']([^"'<>\s]+)["']/g;
  let m, bloco = '';
  while ((m = re.exec(html))) {
    let u;
    try { u = new URL(m[1].replace(/&amp;/g, '&'), base); } catch (e) { continue; }
    if (u.hostname !== host) continue;
    const i = entenderPath(site, u.pathname + u.search);
    if (i && i.tipo === 'serie') bloco = i.slug;
    else if (i && i.tipo === 'capitulo' && isFinite(i.num)) itens.push({slug: i.slug, bloco, n: i.num, url: u.href});
  }
  return itens;
}

function serieDoItem(minhas, chave, it) {
  return minhas.find(s => {
    const e = (s.sites || {})[chave];
    if (!e || !e.slug) return false;
    return it.codigo ? e.slug.startsWith(it.codigo + '-') : e.slug === it.slug || e.slug === it.bloco;
  });
}

async function avisar(novos) {
  const {avisos = true} = await chrome.storage.local.get('avisos');
  if (!avisos || !novos.length || !chrome.notifications) return;
  if (novos.length > 3) {  // vários de uma vez: um aviso só
    chrome.notifications.create('estante-varios-' + Date.now(), {type: 'basic', iconUrl: 'icone128.png', title: novos.length + ' capítulos novos',
      message: novos.slice(0, 6).map(x => `${x.nome} ${x.n} (${x.siteNome})`).join(' · ')});
    return;
  }
  for (const x of novos) {
    const id = 'estante|' + (x.url || '') + '|' + Date.now() + Math.random();
    chrome.notifications.create(id, {type: 'basic', iconUrl: 'icone128.png', title: 'Capítulo novo: ' + x.nome,
      message: `Saiu o capítulo ${x.n} no ${x.siteNome}.`});
  }
  const {avisados = []} = await chrome.storage.local.get('avisados');
  await chrome.storage.local.set({avisados: [...avisados, ...novos.map(x => ({nome: x.nome, n: x.n, site: x.siteNome, quando: Date.now()}))].slice(-30)});
}

async function verificarAtualizacoes(forcar) {
  if (olhandoAtualizacoes) return;
  olhandoAtualizacoes = true;
  try {
    const agora = Date.now();
    let {ultimasAtualizacoes = 0, sites = [], minhas = [], conhecido = {}, abrirSeries = [], bases = {}} =
      await chrome.storage.local.get(['ultimasAtualizacoes', 'sites', 'minhas', 'conhecido', 'abrirSeries', 'bases']);
    if (!forcar && agora - ultimasAtualizacoes < INTERVALO_ATUALIZACOES) return;
    await chrome.storage.local.set({ultimasAtualizacoes: agora});
    const novos = [];
    // uma página por site, todos os sites ao mesmo tempo
    await Promise.all(sites.map(async site => {
      if (!site.atualizacoes || !site.dominio) return;
      const origem = `*://${site.dominio}/*`;
      if (!(await chrome.permissions.contains({origins: [origem]}).catch(() => false))) return;
      let html = '', base = '';
      try {
        const raiz = bases[site.chave] || `https://${site.dominio}/`;
        const r = await fetch(new URL(site.atualizacoes.endereco || '/', raiz).href, {credentials: 'include'});
        html = r.ok ? await r.text() : '';
        base = r.url;
      } catch (e) { return; }  // site fora do ar: tenta na próxima volta
      if (!html || (html.length < 60000 && /challenge-platform|cf-chl|Just a moment|Verify you're human/i.test(html))) return;  // verificação de robô: pula
      const porSerie = {};
      for (const it of itensDaPagina(html, base, site)) {
        const s = serieDoItem(minhas, site.chave, it);
        if (!s) continue;
        const p = porSerie[s.id] || (porSerie[s.id] = {s, n: 0, caps: {}});
        p.n = Math.max(p.n, it.n);
        if (it.url) p.caps[it.n] = it.url;
      }
      for (const {s, n, caps} of Object.values(porSerie)) {
        const antes = Math.max(conhecido[s.id] || 0, s.ultimo || 0);
        if (!(n > antes)) continue;
        conhecido[s.id] = n;
        const pagina = s.sites[site.chave].url;
        if (Object.keys(caps).length) {
          await enviar({url: pagina, capitulos: Object.entries(caps).map(([k, url]) => ({n: parseFloat(k), url})), verificacao: true, novo: true});
        } else {  // a página não traz o link do capítulo (Comix): abre a página da série para pegar
          abrirSeries.push({id: s.id, site: site.chave, slug: s.sites[site.chave].slug, url: pagina, tentativas: 0});
        }
        if (s.lendo && antes > 0) novos.push({nome: s.nome, n, siteNome: site.nome, url: caps[n] || pagina});
      }
    }));
    await chrome.storage.local.set({conhecido, abrirSeries});
    await avisar(novos);
    await abrirPaginasDeSerie();
  } finally {
    olhandoAtualizacoes = false;
  }
}

let abrindo = false;
async function abrirPaginasDeSerie() {
  if (abrindo) return;
  abrindo = true;
  try {
    let {abrirSeries = [], sites = []} = await chrome.storage.local.get(['abrirSeries', 'sites']);
    if (!abrirSeries.length) return;
    const regras = Object.fromEntries(sites.map(s => [s.chave, s]));
    const falhas = [];
    // devagar dentro de cada site (até 8 por minuto), os sites ao mesmo tempo; o resto fica para o próximo minuto
    const resto = await emCadaSite(abrirSeries, 8, async it => {
      try {
        const r = await fetch(it.url, {credentials: 'include'});
        const html = r.ok ? await r.text() : '';
        const caps = html ? capitulosDoHtml(html, r.url, regras[it.site] || {}, it.slug) : [];
        if (caps.length) await enviar({url: r.url, capitulos: caps, verificacao: true, novo: true});
        else if (++it.tentativas < 3) falhas.push(it);
      } catch (e) {
        if (++it.tentativas < 3) falhas.push(it);
      }
      return true;
    }, () => 1500 + Math.random() * 2500);
    // páginas pedidas pela volta de atualizações enquanto esta rodava não se perdem
    const {abrirSeries: agora = []} = await chrome.storage.local.get('abrirSeries');
    const novas = agora.filter(x => !abrirSeries.some(y => y.id === x.id && y.site === x.site));
    await chrome.storage.local.set({abrirSeries: [...falhas, ...resto, ...novas]});
  } finally {
    abrindo = false;
  }
}

chrome.notifications && chrome.notifications.onClicked.addListener(id => {
  const url = id.startsWith('estante|') ? id.split('|')[1] : '';
  if (url) chrome.tabs.create({url});
  chrome.notifications.clear(id);
});

chrome.runtime.onInstalled.addListener(() => { registrarScripts().then(pegarMinhas); chrome.alarms.create('estante', {periodInMinutes: 1}); });
chrome.runtime.onStartup.addListener(() => { registrarScripts().then(pegarMinhas); chrome.alarms.create('estante', {periodInMinutes: 1}); });
let voltas = 0;
chrome.alarms.onAlarm.addListener(a => {
  if (a.name !== 'estante') return;
  esvaziar().then(esvaziarListas).then(() => verificarAtualizacoes()).then(abrirPaginasDeSerie).then(verificarSites);
  ++voltas;
  if (voltas % 30 === 0) registrarScripts();  // pega mudanças de endereço feitas nas Configurações
  else if (voltas % 5 === 0) pegarSites();     // e regras novas, se a extensão foi recarregada com a Estante fechada
  if (voltas % 5 === 1) pegarMinhas();          // a lista das suas séries (guardada para quando a Estante estiver fechada)
});
chrome.permissions.onAdded.addListener(() => registrarScripts());
chrome.permissions.onRemoved.addListener(() => registrarScripts());

chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  if (msg && msg.tipo === 'posicao') {  // onde você parou neste capítulo
    perguntar('/api/leitura/posicao?url=' + encodeURIComponent(msg.url)).then(r => responder(r || {}), () => responder({}));
    return true;
  }
  if (msg && msg.tipo === 'pagina') { enviar(msg.dados).then(responder, () => responder({})); return true; }
  if (msg && msg.tipo === 'lista') { enviarLista(msg.dados).then(responder, () => responder({})); return true; }
  // ligar as séries "Sem site": a lista do que procurar e os resultados de cada busca (só com a Estante aberta)
  if (msg && msg.tipo === 'para-buscar') {
    perguntar('/api/leitura/para-buscar?site=' + encodeURIComponent(msg.site)).then(r => responder(r || {erro: true}), () => responder({erro: true}));
    return true;
  }
  if (msg && msg.tipo === 'busca') {
    fetch(BASE + '/api/leitura/busca-site', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Estante-Extensao': '1'}, body: JSON.stringify(msg.dados)})
      .then(r => r.status === 404 ? {ligada: false, sumiu: true} : r.json())  // a série foi apagada: segue para a próxima
      .then(responder, () => responder({erro: true}));
    return true;
  }
  if (msg && msg.tipo === 'verificar-agora') {
    chrome.storage.local.set({ultimaVerif: 0, verif: null}).then(pegarMinhas).then(() => verificarAtualizacoes(true)).then(verificarSites)
      .then(responder, () => responder({}));
    return true;
  }
  if (msg && msg.tipo === 'atualizar') { registrarScripts().then(esvaziar).then(responder, () => responder({})); return true; }
  return false;
});
