// O que as telas da Leitura usam juntas: endereços, idiomas e imagens das fontes.
const IDIOMA = {all: 'vários', multi: 'vários', other: 'outros', '': ''}, nomes = new Intl.DisplayNames(['pt-BR'], {type: 'language'});
export const idioma = l => { if (l in IDIOMA) return IDIOMA[l]; try { return nomes.of(l); } catch { return l; } };
export const ir = (r, ...x) => `#/${r}/${encodeURIComponent(JSON.stringify(x))}`;
export const de = (fonte, fim) => `/api/fontes/${encodeURIComponent(fonte)}/${fim}`;
export const imagem = (fonte, url, img, capa) => de(fonte, 'imagem') + '?' + new URLSearchParams({url: url || '', imagem: img || '', ...(capa && {capa: 1})});
export const nota = (x, votos) => `${x.toLocaleString('pt-BR', {maximumFractionDigits: 1})}${votos ? `, com ${votos.toLocaleString('pt-BR')} votos` : ''}`;
