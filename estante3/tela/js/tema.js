// Roda antes de desenhar a página, para ela já abrir na cor certa. A escolha vem escrita pelo programa em data-escolha.
(() => {
  const raiz = document.documentElement, escuro = matchMedia('(prefers-color-scheme: dark)');
  window.aplicarTema = escolha => {
    if (escolha) raiz.dataset.escolha = escolha;
    const e = raiz.dataset.escolha;
    raiz.dataset.tema = e === 'sistema' ? (escuro.matches ? 'escuro' : 'claro') : e;
  };
  escuro.addEventListener('change', () => window.aplicarTema());
  window.aplicarTema();
})();
