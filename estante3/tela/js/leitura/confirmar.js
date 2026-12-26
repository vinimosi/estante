// WebView visível (estilo Mihon): acionado sempre pela pessoa quando um site pede verificação ou login.
import {api, esc, recado} from '../base.js';
import {de} from './comum.js';

export const webview = (fonte, classe = 'bt', texto = 'Abrir no WebView', url = '') =>
  `<button class="${classe}" data-wv="${esc(fonte)}"${url ? ` data-wv-url="${esc(url)}"` : ''}>${esc(texto)}</button>`;
export const botao = (fonte, classe = 'bt', url = '') => webview(fonte, classe, 'Abrir no WebView', url);
export const site = (fonte, classe = 'bt', texto = 'Abrir no WebView', url = '') => webview(fonte, classe, texto, url);
// botão de recuperação exibido em erros de verificação, sessão ou bloqueio HTTP
export const jeito = (codigo, fonte, classe = 'bt', url = '') =>
  !fonte ? '' : ['verificacao', 'abrir_site', 'http'].includes(codigo) ? webview(fonte, classe, 'Abrir no WebView', url)
  : codigo === 'venceu' ? webview(fonte, classe, 'Entrar de novo no WebView', url) : '';

export async function abrirWebView(fonte, url = '') {
  const r = await api(de(fonte, 'webview'), {metodo: 'POST', corpo: url ? {url} : {}});
  if (!r.abriu) recado(`O WebView de ${r.atual?.nome || 'outro site'} ainda está aberto. Conclua ou feche lá primeiro.`);
  return r;
}

export const concluirWebView = () => api('/api/fontes/webview/concluir', {metodo: 'POST', corpo: {}});

document.addEventListener('click', async e => {
  const b = e.target.closest?.('[data-wv],[data-wv-ok]');
  if (!b) return;
  e.stopPropagation();
  b.disabled = true;
  try {
    if ('wvOk' in b.dataset) await concluirWebView();
    else await abrirWebView(b.dataset.wv, b.dataset.wvUrl || '');
  } catch (x) {
    recado(x.message);
  } finally {
    b.disabled = false;
  }
}, true);

export function chegou(d) {
  if (d.situacao === 'aberta') {
    recado(
      `WebView aberto em ${d.site}. Conclua a verificação ou login manualmente e feche a janela (ou clique em “Já confirmei”).`,
      ['Já confirmei', () => concluirWebView()],
      true,
    );
    return;
  }
  recado(`${d.nome}: ${d.frase}`);
  if (d.situacao === 'confirmado') document.dispatchEvent(new CustomEvent('confirmado', {detail: d.fonte}));
}
