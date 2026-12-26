// As fontes de leitura: repositórios, extensões, busca numa fonte, a obra e uma página. O que vem da fonte passa sempre pelo esc().
import {$, api, cap, dia, esc, n, pl, recado} from '../base.js';
import {T, ficha} from '../telas.js';
import {de, idioma, imagem, ir} from './comum.js';
import {jeito, webview} from './confirmar.js';

const v = {endereco: '', visto: null, erro: '', texto: '', idioma: '', adultas: false, busca: {}, ajuste: null, parecidas: null, migrar: null, migrou: null, migrarOp: {usar_busca: true, remover_antigo: true}};
const lidas = new Map();  // o que as fontes já responderam: redesenhar a tela não pede de novo
const CONTEUDO = {misto: 'tem obras adultas', adulto: 'só para adultos'};
const volta = (h, t) => `<a class="lk" href="${h}">${t}</a>`;

async function uma(chave, pedir) {
  if (!lidas.has(chave)) {
    try { lidas.set(chave, {certo: await pedir()}); } catch (e) { lidas.set(chave, {erro: e.message, conf: jeito(e.codigo, e.fonte)}); }
    if (lidas.size > 60) lidas.delete(lidas.keys().next().value);
  }
  return lidas.get(chave);
}
const naoDeu = (chave, r) => `<div class="vazio"><p class="erro" role="alert">${esc(r.erro)}</p><div class="fazer">${r.conf || ''}<button class="bt vaz" data-f-denovo="${esc(chave)}">Tentar de novo</button></div></div>`;
document.addEventListener('confirmado', () => { lidas.clear(); redesenhar(); });
const fonteDe = async id => {
  const l = await api('/api/fontes'), minha = l.proprias.find(f => f.id === id);
  if (minha) return minha;
  for (const e of l.extensoes) for (const f of e.fontes) if (f.id === id) return {...f, ext: e};
  return null;
};

/* ---------- repositórios e extensões ---------- */
const olhado = o => `<div class="f-visto"><h3 class="sub">${esc(o.nome)}</h3><p class="ap">${pl(o.total, 'extensão', 'extensões')}: ${pl(o.servem, 'serve', 'servem')} para a Estante e ${pl(o.adultas, 'é só para adultos', 'são só para adultos')}.${o.ilegiveis ? ` Não consegui ler ${n(o.ilegiveis)}.` : ''}</p>
  ${o.chave ? `<p class="nota">Assinado com a chave <span class="cam">${esc(o.chave.match(/.{8}/g).join(' '))}</span></p>` : '<p class="erro">Este repositório não diz com que chave assina. Dá para guardar, mas a Estante não instala nada dele.</p>'}
  <p class="ler">Extensões são programas feitos por outras pessoas. A Estante roda cada uma presa: ela alcança a internet, e não os seus arquivos nem a rede da sua casa. Adicione só repositórios em que você confia.</p>
  <div class="fazer"><button class="bt" data-f-por>Adicionar este repositório</button><button class="lk" data-f-desistir>Desistir</button></div></div>`;
// o que dizer de cada parte que uma extensão usa
const PARTES = {'desenho do Android': () => '', 'navegador embutido': nav => nav ? '' : 'Precisa do Edge ou do Chrome, e a Estante não achou nenhum dos dois neste computador.', 'executor de JavaScript': () => ''};
// um motor de antes não tem nenhuma dessas partes, e aí o aviso é o de antes
const avisos = (e, f) => !f.paginas ? (e.faltam?.length ? [`Usa ${e.faltam.join(' e ')}, que a Estante não tem: pode não funcionar.`] : []) : [...new Set((e.faltam || []).map(p => p in PARTES ? PARTES[p](f.navegador) : `Usa ${p}, que a Estante não tem: uma parte dela pode não funcionar.`))].filter(Boolean);
// o que se sabe de uma falha: quem quer avisar o autor da extensão precisa disto, e quem não quer não vê
const FAZIA = {populares: 'ao abrir a lista', recentes: 'ao abrir os recentes', buscar: 'na busca', obra: 'ao abrir uma obra', paginas: 'ao abrir um capítulo', imagem: 'ao baixar uma página', confirmar: 'depois da confirmação'};
const passo = p => p.pagina ? `página de ${p.site || 'um site'}: ${{terminou: 'abriu', http: 'respondeu ' + (p.codigo || ''), erro: p.erro || 'não abriu', verificacao: 'pediu verificação no navegador', caiu: 'parou'}[p.pagina] || p.pagina}` : `${p.site || 'site'}: ${p.codigo ? 'respondeu ' + p.codigo + (p.barreira ? ', com verificação' : '') : p.erro || 'sem resposta'}`;
const oQue = f => { const l = [FAZIA[f.etapa] && `Foi ${FAZIA[f.etapa]}, ${dia(f.em)}.`, f.tentou, ...(f.prova?.passos || []).slice(-4).map(passo), f.prova?.erro && `Na extensão: ${f.prova.erro}${f.prova.onde ? ' em ' + f.prova.onde : ''}`].filter(Boolean); return l.length ? `<details class="nota f-uma"><summary>O que aconteceu</summary>${l.map(x => `<span class="f-uma">${esc(x)}</span>`).join('')}</details>` : ''; };
const extensao = f => (e, _, __, paginas = f.paginas) => `<li class="fonte"><span><b>${esc(e.nome)}</b> <span class="ap">${esc(e.versao)}${CONTEUDO[e.conteudo] ? ', ' + CONTEUDO[e.conteudo] : ''}</span>
    ${e.fontes.map(f => `<span class="f-uma"><a class="lk" href="${ir('fonte', f.id)}">${esc(f.nome)}</a> <span class="ap">${esc(idioma(f.idioma))}</span>${e.falhas[f.id] ? `<span class="erro nota">${esc(e.falhas[f.id].frase)}${!paginas && e.falhas[f.id].codigo !== 'verificacao' ? '' : ' ' + jeito(e.falhas[f.id].codigo, f.id, 'lk')}</span>${oQue(e.falhas[f.id])}` : ''}</span>`).join('')}
    ${avisos(e, f).map(a => `<span class="nota f-uma">${esc(a)}</span>`).join('')}${e.entrou ? `<span class="nota f-uma">Usa a sessão guardada do WebView${e.entrou > 1 ? ' (' + esc(dia(e.entrou)) + ')' : ''}.</span>` : ''}${e.locais?.length ? `<span class="nota f-uma">Alcança ${esc(e.locais.join(', '))}, que você digitou.</span>` : ''}</span>
  <span class="fazer">${e.nova ? `<button class="lk" data-f-instalar="${esc(e.pacote)}" data-de="${esc(e.repositorio)}">Atualizar para a ${esc(e.nova)}</button>` : ''}${e.volta ? `<button class="lk" data-f-voltar="${esc(e.pacote)}">Voltar para a ${esc(e.volta)}</button>` : ''}${!f.paginas ? '' : webview(e.fontes[0].id, 'lk')}${e.entrou ? `<button class="lk" data-f-sair="${esc(e.pacote)}">Esquecer sessão</button>` : ''}<button class="lk" data-f-tirar="${esc(e.pacote)}">Tirar</button></span></li>`;

// prévia e relatório de migração de um site do navegador para uma extensão instalada
const previaMigrar = (m, opcoes) => `<div class="f-visto" id="f-migrar-previa"><h3 class="sub">Migrar ${esc(m.site.nome)} para ${esc(m.destino.nome)}</h3>
  ${opcoes.length > 1 ? `<label>Extensão de destino <select class="sel" data-f-migrar-dest="${esc(m.site.chave)}">${opcoes.map(x => `<option value="${esc(x.fonte)}"${x.fonte === m.destino.fonte ? ' selected' : ''}>${esc(x.nome)} (${esc(x.versao)})</option>`).join('')}</select></label>` : `<p class="nota">Destino: <b>${esc(m.destino.nome)}</b> ${esc(m.destino.versao)}</p>`}
  <p class="ap">${pl(m.total, 'obra vinculada', 'obras vinculadas')} a ${esc(m.site.dominio)}:</p>
  <ul class="poucas">
    <li><span>Conversão direta pelo endereço salvo (sem rede)</span><b>${n(m.diretas)}</b></li>
    <li><span>Busca automática na extensão (fallback)</span><b>${n(m.busca)}</b></li>
    <li><span>Já vinculadas à extensão de destino</span><b>${n(m.ja_na_extensao)}</b></li>
  </ul>
  ${m.amostra_busca.length ? `<details class="nota f-uma"><summary>Obras que vão para busca na extensão (${n(m.busca)})</summary>${m.amostra_busca.map(x => `<span class="f-uma"><a class="lk" href="#/serie/${encodeURIComponent(x.id)}">${esc(x.nome)}</a></span>`).join('')}${m.busca > m.amostra_busca.length ? `<span class="f-uma">… e mais ${n(m.busca - m.amostra_busca.length)}.</span>` : ''}</details>` : ''}
  ${m.busca ? `<label class="marca-se"><input type="checkbox" data-f-migrar-op="usar_busca"${v.migrarOp.usar_busca ? ' checked' : ''}> Tentar achar na extensão as obras sem conversão direta</label>` : ''}
  <label class="marca-se"><input type="checkbox" data-f-migrar-op="remover_antigo"${v.migrarOp.remover_antigo ? ' checked' : ''}> Remover vínculo antigo do site do navegador nas obras migradas</label>
  <p class="ler nota">Antes de alterar qualquer dado, a Estante cria uma cópia de segurança do banco SQLite. Todos os capítulos lidos, ponto onde parou, status, capas e histórico são preservados integralmente; obras pendentes mantêm o vínculo antigo.</p>
  <div class="fazer"><button class="bt" data-f-migrar-ir>Confirmar migração (com backup)</button><button class="lk" data-f-migrar-nao>Cancelar</button></div></div>`;

const relatorioMigrar = r => `<div class="f-visto" id="f-migrar-fim"><h3 class="sub">Migração concluída: ${esc(r.site)} → ${esc(r.destino)}</h3>
  ${r.backup ? `<p class="nota">Cópia de segurança criada: <span class="cam">${esc(r.backup)}</span></p>` : ''}
  <ul class="poucas">
    <li><span>Migradas diretamente</span><b>${n(r.migradas_diretas)}</b></li>
    <li><span>Migradas por busca na extensão</span><b>${n(r.migradas_busca)}</b></li>
    <li><span>Já estavam na extensão</span><b>${n(r.ja_estavam)}</b></li>
    <li><span>Vínculos antigos removidos</span><b>${n(r.removidos_antigos)}</b></li>
    <li><span>Pendentes (mantidas no site antigo)</span><b>${n(r.pendentes.length)}</b></li>
  </ul>
  ${r.erro_fonte ? `<p class="erro" role="alert">${esc(r.erro_fonte.frase)} ${jeito(r.erro_fonte.codigo, r.erro_fonte.fonte, 'lk')}</p>` : ''}
  ${r.pendentes.length ? `<details class="nota f-uma" open><summary>Obras não migradas (${n(r.pendentes.length)})</summary>${r.pendentes.map(x => `<span class="f-uma"><a class="lk" href="#/serie/${encodeURIComponent(x.id)}">${esc(x.nome)}</a> — ${esc(x.motivo)}</span>`).join('')}</details>` : '<p class="ap">Todas as obras foram migradas sem pendências.</p>'}
  <div class="fazer"><button class="lk" data-f-migrar-fechar>Fechar relatório</button></div></div>`;

// o que a pessoa lê direto nos sites: quem conta para a Estante é a extensão do navegador
const noNavegador = d => `<section class="sec" id="f-nav"><div class="cab"><h2 class="sub">Sites que você lê no navegador</h2></div>
  <p class="ler ap">Com a extensão da Estante no navegador, o capítulo que você abre nestes sites é marcado sozinho, com o lugar onde parou.</p>
  <p class="ap" role="status">${d.nova ? `A extensão do navegador é a ${esc(d.versao)}, e já existe a ${esc(d.nova)}. Na página de extensões do navegador, clique em Recarregar.` : d.vista ? `Extensão ${esc(d.versao || '')} ligada. Ela falou com a Estante ${esc(dia(d.vista))}.` : d.versao ? 'A extensão ainda não falou com a Estante desde que ela abriu.' : 'A extensão ainda não está no navegador. Na página de extensões dele, ligue o modo de desenvolvedor, escolha “Carregar sem compactação” e aponte para a pasta da extensão.'}
    ${d.pasta ? '<button class="lk" data-f-nav="pasta">Abrir a pasta da extensão</button>' : ''}</p>
  ${d.sites.length ? `<ul class="linhas">${d.sites.map(s => `<li class="fonte"><span><b>${esc(s.nome)}</b> <span class="ap">${esc(s.dominio)}, ${s.obras ? pl(s.obras, 'obra', 'obras') : 'nenhuma obra ainda'}</span></span>
    <span class="fazer">${s.obras && s.compativeis?.length ? `<button class="lk" data-f-migrar="${esc(s.chave)}" data-fonte="${esc(s.compativeis[0].fonte)}">Migrar para ${esc(s.compativeis[0].nome)}</button>` : ''}${s.lista ? `<button class="lk" data-f-nav="lista" data-site="${esc(s.chave)}">Ligar pela minha lista de lá</button>` : ''}${s.busca ? `<button class="lk" data-f-nav="busca" data-site="${esc(s.chave)}">Procurar lá as obras sem fonte</button>` : ''}<button class="lk" data-f-nav="tirar" data-site="${esc(s.chave)}" aria-label="Tirar ${esc(s.nome)}">Tirar</button></span></li>`).join('')}</ul>` : ''}
  ${v.migrar ? previaMigrar(v.migrar, d.sites.find(s => s.chave === v.migrar.site.chave)?.compativeis || [v.migrar.destino]) : ''}
  ${v.migrou ? relatorioMigrar(v.migrou) : ''}
  ${d.sites.length > 1 ? `<label class="f-pref">Abrir os capítulos de preferência no <select class="sel" data-f-pref><option value="">site principal de cada obra</option>${d.sites.map(s => `<option value="${esc(s.chave)}"${s.chave === d.preferido ? ' selected' : ''}>${esc(s.nome)}</option>`).join('')}</select></label>` : ''}
  <form class="f-linha" data-f="site"><label for="f-site">Endereço do site</label><input id="f-site" type="text" required placeholder="exemplo.com" autocomplete="off" spellcheck="false"><button class="bt vaz">Acrescentar</button></form>
  ${d.sites.length ? '<form class="f-linha" data-f="link"><label for="f-link">Marcar como lido pelo endereço do capítulo</label><input id="f-link" type="text" required placeholder="https://" autocomplete="off" spellcheck="false"><button class="bt vaz">Marcar</button></form>' : ''}</section>`;

const baixarMotor = a => a.agora === 'motor' ? `<p class="ap" role="status">Baixando o motor: ${a.parte}%.</p>` : (a.erro ? `<p class="erro" role="alert">${esc(a.erro)}</p>` : '')
  + (a.motor ? `<div class="fazer"><button class="bt vaz" data-f-pegar-motor>Baixar o motor (${n(Math.round(a.motor / 1e6))} MB)</button></div><p class="nota f-java">Vem com um Java só da Estante, na pasta dela. Se o computador já tem um Java, ele não muda.</p>` : '');

T.fontes = async () => {
  const f = await api('/api/fontes');
  const aviso = f.motor === 'ausente' ? '<p class="erro" role="alert">O motor das extensões não está neste computador. Dá para ver os repositórios, mas não instalar nem usar as fontes.</p>' + baixarMotor(await api('/api/atualizacao'))
    : f.motor === 'parado' ? '<p class="erro" role="alert">O motor das extensões parou três vezes seguidas, e a Estante deixou ele desligado.</p><div class="fazer"><button class="bt vaz" data-f-motor>Ligar de novo</button></div>' : '';
  const minhas = f.proprias.map(p => `<li class="fonte"><span><b><a class="lk" href="${ir('fonte', p.id)}">${esc(p.nome)}</a></b> <span class="ap">${esc(idioma(p.idioma))}</span>${p.pastas ? p.pastas.map(x => `<span class="f-uma nota cam">${esc(x.caminho)}${x.existe ? '' : ' <span class="erro">não está no lugar</span>'} <button class="lk" data-f-pasta-tirar="${esc(x.caminho)}" aria-label="Deixar de acompanhar ${esc(x.caminho)}">Tirar</button></span>`).join('') || '<span class="nota f-uma">CBZ, ZIP, CBR, 7z, PDF e pastas com imagens. Nenhuma pasta escolhida.</span>' : ''}</span>${p.pastas ? '<span class="fazer"><button class="lk" data-f-pasta>Acompanhar uma pasta</button></span>' : p.webview ? `<span class="fazer">${webview(p.id, 'lk')}</span>` : ''}</li>`).join('');
  const novos = await api('/api/biblioteca/novos'), nav = await api('/api/navegador');
  return `<div class="cab-pag"><div><h1 class="pag">Fontes</h1><p class="ap">De onde vêm as obras para ler. Você escolhe os repositórios; a Estante não traz nenhum.</p></div><a class="lk" href="#/procurar">Procurar uma obra</a>${volta('#/leitura', 'Leitura')}</div>${aviso}
  <section class="sec"><h2 class="sub">Capítulos novos</h2><p class="ler ap">Com a Estante aberta, ela olha as fontes ligadas às suas obras, uma de cada vez, perto de quando cada obra costuma lançar. Das que você lê nos sites, quem conta é o MangaUpdates.</p>
    <label>Procurar <select class="sel" data-f-novos>${[[0, 'só quando eu pedir'], [6, 'a cada 6 horas'], [12, 'a cada 12 horas'], [24, 'uma vez por dia']].map(([k, t]) => `<option value="${k}"${novos.horas === k ? ' selected' : ''}>${t}</option>`).join('')}</select></label> <button class="lk" data-f-ja>Procurar agora</button>${novos.conta ? `<p class="ap" role="status">Olhando agora: ${novos.conta[0] + 1} de ${novos.conta[1]}</p>` : ''}</section>
  <section class="sec"><div class="cab"><h2 class="sub">Da própria Estante</h2></div><ul class="linhas">${minhas}</ul></section>
  ${noNavegador(nav)}
  <section class="sec"><div class="cab"><h2 class="sub">Extensões instaladas</h2></div>${f.extensoes.length ? `<ul class="linhas">${f.extensoes.map(extensao(f)).join('')}</ul>` : `<p class="ap">Nenhuma ainda. ${f.repositorios.length ? 'Escolha num dos repositórios abaixo.' : 'Comece adicionando um repositório.'}</p>`}</section>
  <section class="sec"><div class="cab"><h2 class="sub">Repositórios</h2></div>${f.repositorios.length ? `<ul class="linhas">${f.repositorios.map(r => `<li class="fonte"><span><b>${esc(r.nome)}</b><br><span class="nota cam">${esc(r.endereco)}</span></span>
    <span class="fazer"><a class="lk" href="${ir('repositorio', r.endereco)}">Ver extensões</a><button class="lk" data-f-reler="${esc(r.endereco)}">Atualizar lista</button><button class="lk" data-f-largar="${esc(r.endereco)}">Tirar</button></span></li>`).join('')}</ul>` : ''}
    <form class="f-linha" data-f="olhar"><label for="f-end">Endereço do repositório</label><input id="f-end" data-v="endereco" type="url" required value="${esc(v.endereco)}" placeholder="https://" autocomplete="off" spellcheck="false"><button class="bt vaz">Ver o que tem</button></form>
    ${v.erro ? `<p class="erro" role="alert">${esc(v.erro)}</p>` : ''}${v.visto ? olhado(v.visto) : ''}</section>`;
};

T.repositorio = async (e, id) => {
  const [url] = JSON.parse(id), q = new URLSearchParams({endereco: url, texto: v.texto, idioma: v.idioma, adultas: v.adultas ? '1' : ''}), d = await api('/api/fontes/disponiveis?' + q);
  return `<div class="cab-pag"><div><h1 class="pag">Extensões do repositório</h1><p class="ap cam">${esc(url)}</p></div>${volta('#/fontes', 'Fontes')}</div>
  <form class="f-linha" data-f="filtrar"><label for="f-txt">Nome da extensão ou do site</label><input id="f-txt" data-v="texto" type="search" value="${esc(v.texto)}" autocomplete="off" spellcheck="false"><button class="bt vaz">Procurar</button>
    <label class="so-leitor" for="f-idi">Idioma</label><select id="f-idi" data-v="idioma"><option value="">Todos os idiomas</option>${d.idiomas.map(i => [i, idioma(i)]).sort((a, b) => a[1].localeCompare(b[1])).map(([i, t]) => `<option value="${esc(i)}"${i === v.idioma ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>
    <label class="f-se"><input type="checkbox" data-v="adultas"${v.adultas ? ' checked' : ''}> Mostrar também as só para adultos</label></form>
  <p class="ap" role="status">${pl(d.total, 'extensão', 'extensões')}${d.total > d.lista.length ? `. Estas são as primeiras ${n(d.lista.length)}: procure pelo nome para achar as outras` : ''}</p>
  <ul class="linhas">${d.lista.map(x => `<li class="fonte"><span><b>${esc(x.nome)}</b> <span class="ap">${esc(x.versao)}, ${esc(x.idiomas.map(idioma).join(', '))}${CONTEUDO[x.conteudo] ? ', ' + CONTEUDO[x.conteudo] : ''}</span>${x.impede ? `<span class="nota f-uma">${esc(x.impede)}</span>` : ''}</span>
    ${x.impede ? '' : x.instalada === x.versao ? '<span class="ap">Instalada</span>' : `<button class="lk" data-f-instalar="${esc(x.pacote)}" data-de="${esc(url)}">${x.instalada ? 'Atualizar' : 'Instalar'}</button>`}</li>`).join('')}</ul>`;
};

/* ---------- uma fonte ---------- */
const campo = (c, i) => {
  const id = `f-c${i}`, r = c.resumo ? `<span class="nota">${esc(c.resumo)}</span>` : '', a = `id="${id}" data-chave="${esc(c.chave)}" data-tipo="${esc(c.tipo)}"${c.ligado === false ? ' disabled' : ''}`;
  if (c.tipo === 'nota') return `<p class="ap"><b>${esc(c.titulo)}</b> ${r}</p>`;
  if (c.tipo === 'sim') return `<label class="marca-se"><input type="checkbox" ${a}${c.valor ? ' checked' : ''}> ${esc(c.titulo)}</label>${r}`;
  if (c.tipo === 'escolha' || c.tipo === 'varias') return `<label for="${id}">${esc(c.titulo)}${r}</label><select ${a}${c.tipo === 'varias' ? ' multiple' : ''}>${(c.opcoes || []).map(([k, t]) => `<option value="${esc(k)}"${[].concat(c.valor ?? []).includes(k) ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
  return `<label for="${id}">${esc(c.titulo)}${r}</label><input ${a} type="${c.tipo === 'senha' ? 'password' : 'text'}" autocomplete="off" spellcheck="false" value="${esc(c.valor)}" placeholder="${c.tipo === 'senha' && c.preenchido ? 'Guardada. Escreva para trocar' : ''}">`;
};
T.fonte = async (e, id) => {
  const [fid] = JSON.parse(id), f = await fonteDe(fid);
  if (!f) return `<div class="vazio"><h1 class="tit">Esta fonte não está instalada.</h1><a class="bt vaz" href="#/fontes">Ver as fontes</a></div>`;
  const b = v.busca[fid] ||= {texto: '', digitado: '', pagina: 1}, chave = JSON.stringify(['busca', fid, b.texto, b.pagina]);
  const cabeca = `<div class="cab-pag"><div><h1 class="pag">${esc(f.nome)}</h1><p class="ap">${esc(idioma(f.idioma))}</p></div>${f.ext || f.webview ? webview(fid, 'lk') : ''}${f.campos ? `<button class="lk" data-f-ajustes="${esc(fid)}" aria-expanded="${v.ajuste === fid}">Ajustes desta fonte</button>` : ''}${volta('#/fontes', 'Fontes')}</div>`;
  let ajustes = '';
  if (v.ajuste === fid) {
    const c = await uma('campos' + fid, () => api(de(fid, 'campos')));
    ajustes = c.erro ? naoDeu('campos' + fid, c) : `<form class="f-ajustes" data-f="ajustar" data-fonte="${esc(fid)}">${c.certo.map(campo).join('')}<p class="nota">Senhas ficam protegidas pelo Windows, neste computador.</p><div class="fazer"><button class="bt">Guardar</button></div></form>`;
  }
  const r = v.ajuste === fid ? null : await uma(chave, () => api(de(fid, 'buscar'), {metodo: 'POST', corpo: {texto: b.texto, pagina: b.pagina}}));
  return `${cabeca}${ajustes}${r ? `<form class="f-linha" data-f="buscar" data-fonte="${esc(fid)}"><label for="f-q">Procurar nesta fonte</label><input id="f-q" data-b="${esc(fid)}" type="search" value="${esc(b.digitado)}" autocomplete="off" spellcheck="false"><button class="bt">Procurar</button></form>
  ${r.erro ? naoDeu(chave, r) : `<h2 class="sub f-tit">${b.texto ? `Resultados para “${esc(b.texto)}”` : fid === 'pc' ? 'O que há nas suas pastas' : 'As mais lidas da fonte'}</h2>${r.certo.obras.length ? `<div class="grade-capas">${r.certo.obras.map(o => `<a class="item" href="${ir('nafonte', fid, {url: o.url, titulo: o.titulo, capa: o.capa, memo: o.memo})}"><span class="capa" style="--pp:7/10">${o.capa ? `<img src="${esc(imagem(fid, '', o.capa, true))}" alt="" loading="lazy" decoding="async">` : ''}</span><span class="n">${esc(o.titulo)}</span></a>`).join('')}</div>` : '<p class="ap">A fonte não achou nada com esse nome.</p>'}
  <div class="fazer f-pag">${b.pagina > 1 ? `<button class="lk" data-f-pagina="${b.pagina - 1}" data-fonte="${esc(fid)}">Página anterior</button>` : ''}${r.certo.mais ? `<button class="lk" data-f-pagina="${b.pagina + 1}" data-fonte="${esc(fid)}">Próxima página</button>` : ''}</div>`}` : ''}`;
};

// guardar uma obra: já há outra com este nome? ler: o capítulo que abre logo depois
const mesma = (dados, par, ler = '') => `<div><p><b>Já há na estante uma obra com este nome.</b> É a mesma?</p><div class="fazer">${par.map(p => `<button class="bt vaz" data-f-guardar="${dados}"${ler} data-ligar="${esc(p.id)}">É a mesma: ligar a ${esc(p.nome)}</button>`).join('')}<button class="lk" data-f-guardar="${dados}"${ler} data-nova="1">Não, guardar separada</button></div></div>`;
const onde = (fonte, obra, capitulo) => api('/api/leitura/onde?' + new URLSearchParams({fonte, chave: obra.url, ...(capitulo ? {capitulo} : {})}));
T.nafonte = async (e, id) => {
  const [fid, obra, para = null] = JSON.parse(id), chave = JSON.stringify(['obra', fid, obra.url]), r = await uma(chave, () => api(de(fid, 'obra'), {metodo: 'POST', corpo: {obra}}));
  const cabeca = (t, url = '') => `<div class="cab-pag"><h1 class="pag">${esc(t)}</h1>${fid !== 'pc' ? webview(fid, 'lk', 'Abrir no WebView', url) : ''}${volta(para ? ir('procurar', para.nome, para) : ir('fonte', fid), para ? 'Voltar para a procura' : 'Voltar para a fonte')}</div>`;
  if (r.erro) return cabeca(obra.titulo) + naoDeu(chave, r);
  const {id: tem} = await onde(fid, obra), dados = esc(JSON.stringify([fid, obra])), par = v.parecidas?.url === obra.url && !tem ? v.parecidas.lista : null;
  const guardar = tem ? `<a class="bt vaz" href="#/serie/${encodeURIComponent(tem)}">Ver na estante</a>` : para ? `<button class="bt" data-f-guardar="${dados}" data-ligar="${esc(para.id)}">É a mesma: ligar a ${esc(para.nome)}</button><button class="lk" data-f-guardar="${dados}" data-nova="1">Guardar separada</button>` : par ? mesma(dados, par) : `<button class="bt" data-f-guardar="${dados}">Guardar na estante</button>`;
  const o = r.certo.obra, cs = r.certo.capitulos || [], capa = o.capa || obra.capa;
  return `${cabeca(o.titulo || obra.titulo, r.certo.endereco || '')}<div class="f-obra"><div><span class="capa" style="--pp:7/10">${capa ? `<img src="${esc(imagem(fid, '', capa, true))}" alt="">` : ''}</span></div><div>${o.descricao ? `<p class="ler">${esc(o.descricao)}</p>` : ''}
    ${ficha([['Autoria', o.autor], ['Arte', o.artista !== o.autor && o.artista], ['Publicação', o.situacao], ['Gêneros', (o.generos || []).join(', ')]].map(([k, x]) => [k, x && esc(x)]))}<div class="fazer f-guardar">${guardar}</div></div></div>
  <section class="sec"><div class="cab"><h2 class="sub">${pl(cs.length, 'capítulo', 'capítulos')}</h2></div><p class="ap">${tem ? 'Esta obra está na sua estante: abra por lá para ler.' : 'Para ler, guarde a obra na estante. Aqui dá para ver a primeira página de cada capítulo.'}</p>
  <ul class="poucas f-caps">${cs.slice(0, 300).map(c => `<li>${c.trancado ? `<span class="ap">${esc(c.nome)}, trancado na fonte</span>` : `<a class="lk" href="${ir('amostra', fid, {url: c.url, nome: c.nome, numero: c.numero, memo: c.memo}, obra)}">${esc(c.nome || 'Capítulo ' + cap(c.numero))}</a>`}<span class="ap">${c.data ? dia(c.data / 1000) : ''}</span></li>`).join('')}</ul>${cs.length > 300 ? `<p class="ap">Mostrando 300 de ${n(cs.length)}.</p>` : ''}</section>`;
};

T.amostra = async (e, id) => {
  const [fid, c, obra] = JSON.parse(id), chave = JSON.stringify(['paginas', fid, c.url]), r = await uma(chave, () => api(de(fid, 'paginas'), {metodo: 'POST', corpo: {capitulo: c}}));
  const cabeca = `<div class="cab-pag"><div><h1 class="pag">${esc(c.nome || 'Capítulo')}</h1><p class="ap">${esc(obra.titulo)}</p></div>${volta(obra.serie ? '#/serie/' + encodeURIComponent(obra.serie) : ir('nafonte', fid, obra), 'Voltar para a obra')}</div>`;
  if (r.erro) return cabeca + naoDeu(chave, r);
  if (!r.certo.length) return `${cabeca}<p class="ap">A fonte não mandou nenhuma página deste capítulo.</p>`;
  const {id: tem, cap: k} = await onde(fid, obra, c.url), par = v.parecidas?.url === obra.url && !tem ? v.parecidas.lista : null, dados = esc(JSON.stringify([fid, obra])), ler = ` data-ler="${esc(c.url)}"`;
  const fazer = tem ? `<a class="bt" href="${k ? '#/ler/' + k : '#/serie/' + encodeURIComponent(tem)}">${k ? 'Ler este capítulo' : 'Ver na estante'}</a>` : par ? mesma(dados, par, ler) : `<button class="bt" data-f-guardar="${dados}"${ler}>Guardar e ler</button>`;
  return `${cabeca}<p class="ap">${r.certo.length > 1 ? `Página 1 de ${n(r.certo.length)}. Isto é só uma amostra: ${tem ? 'a obra já está na sua estante, e lá o capítulo abre inteiro.' : 'para ler o capítulo inteiro, guarde a obra na estante.'}` : 'Este capítulo tem uma página só.'}</p><div class="fazer f-guardar">${fazer}</div><img class="f-pagina" src="${esc(imagem(fid, r.certo[0].url, r.certo[0].imagem))}" alt="Página 1"><p class="erro" role="alert" hidden>Esta página não abriu.</p>`;
};

/* ---------- cliques e formulários ---------- */
const mandar = (fim, corpo, metodo = 'POST') => api('/api/fontes' + fim, {metodo, corpo});
export async function clique(b, redesenha) {
  const d = b.dataset, faz = async (diz, f) => {
    const antes = b.textContent;
    b.disabled = true;
    if (diz) b.textContent = diz;
    try { await f(); await redesenha(); } catch (x) { recado(x.message); } finally { b.disabled = false; if (diz) b.textContent = antes; }
  };
  if ('fPor' in d) await faz('Adicionando…', async () => { await mandar('/repositorio', {endereco: v.visto.endereco, chave: v.visto.chave}); Object.assign(v, {visto: null, endereco: ''}); recado('Repositório adicionado.'); });
  else if ('fDesistir' in d) { v.visto = null; await redesenha(); }
  else if (d.fReler) await faz('Lendo…', async () => { await mandar('/repositorio/reler', {endereco: d.fReler}); recado('Lista atualizada.'); });
  else if (d.fLargar) await faz('', async () => { await mandar('/repositorio', {endereco: d.fLargar}, 'DELETE'); recado('Repositório tirado. As extensões instaladas continuam.'); });
  else if (d.fInstalar) await faz('Instalando…', async () => { await mandar('/extensao', {endereco: d.de, pacote: d.fInstalar}); lidas.clear(); recado('Extensão instalada.'); });
  else if (d.fVoltar) await faz('', async () => { await mandar('/extensao/voltar', {pacote: d.fVoltar}); lidas.clear(); recado('Voltou para a versão anterior.'); });
  else if (d.fSair) await faz('', async () => { await mandar('/extensao/esquecer', {pacote: d.fSair}); lidas.clear(); recado('Sessão esquecida neste computador.'); });
  else if (d.fTirar) await faz('', async () => { await mandar('/extensao', {pacote: d.fTirar}, 'DELETE'); lidas.clear(); recado('Extensão tirada, com os ajustes dela.'); });
  else if (d.fGuardar) await faz('Guardando…', async () => {
    const [fonte, obra] = JSON.parse(d.fGuardar), r = await api('/api/leitura/obras', {metodo: 'POST', corpo: {fonte, obra, ligar: d.ligar, nova: !!d.nova}});
    if (r.parecidas) { v.parecidas = {url: obra.url, lista: r.parecidas}; return; }
    v.parecidas = null;
    const k = d.ler && (await onde(fonte, obra, d.ler)).cap;
    location.hash = k ? '#/ler/' + k : '#/serie/' + encodeURIComponent(r.id);
    recado(r.confirmar ? 'Obra ligada. As fontes contam os capítulos de jeitos diferentes, então eles ficaram separados.' : d.ligar ? 'Obra ligada a esta fonte.' : 'Obra guardada na estante.');
  });
  else if ('fPasta' in d) await faz('Escolha na janela…', async () => { const r = await api('/api/leitura/pastas', {metodo: 'POST'}); lidas.clear(); if (!r.desistiu) recado('Pasta acompanhada.'); });
  else if (d.fPastaTirar) await faz('', async () => { await api('/api/leitura/pastas', {metodo: 'DELETE', corpo: {caminho: d.fPastaTirar}}); lidas.clear(); recado('A Estante deixou de olhar essa pasta. O que você leu continua guardado.'); });
  else if (d.fMigrar) await faz('Analisando…', async () => { v.migrou = null; v.migrarOp = {usar_busca: true, remover_antigo: true}; v.migrar = await api('/api/navegador/migrar/previa', {metodo: 'POST', corpo: {site: d.fMigrar, fonte: d.fonte}}); });
  else if ('fMigrarIr' in d && v.migrar) await faz('Migrando…', async () => {
    const r = await api('/api/navegador/migrar', {metodo: 'POST', corpo: {site: v.migrar.site.chave, fonte: v.migrar.destino.fonte, usar_busca: v.migrarOp.usar_busca, remover_antigo: v.migrarOp.remover_antigo}});
    v.migrar = null;
    v.migrou = r;
    lidas.clear();
    const total = r.migradas_diretas + r.migradas_busca;
    recado(total ? `${pl(total, 'obra migrada', 'obras migradas')} para ${r.destino}.` : r.ja_estavam ? `Obras já vinculadas a ${r.destino} conferidas.` : 'Nenhuma obra foi migrada.');
  });
  else if ('fMigrarNao' in d) { v.migrar = null; await redesenha(); }
  else if ('fMigrarFechar' in d) { v.migrou = null; await redesenha(); }
  else if (d.fNav === 'tirar') await faz('', async () => { await api('/api/navegador/sites', {metodo: 'DELETE', corpo: {chave: d.site}}); recado('Site tirado. As obras e o que você leu nele continuam na estante.'); });
  else if (d.fNav) await faz('Abrindo…', async () => { await api('/api/navegador/abrir', {metodo: 'POST', corpo: {faz: d.fNav, site: d.site}}); if (d.fNav !== 'pasta') recado('O site abriu no navegador, e a extensão faz o resto lá. Deixe a página aberta até ela terminar.'); });
  else if ('fJa' in d) { recado('Procurando. Isto anda em segundo plano.'); try { await api('/api/biblioteca/novos/agora', {metodo: 'POST'}); } catch (x) { recado(x.message); } }  // antes do pedido: sem internet, a resposta vem na hora
  else if ('fPegarMotor' in d) await faz('Baixando…', () => api('/api/atualizacao/motor', {metodo: 'POST'}));
  else if ('fMotor' in d) await faz('', () => mandar('/motor/tentar'));
  else if (d.fDenovo) { lidas.delete(d.fDenovo); await faz('Tentando…', async () => {}); }
  else if (d.fAjustes) { v.ajuste = v.ajuste === d.fAjustes ? null : d.fAjustes; await redesenha('[data-f-ajustes]'); }
  else if (d.fPagina) { v.busca[d.fonte].pagina = +d.fPagina; await faz('Procurando…', async () => {}); $('main').scrollTop = 0; }
  else return false;
  return true;
}
const redesenhar = foco => document.dispatchEvent(new CustomEvent('redesenhar', {detail: foco}));
document.addEventListener('input', e => {
  const {v: k, b} = e.target.dataset || {};
  if (k && Object.hasOwn(v, k)) { v[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value; if (k === 'endereco') v.visto = null; if (k === 'idioma' || k === 'adultas') redesenhar(`[data-v="${k}"]`); }
  if (b) v.busca[b].digitado = e.target.value;
});
document.addEventListener('submit', async e => {
  const f = e.target, faz = f.dataset.f;
  if (!faz) return;
  e.preventDefault();
  const b = $('button', f), antes = b.textContent;
  b.disabled = true;
  b.textContent = {olhar: 'Olhando…', buscar: 'Procurando…', ajustar: 'Guardando…'}[faz] || antes;
  try {
    if (faz === 'olhar') { v.erro = ''; v.visto = null; try { v.visto = await mandar('/repositorio/olhar', {endereco: v.endereco}); } catch (x) { v.erro = x.message; } }
    if (faz === 'site') { await api('/api/navegador/sites', {metodo: 'POST', corpo: {endereco: $('input', f).value}}); recado('Site acrescentado. Se o navegador pedir, autorize a extensão a ler esse site: o pedido aparece no ícone dela.'); }
    if (faz === 'link') { const r = await api('/api/navegador/link', {metodo: 'POST', corpo: {url: $('input', f).value}}); recado(`${r.nome}: capítulo ${cap(+r.capitulo)} marcado como lido.`); }
    if (faz === 'buscar') { const x = v.busca[f.dataset.fonte]; x.texto = x.digitado.trim(); x.pagina = 1; }
    if (faz === 'ajustar') {
      const id = f.dataset.fonte, c = lidas.get('campos' + id).certo;
      for (const a of f.querySelectorAll('[data-chave]')) {
        const t = a.dataset.tipo, era = c.find(x => x.chave === a.dataset.chave)?.valor, x = t === 'sim' ? a.checked : t === 'varias' ? [...a.selectedOptions].map(o => o.value) : a.value;
        if (t === 'senha' ? x : JSON.stringify(x) !== JSON.stringify(era ?? (t === 'sim' ? false : t === 'varias' ? [] : ''))) await api(de(id, 'campos'), {metodo: 'PUT', corpo: {chave: a.dataset.chave, valor: x}});
      }
      lidas.clear();
      v.ajuste = null;
      recado('Ajustes guardados.');
    }
  } catch (x) { recado(x.message); if (faz === 'ajustar') lidas.delete('campos' + f.dataset.fonte); } finally { b.disabled = false; b.textContent = antes; }
  redesenhar(faz === 'buscar' ? '#f-q' : faz === 'filtrar' ? '#f-txt' : '');
});
// imagem que não veio: a capa fica lisa, a página avisa (o erro de uma imagem só é visto na descida)
document.addEventListener('error', e => { const i = e.target; if (i.matches?.('.f-pagina')) { i.hidden = true; i.nextElementSibling.hidden = false; } else if (i.matches?.('img[src^="/api/fontes/"]')) i.remove(); }, true);
document.addEventListener('change', async e => { if (!('fPref' in e.target.dataset)) return; e.target.blur(); try { await api('/api/navegador/preferido', {metodo: 'PUT', corpo: {chave: e.target.value}}); recado('Guardado.'); } catch (x) { recado(x.message); } });
document.addEventListener('change', async e => { if (!('fNovos' in e.target.dataset)) return; e.target.blur(); try { await api('/api/biblioteca/novos', {metodo: 'PUT', corpo: {horas: +e.target.value}}); recado('Guardado.'); } catch (x) { recado(x.message); } });
document.addEventListener('change', e => { const k = e.target.dataset?.fMigrarOp; if (k) v.migrarOp[k] = e.target.checked; });
document.addEventListener('change', async e => { const site = e.target.dataset?.fMigrarDest; if (!site) return; try { v.migrar = await api('/api/navegador/migrar/previa', {metodo: 'POST', corpo: {site, fonte: e.target.value}}); redesenhar(); } catch (x) { recado(x.message); } });
