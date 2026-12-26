// Achar na Estante (Ctrl K ou /): uma busca só, em jogos, obras (também pelos outros nomes), músicas que já tocaram e partes da Estante.
import {$, $$, api, diaDe, esc, pl, semAcento} from './base.js';
import {ir} from './leitura/comum.js';
import {acervo, capa, nome, rota} from './obras.js';

const dlg = $('#achar'), campo = $('input', dlg);
let sel = 0, vez = 0, espera;
const PARTES = [['Ajustes', 'ajustes', 'tema escuro claro chave genius steamgriddb configuracoes privacidade'], ['Lojas e pastas', 'origens', 'steam epic gog impulse wand trainer jogos'], ['Fontes', 'fontes', 'extensoes repositorio sites leitura'], ['Contas', 'contas', 'mangaupdates myanimelist'], ['Downloads', 'downloads', 'baixados capitulos'],
  ['O que ler agora', 'indicacoes', 'indicacoes parecidas'], ['Histórico da Leitura', 'lidos', 'lidos'], ['Obras repetidas', 'repetidas', 'juntar'], ['Os seus números', 'numeros', 'estatisticas retrospectiva'], ['Os seus dados', 'dados', 'copias seguranca versao atualizar'], ['Lista em arquivo', 'listas', 'importar exportar csv xml']]
  .map(([t, r, mais]) => [t, r, semAcento(t + ' ' + mais).split(' ')]);
export const aberto = () => dlg.open;
export const fechar = () => dlg.close();
export function achar() { if (!acervo.busca || dlg.open) return; dlg.showModal(); campo.value = ''; procurar(); }

const linha = (href, t, x) => `<a role="option" class="r-so" href="${href}"><span class="n">${t}</span><span class="nota">${x}</span></a>`;
const quando = x => x.jogado_em || x.lido_em || 0;
function procurar() {
  const q = semAcento(campo.value.trim()), peso = t => t.startsWith(q) ? 0 : t.includes(' ' + q) ? 1 : t.includes(q) ? 2 : 9;
  const r = q ? acervo.busca.map(b => [b, peso(b[1])]).filter(x => x[1] < 9).sort((a, b) => a[1] - b[1] || quando(b[0][0]) - quando(a[0][0])).slice(0, 30).map(x => x[0])
    : acervo.busca.filter(b => quando(b[0])).sort((a, b) => quando(b[0]) - quando(a[0])).slice(0, 8);
  const partes = q.length > 1 ? PARTES.filter(p => p[2].some(w => w.startsWith(q)) || semAcento(p[0]).startsWith(q)) : [], achou = r.length + partes.length;
  sel = 0;
  $('.res', dlg).innerHTML = (r.length ? r.map(([x,, t]) => `<a role="option" href="${rota(x)}">${capa(x)}<span class="n">${esc(nome(x))}</span><span class="nota">${esc(t)}</span></a>`).join('')
    : achou ? '' : `<p class="vz ap">${q ? `Nada com “${esc(campo.value)}” na sua Estante.` : 'Escreva o nome de um jogo, de uma obra ou de uma música.'}</p>`)
    + partes.map(p => linha('#/' + p[1], p[0], 'Na Estante')).join('') + '<div data-mus role="group" aria-label="Músicas"></div>' + (q.length > 1 ? linha(ir('procurar', campo.value.trim()), `Procurar “${esc(campo.value.trim())}” nas fontes`, 'Leitura') : '');
  $('#conta').textContent = achou ? pl(achou, 'resultado', 'resultados') : 'Nada encontrado';
  marcar();
  clearTimeout(espera);
  const eu = ++vez;
  if (q.length > 1) espera = setTimeout(async () => {
    const {musicas} = await api('/api/achar?q=' + encodeURIComponent(q)).catch(() => ({musicas: []}));
    if (eu !== vez || !dlg.open || !musicas.length) return;
    $('[data-mus]', dlg).innerHTML = musicas.map(m => linha('#/arquivo/' + diaDe(m.em), `${esc(m.titulo)} <span class="ap">${esc(m.artista)}</span>`, `Música, ${pl(m.vezes, 'vez', 'vezes')}`)).join('');
    $('.vz', dlg)?.remove();
    $('#conta').textContent = pl(achou + musicas.length, 'resultado', 'resultados');
    marcar();
  }, 160);
}
function marcar() {
  const l = $$('.res a', dlg);
  l.forEach((a, k) => { a.id = 'r' + k; });
  l.length ? campo.setAttribute('aria-activedescendant', 'r' + sel) : campo.removeAttribute('aria-activedescendant');
  l.forEach((a, k) => { a.classList.toggle('on', k === sel); a.setAttribute('aria-selected', k === sel); });
}
campo.addEventListener('input', procurar);
dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
dlg.addEventListener('keydown', e => {
  const l = $$('.res a', dlg);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    sel = Math.max(0, Math.min(l.length - 1, sel + (e.key === 'ArrowDown' ? 1 : -1)));
    marcar();
    l[sel]?.scrollIntoView({block: 'nearest'});
  } else if (e.key === 'Enter' && e.target === campo) { e.preventDefault(); l[sel]?.click(); }
});
