// Mudar o nome de coleções (jogos) e categorias (leitura), ou acabar com elas. As obras ficam.
import {$, api, esc, n, recado} from './base.js';

export function arrumar({titulo, nomes, url, volta, nota = '', ficam = q => q === 1 ? 'A obra continua' : `As ${n(q)} obras continuam`}) {
  const f = $('#folha');
  f.innerHTML = `<div class="cab-f"><h2 class="tit" id="folha-t">${titulo}</h2><button class="lk" data-fecha>Fechar</button></div>${nota ? `<p class="ap">${nota}</p>` : ''}
    <ul class="linhas arruma">${nomes.map(([x, q]) => `<li><form data-arruma="${esc(x)}"><label><span class="so-leitor">Nome de ${esc(x)}</span><input name="para" value="${esc(x)}" maxlength="80" autocomplete="off" required></label><span class="nota">${q}</span><button class="lk">Mudar o nome</button><button type="button" class="lk" data-acaba="${esc(x)}">Acabar com ela</button></form></li>`).join('')}</ul>`;
  const fez = async (de, para) => {
    try {
      const {antes} = await api(url, {metodo: 'POST', corpo: {de, para}});
      f.close();
      recado(para ? `“${de}” agora é “${para}”.` : `“${de}” acabou. ${ficam(antes.length)} na estante.`, antes.length ? ['Desfazer', () => volta(antes)] : null);
    } catch (x) { recado(x.message); }
  };
  f.onsubmit = e => { const de = e.target.dataset.arruma; if (de == null) return; e.preventDefault(); fez(de, e.target.para.value.trim()); };
  f.onclick = e => { const b = e.target.closest('[data-acaba]'); if (!b) return; if (!b.dataset.certeza) { b.dataset.certeza = 1; b.textContent = 'Acabar mesmo'; return; } fez(b.dataset.acaba, ''); };
  f.addEventListener('close', () => { f.onsubmit = f.onclick = null; }, {once: true});
  if (!f.open) f.showModal();
}
