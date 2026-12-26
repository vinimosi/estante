// A lista de leitura em arquivo: guardar e trazer (MyAnimeList, AniList e Comix).
import {api, esc, n, pl, recado} from '../base.js';
import {T} from '../telas.js';

let vista = null;  // o que a Estante achou no arquivo escolhido, à espera do sim

/* pede um arquivo à pessoa; null se ela desistiu */
export const arquivo = tipos => new Promise(ok => {
  const i = document.createElement('input');
  i.type = 'file'; i.accept = tipos;
  i.onchange = () => ok(i.files[0] || null); i.oncancel = () => ok(null);
  i.click();
});

T.listas = async () => `<a class="lk" href="#/contas">Contas</a><h1 class="pag">Lista em arquivo</h1>
  <section class="sec"><h2 class="sub">Guardar a sua lista</h2><p class="ler ap">Um arquivo com as suas obras, a lista, o capítulo e a nota de cada uma. O MyAnimeList, o AniList e outra Estante aceitam.</p>
    <div class="fazer"><a class="bt vaz" href="/api/lista" download>Baixar a lista</a></div></section>
  <section class="sec"><h2 class="sub">Trazer uma lista</h2><p class="ler ap">Vale o arquivo XML do MyAnimeList ou do AniList, e o CSV do Comix. Nada é trocado: o capítulo só avança, e a lista e a nota só entram onde não havia.</p>
    <div class="fazer"><button class="bt vaz" data-l-escolher>Escolher o arquivo</button></div>
    ${vista ? `<div class="l-visto" role="status"><p class="ler">${pl(vista.total, 'obra', 'obras')} no arquivo. ${vista.tem ? `${n(vista.tem)} já ${vista.tem === 1 ? 'está' : 'estão'} na estante${vista.avancam ? `, e ${n(vista.avancam)} ${vista.avancam === 1 ? 'avança' : 'avançam'} de capítulo` : ''}. ` : ''}${vista.novas ? `${pl(vista.novas, 'obra nova entra', 'obras novas entram')}: ${esc(vista.nomes.join(', '))}${vista.novas > vista.nomes.length ? ' e outras' : ''}.` : 'Nenhuma é nova.'}</p>
      ${vista.duvida.length ? `<p class="ap">Mais de uma obra sua tem o mesmo nome destas, então elas ficam como estão: ${esc(vista.duvida.join(', '))}.</p>` : ''}
      <div class="fazer"><button class="bt" data-l-por="">Trazer</button>${vista.novas && vista.tem ? '<button class="lk" data-l-por="1">Só atualizar as que já tenho</button>' : ''}<button class="lk" data-l-nao>Agora não</button></div></div>` : ''}</section>`;

export async function clique(b, redesenha) {
  const d = b.dataset;
  try {
    if ('lEscolher' in d) {
      const f = await arquivo('.xml,.gz,.csv,text/xml,text/csv');
      if (!f) return true;
      vista = null;
      vista = await api('/api/lista/ver', {metodo: 'POST', bruto: f});
      await redesenha('[data-l-por]');
    } else if ('lPor' in d) {
      b.disabled = true;
      const r = await api('/api/lista/por', {metodo: 'POST', corpo: {codigo: vista.codigo, so_as_minhas: !!d.lPor}});
      vista = null;
      recado(`${[r.novas && pl(r.novas, 'obra nova', 'obras novas'), r.mudaram && pl(r.mudaram, 'obra atualizada', 'obras atualizadas')].filter(Boolean).join(' e ') || 'Nada mudou'}.${r.novas ? ' As capas chegam aos poucos.' : ''}`);
      await redesenha();
    } else if ('lNao' in d) { vista = null; await redesenha(); }
    else return false;
  } catch (x) { b.disabled = false; recado(x.message); await redesenha(); }
  return true;
}
