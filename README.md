# Estante

Organizador local para Windows que reúne em um só lugar os seus **Jogos**, **Leitura** (mangás, manhwas, HQs e arquivos locais) e **Música**.

Tudo roda localmente no seu computador (`127.0.0.1:8766`), sem servidor próprio, sem telemetria e sem conta obrigatória.

## O que tem na Estante

- **Jogos:** lê automaticamente (somente leitura) jogos instalados da Steam, Epic, GOG, EA, Ubisoft, Battle.net e Xbox, acompanha pastas locais, registra tempo jogado e sessões, busca capas/metadados e integra nativamente o **[Impulse](https://github.com/tweak-for-me/impulse)** (com atualização automática) para trainers e tabelas do Cheat Engine.
- **Leitura:** biblioteca completa com leitor próprio (tira longa, página única ou dupla), downloads em CBZ, arquivos locais (pastas, CBZ, CBR, 7z e PDF), sincronização bidirecional com MangaUpdates e MyAnimeList, extensão de navegador (Manifest V3), **motor de extensões compatível com Mihon** rodando isolado em AppContainer + Job Object no Windows (`motor/`) e **WebView2 nativo** manual com sessões protegidas por DPAPI.
- **Música:** acompanha o que está tocando no Windows (WinRT), busca letras (LRCLIB / Genius) e metadados de discos (MusicBrainz) e mantém histórico local.
- **Modo TV, Hoje, Arquivo e Busca global (`Ctrl+K`)** em interface web leve com tema claro/escuro.

## Estrutura do repositório

- `Estante3.pyw` — ponto de entrada desktop (servidor local, janela app e ícone na bandeja).
- `estante3/` — backend Python (Flask, SQLite, Pillow, psutil, pystray, WinRT, DPAPI), host nativo WebView2 (`estante3/leitura/webview2/`) e frontend SPA (`estante3/tela/`).
- `motor/` — motor de extensões em Kotlin/JVM 21 compatível com o contrato Mihon (`extensionLib 1.6`), compilado com `motor/montar.py`.
- `extensao/` — extensão Manifest V3 para Edge/Chrome para sincronizar leitura feita diretamente no navegador.
- `empacotar/` — scripts de empacotamento portátil e instalador Windows (`instalador.cs`).
- `testes/` — suíte automatizada completa (`python testes/todos.py`).

## Como executar em desenvolvimento

```powershell
# Isolar dos dados reais (opcional, recomendado em desenvolvimento)
$env:ESTANTE3_DATA = "$env:TEMP\estante-dev"
python Estante3.pyw
```

### Compilar o Motor Kotlin

```powershell
python motor/montar.py
```

### Rodar os testes

```powershell
$env:PYTHONIOENCODING = "utf-8"
python testes/todos.py
```

### Empacotar o instalador Windows

```powershell
python empacotar/empacotar.py
```

## Créditos e Licenças de Terceiros

A Estante é distribuída sob a licença **MIT** ([LICENSE](LICENSE)).
O projeto só existe graças aos projetos e bibliotecas abertas que o apoiam — veja a lista completa em [LICENCAS.md](LICENCAS.md):

- **[Impulse](https://github.com/tweak-for-me/impulse)** (GPL-3.0) — cliente alternativo de trainers e tabelas do Cheat Engine, baixado sob demanda das releases oficiais e executado como processo separado.
- **[Mihon](https://github.com/mihonapp/mihon)** (Apache-2.0) — contrato de extensões de leitura usado em `motor/src/contrato/`.
- **Microsoft Edge WebView2 SDK** — janela WebView2 nativa isolada para verificação manual e login de fontes (`estante3/leitura/webview2/LICENSE-WebView2.txt`).
- **Python** (PSF-2.0), **Flask / Werkzeug / Jinja2 / psutil** (BSD-3-Clause), **Pillow** (MIT-CMU), **pystray** (LGPL-3.0), **winrt** (MIT).
- **Microsoft Build of OpenJDK** (GPL-2.0 com exceção Classpath), **Kotlin / kotlinx / OkHttp / Okio / zstd-kmp / RxJava** (Apache-2.0), **jsoup / Brotli / Injekt** (MIT).
- **Archivo & Literata** (SIL OFL 1.1) — tipografia da interface.
- **Serviços consultados:** Steam, GOG, SteamGridDB, MangaUpdates, MyAnimeList, WeebCentral, MusicBrainz, LRCLIB e Genius.

Detalhes de privacidade em [PRIVACIDADE.md](PRIVACIDADE.md).
