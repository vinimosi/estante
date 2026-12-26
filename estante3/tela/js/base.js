// O que todas as telas usam: escolher elementos, escrever textos e números, falar com o programa.
export const $ = (s, p = document) => p.querySelector(s);
export const $$ = (s, p = document) => [...p.querySelectorAll(s)];
export const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
export const semAcento = t => String(t).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

export const n = x => Number(x).toLocaleString('pt-BR');
export const cap = x => x == null ? '' : String(x).replace('.', ',');
export const pl = (q, um, varios) => `${n(q)} ${q === 1 ? um : varios}`;
export const tempo = s => {
  const m = Math.floor((s || 0) / 60);
  return !s ? '' : m < 1 ? 'menos de 1 min' : m < 60 ? `${m} min` : `${cap((m / 60).toFixed(1).replace('.0', ''))} h`;
};
export const dia = t => {
  const d = new Date(t * 1000), outroAno = d.getFullYear() !== new Date().getFullYear();
  return d.toLocaleDateString('pt-BR', {day: 'numeric', month: 'long', ...(outroAno && {year: 'numeric'})});
};
export const diaDe = t => new Date(t * 1000).toLocaleDateString('sv');  // 2026-12-24, no fuso do computador
export const faz = t => {
  const d = Math.round((new Date(diaDe(Date.now() / 1000)) - new Date(diaDe(t))) / 864e5);
  return d < 1 ? 'hoje' : d < 2 ? 'ontem' : d < 45 ? `há ${d} dias` : d < 330 ? `há ${Math.round(d / 30)} meses` : `há ${pl(Math.round(d / 365) || 1, 'ano', 'anos')}`;
};

export class Falha extends Error {}
export async function api(caminho, {metodo = 'GET', corpo, bruto} = {}) {
  let r;
  const texto = corpo && JSON.stringify(corpo), pequeno = metodo !== 'GET' && !bruto && (texto || '').length < 4000;  // o navegador só aceita até 64 KB por vez neste modo
  try {
    r = await fetch(caminho, {method: metodo, keepalive: pequeno, headers: {'X-Estante': '1', ...(corpo && {'Content-Type': 'application/json'})}, body: bruto || texto});  // keepalive: a mudança chega mesmo se a janela fechar em seguida. bruto: um arquivo, como ele é
  } catch {
    throw new Falha('A Estante não respondeu. Ela pode ter sido fechada.');
  }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Falha(j.erro || 'A Estante não conseguiu fazer isso.'), {codigo: j.codigo, fonte: j.fonte});
  return j;
}

let apaga;
export function recado(t, acao, fixo = false) {
  $('#avisos').innerHTML = `<div class="recado">${esc(t)}${acao ? ` <button class="lk" data-recado-acao>${esc(acao[0])}</button>` : ''}</div>`;
  if (acao) $('#avisos button').onclick = async () => { $('#avisos').innerHTML = ''; try { await acao[1](); } catch (x) { recado(x.message); } };
  clearTimeout(apaga);
  if (!fixo) apaga = setTimeout(() => { $('#avisos').innerHTML = ''; }, acao ? 9000 : 4500);
}
