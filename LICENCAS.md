# Licenças e Créditos de Terceiros — Estante

A **Estante** é publicada sob a licença **MIT** ([LICENSE](LICENSE)).
O projeto utiliza e agradece os seguintes projetos, bibliotecas, fontes e serviços de terceiros:

## Componentes distribuídos no repositório ou no instalador

| Componente | Projeto / Autor | Licença | Onde está o texto da licença |
|---|---|---|---|
| **Python (portátil)** | Python Software Foundation (`python.org`) | PSF-2.0 | `python/LICENSE.txt` (no pacote instalado) |
| **Flask, Werkzeug, Jinja2, MarkupSafe, click, itsdangerous, psutil** | Pallets Projects / Giampaolo Rodola | BSD-3-Clause | `python/Lib/site-packages/<nome>.dist-info` |
| **blinker, six, winrt-runtime e winrt-Windows.\*** | respectivos autores | MIT | `python/Lib/site-packages/<nome>.dist-info` |
| **Pillow** | Jeffrey A. Clark & contribuidores | MIT-CMU | `python/Lib/site-packages/pillow-*.dist-info` |
| **pystray** | Moses Palmér | LGPL-3.0 | `python/Lib/site-packages/pystray-*.dist-info` (em arquivos soltos, substituível) |
| **Fontes Archivo e Literata** | Omnibus-Type / TypeTogether | SIL OFL 1.1 | `estante3/tela/letras/` |
| **Microsoft Edge WebView2 SDK** (`Microsoft.Web.WebView2.Core.dll`, `Microsoft.Web.WebView2.WinForms.dll`, `WebView2Loader.dll`) | Microsoft Corporation | Microsoft WebView2 SDK License | `estante3/leitura/webview2/LICENSE-WebView2.txt` |
| **Contratos de extensões (Mihon)** | [Mihon](https://github.com/mihonapp/mihon) | Apache-2.0 | `motor/licencas/Mihon-Apache-2.0.txt` (e cabeçalho em `motor/src/contrato/`) |
| **Microsoft Build of OpenJDK (Java 21 reduzido)** | Microsoft / OpenJDK (`github.com/microsoft/openjdk-jdk21u`) | GPL-2.0 com exceção de Classpath | `motor/java/legal` (no pacote instalado) |
| **Kotlin, kotlinx.serialization, kotlinx.coroutines, OkHttp, Okio, zstd-kmp, RxJava** | JetBrains / Square / ReactiveX / contribuidores | Apache-2.0 | `motor/licencas/` |
| **jsoup, Brotli, Injekt** | Jonathan Hedley / Google / Uygar Koç | MIT | `motor/LICENCAS.md` |

## Ferramentas externas integradas (baixadas sob demanda, não embutidas)

| Ferramenta | Projeto / Autor | Licença | Como a Estante integra |
|---|---|---|---|
| **Impulse** | [tweak-for-me/impulse](https://github.com/tweak-for-me/impulse) | GPL-3.0 | **Não é redistribuído no repositório nem no instalador.** Quando ativado, a Estante baixa o lançamento oficial diretamente do GitHub (com verificação SHA-256) para `%APPDATA%\Estante 3\impulse\Impulse.exe` e o executa como processo separado para trainers e tabelas do Cheat Engine. |
| **Extensões de leitura (Mihon)** | autores independentes | licença de cada extensão | A Estante não embute nem recomenda repositórios de extensões; o usuário adiciona os repositórios que escolher e cada extensão roda isolada em AppContainer do Windows. |

## Serviços e APIs consultados

Cada serviço é consultado apenas conforme a configuração do usuário e segundo os termos de uso de cada plataforma:
- **Jogos:** Steam, GOG, SteamGridDB (opcional, com chave própria) e catálogo público de trainers (`catalog.json`).
- **Leitura:** MangaUpdates, MyAnimeList, WeebCentral e fontes escolhidas pelo usuário.
- **Música:** MusicBrainz, LRCLIB e Genius (opcional, sob demanda).
