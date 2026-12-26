// Ajustes: tudo o que se escolhe na Estante, num lugar só. E a preparação de uma estante nova.
import {$, api, esc, n, pl, recado} from './base.js';
import {acervo} from './obras.js';
import {T} from './telas.js';
import * as Musica from './musica.js';

const TEMAS = [['claro', 'Claro'], ['escuro', 'Escuro'], ['sistema', 'Igual ao Windows']];
const tema = () => `<label class="linha-liga"><span><b>Tema</b></span><select class="sel" id="tema">${TEMAS.map(([k, t]) => `<option value="${k}"${document.documentElement.dataset.escolha === k ? ' selected' : ''}>${t}</option>`).join('')}</select></label>`;
const ida = (t, x, r, diz) => `<li class="fonte"><span><b>${t}</b><br><span class="nota">${x}</span></span><a class="lk" href="#/${r}" aria-label="${diz}: ${t}">${diz}</a></li>`;
const SERVE = {sgdb_key: 'Acha capas de jogos que a Steam não tem. A chave é gratuita, na sua conta do steamgriddb.com, em Preferences, API.', 'tocando.genius_key': 'Faz “Ver no Genius” abrir direto na música certa. A chave é gratuita, em genius.com/api-clients, e se chama Client Access Token.'};

T.ajustes = async e => {
  const c = await api('/api/config'), m = c.musica, p = acervo.contas || {};
  return `<h1 class="pag">Ajustes</h1>
  <section class="sec"><h2 class="sub">Aparência</h2>${tema()}</section>
  <section class="sec"><h2 class="sub">Jogos</h2><ul class="linhas">${ida('Lojas e pastas', `${c.lojas} de ${c.de_lojas} lojas ligadas, ${c.pastas ? pl(c.pastas, 'pasta acompanhada', 'pastas acompanhadas') : 'nenhuma pasta acompanhada'}${c.wand ? ', e o Impulse' : ''}`, 'origens', 'Abrir')}</ul></section>
  <section class="sec"><h2 class="sub">Leitura</h2><ul class="linhas">${ida('Fontes', 'Extensões, quadrinhos do computador, sites do navegador e quando procurar capítulos novos', 'fontes', 'Abrir')}
    ${ida('Contas', p.perguntas ? pl(p.perguntas, 'pergunta esperando você', 'perguntas esperando você') : p.vencida ? 'Uma conta precisa que você entre de novo' : 'MangaUpdates, MyAnimeList e lista em arquivo', 'contas', 'Abrir')}${ida('Downloads', 'Onde os capítulos ficam e o que está na fila', 'downloads', 'Abrir')}</ul></section>
  <section class="sec"><h2 class="sub">Música</h2>${Musica.chaves(m)}
    <div class="linha-liga"><span><b>Histórico</b><br><span class="nota">${m.historico ? pl(m.historico, 'música anotada', 'músicas anotadas') : 'Nenhuma música anotada'}, só neste computador.</span></span>${m.historico ? '<button class="lk" data-a-limpar>Limpar tudo</button>' : ''}</div>
    ${m.tiradas ? `<div class="linha-liga"><span><b>Tiradas do histórico</b><br><span class="nota">${pl(m.tiradas, 'música fora da vista, ainda guardada', 'músicas fora da vista, ainda guardadas')}.</span></span><button class="lk" data-a-apagar>Apagar de vez</button></div>` : ''}</section>
  <section class="sec"><h2 class="sub">Chaves de serviços</h2><p class="ler ap">São opcionais. Ficam protegidas pelo Windows, neste computador, e não aparecem de novo aqui.</p>
    ${c.chaves.map(k => `<form class="a-chave" data-a-chave="${k.chave}"><label for="k-${k.chave}"><b>${k.nome}</b><span class="nota">${SERVE[k.chave]}</span></label><div class="fazer"><input id="k-${k.chave}" type="password" autocomplete="off" spellcheck="false" placeholder="${k.tem ? 'Já tem uma guardada' : 'Cole a chave'}"><button class="bt vaz">Guardar</button>${k.tem ? `<button type="button" class="lk" data-a-tirar="${k.chave}">Tirar</button>` : ''}</div></form>`).join('')}</section>
  <section class="sec"><h2 class="sub">O programa</h2><ul class="linhas">${ida('Os seus dados', `Cópias de segurança${e.tem_antiga && e.atualizacao?.pode_trazer ? ', trazer da Estante 2' : ''} e versão nova. Esta é a ${esc(e.versao)}`, 'dados', 'Abrir')}
    <li class="fonte"><span><b>Pasta dos dados</b><br><span class="nota cam">${esc(c.pasta)}</span></span><button class="lk" data-a-pasta>Abrir a pasta</button></li><li class="fonte"><span><b>Modo TV</b><br><span class="nota">Capas grandes, para usar de longe com um controle. O botão Start do controle também abre</span></span><button class="lk" data-tv-abrir="jogos" aria-label="Abrir: Modo TV">Abrir</button></li>${ida('Preparar a estante', 'Os primeiros passos, um por um', 'comeco', 'Ver')}</ul>
    <details class="a-priv"><summary>O que sai deste computador</summary><div class="ler">${esc(await privacidade()).split(/\n{2,}/).map(x => `<p>${x}</p>`).join('')}</div></details></section>`;
};
let texto;
const privacidade = async () => texto ??= await fetch('/tela/privacidade.txt').then(r => r.text());

/* ---------- os primeiros passos ---------- */
T.comeco = async e => {
  const c = await api('/api/config'), {jogos, series} = acervo;
  const passo = (t, x, fazer) => `<li><h2 class="sub">${t}</h2><p class="ler ap">${x}</p><div class="fazer">${fazer}</div></li>`;
  return `<h1 class="pag">Preparar a estante</h1><p class="ler ap">Nenhum passo é obrigatório, e tudo continua em Ajustes.</p><ol class="a-passos">
    ${passo('Jogos', `${jogos.length ? `Já ${jogos.length === 1 ? 'está' : 'estão'} aqui ${pl(jogos.length, 'jogo', 'jogos')}. ` : ''}Os das lojas entram sozinhos. Para os outros, escolha a pasta onde eles ficam.`, `<button class="bt" data-pasta-nova>Escolher uma pasta</button><a class="lk" href="#/origens">Lojas e pastas</a>`)}
    ${passo('Leitura', `${series.length ? `Já ${series.length === 1 ? 'está' : 'estão'} aqui ${pl(series.length, 'obra', 'obras')}. ` : ''}Traga uma lista que você já tem, ou escolha de onde ler: quadrinhos do computador, extensões ou os sites que você abre no navegador.`, '<a class="bt" href="#/fontes">Escolher de onde ler</a><a class="lk" href="#/contas">Ligar uma conta</a><a class="lk" href="#/listas">Trazer uma lista</a>')}
    ${passo('Música', 'A Estante mostra o que está tocando no Spotify, no YouTube ou em outro programa, com a letra. Ela não usa conta nenhuma.', '').replace('<div class="fazer"></div>', Musica.chaves(c.musica))}
    ${passo('Aparência', 'Papel ou sala escura.', '').replace('<div class="fazer"></div>', tema())}</ol>
  <div class="fazer"><button class="bt" data-a-pronto>${e.boas_vindas ? 'Pronto' : 'Voltar para Hoje'}</button></div>`;
};

/* ---------- cliques ---------- */
export async function clique(b, redesenha) {
  const d = b.dataset, tenta = async f => { b.disabled = true; try { await f(); } catch (x) { recado(x.message); } finally { b.disabled = false; } };
  if ('doZero' in d) await tenta(async () => { await api('/api/comecar', {metodo: 'POST'}); location.hash = '#/comeco'; await redesenha.comecar(); });
  else if ('aPronto' in d) await tenta(async () => { await api('/api/boas-vindas', {metodo: 'PUT', corpo: {}}); redesenha.estado.boas_vindas = false; location.hash = '#/hoje'; });
  else if ('aPasta' in d) await tenta(() => api('/api/config/pasta', {metodo: 'POST'}));
  else if ('aLimpar' in d) await tenta(async () => {
    const {quantas, vez} = await api('/api/musica/historico/limpar', {metodo: 'POST'});
    await redesenha();
    recado(`${pl(quantas, 'música saiu', 'músicas saíram')} do histórico.`, ['Desfazer', async () => { await api('/api/musica/historico/desfazer', {metodo: 'POST', corpo: {vez}}); await redesenha(); }]);
  });
  else if ('aApagar' in d) {
    if (!d.certeza) { d.certeza = 1; b.textContent = 'Apagar mesmo? Não dá para desfazer'; return true; }
    await tenta(async () => { const {quantas} = await api('/api/musica/historico/apagar', {metodo: 'POST'}); await redesenha(); recado(`${pl(quantas, 'música apagada', 'músicas apagadas')}. As cópias de segurança de antes ainda têm ${quantas === 1 ? 'ela' : 'elas'}.`); });
  } else if (d.aTirar) await tenta(async () => { await api('/api/config/chave', {metodo: 'PUT', corpo: {chave: d.aTirar, valor: ''}}); await redesenha(`[id="k-${d.aTirar}"]`); recado('A chave foi tirada.'); });
  else return false;
  return true;
}
document.addEventListener('submit', async e => {
  const k = e.target.dataset.aChave;
  if (!k) return;
  e.preventDefault();
  const i = $('input', e.target), b = $('button', e.target);
  if (!i.value.trim()) return recado('Cole a chave antes de guardar.');
  b.disabled = true;
  try {
    const r = await api('/api/config/chave', {metodo: 'PUT', corpo: {chave: k, valor: i.value}});
    i.value = '';
    i.blur();
    document.dispatchEvent(new CustomEvent('redesenhar'));
    recado(r.conferida ? 'Chave guardada, e o serviço aceitou.' : 'Chave guardada. Não deu para conferir com o serviço agora.');
  } catch (x) { recado(x.message); }
  b.disabled = false;
});
