# Desinstala a Estante 3 instalada pelo Instalar-Estante-3.exe (chamado por Configurações > Aplicativos).
# Apaga o programa e os atalhos. Os seus dados (%APPDATA%\Estante 3) ficam, para o caso de instalar de novo.
Add-Type -AssemblyName System.Windows.Forms
$base = Split-Path -Parent (Split-Path -Parent $PSCommandPath)

# Só desinstala uma Estante 3 posta pelo instalador (...\Estante 3\app, \python e \motor). Rodado de qualquer outro
# lugar (a pasta do projeto, por exemplo), para sem apagar nada.
function EhInstalacao($base, $script) {
  if ((Split-Path -Leaf (Split-Path -Parent $script)) -ne 'app') { return $false }
  if (-not (Test-Path -LiteralPath (Join-Path $base 'python\pythonw.exe'))) { return $false }
  if (-not (Test-Path -LiteralPath (Join-Path $base 'app\Estante3.pyw'))) { return $false }
  if ((Test-Path -LiteralPath (Join-Path $base '.git')) -or (Test-Path -LiteralPath (Join-Path $base 'app\.git'))) { return $false }
  return $true
}
# Apaga só o que a Estante pôs na pasta dela; a pasta em si sai se ficar vazia.
function ApagarPrograma($base) {
  foreach ($nome in @('app', 'python', 'motor', 'app-anterior', 'python-anterior', 'motor-anterior', 'nova', 'instalando', 'atualizar.ps1', 'atualizar.comecou', 'atualizacao.log')) {
    $alvo = Join-Path $base $nome
    if (Test-Path -LiteralPath $alvo) { Remove-Item -LiteralPath $alvo -Recurse -Force -ErrorAction SilentlyContinue }
  }
  if (-not (Get-ChildItem -LiteralPath $base -Force -ErrorAction SilentlyContinue)) { Remove-Item -LiteralPath $base -Force -ErrorAction SilentlyContinue }
}

if (-not (EhInstalacao $base $PSCommandPath)) {
  [Windows.Forms.MessageBox]::Show('Este arquivo só desinstala a Estante instalada pelo Instalar-Estante-3.exe. Nada foi apagado.', 'Estante 3') | Out-Null
  exit 1
}
$aberta = $false
try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 8766); $aberta = $c.Connected; $c.Close() } catch {}
if ($aberta) {
  [Windows.Forms.MessageBox]::Show('A Estante 3 está aberta. Feche ela antes (ícone perto do relógio > Fechar) e desinstale de novo.', 'Estante 3') | Out-Null
  exit 1
}
$r = [Windows.Forms.MessageBox]::Show("Desinstalar a Estante 3?`n`nO programa sai deste computador. Seus jogos, séries e configurações continuam guardados em $env:APPDATA\Estante 3, caso você instale de novo; se quiser, apague essa pasta depois.", 'Desinstalar a Estante 3', 'OKCancel', 'Question')
if ($r -ne 'OK') { exit 0 }
# "Estante" é o nome de quem veio da Estante 2, trocada no mesmo lugar. Só sai o que aponta para esta instalação: a outra pode existir ao lado.
$sh = New-Object -ComObject WScript.Shell
foreach ($nome in @('Estante 3', 'Estante')) {
  foreach ($pasta in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
    $atalho = Join-Path $pasta "$nome.lnk"
    if ((Test-Path -LiteralPath $atalho) -and $sh.CreateShortcut($atalho).TargetPath -eq (Join-Path $base 'python\pythonw.exe')) { Remove-Item -LiteralPath $atalho -ErrorAction SilentlyContinue }
  }
  $reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\' + $nome.Replace(' ', '')
  if ((Test-Path $reg) -and (Get-ItemProperty $reg).InstallLocation -eq $base) { Remove-Item $reg -Recurse -ErrorAction SilentlyContinue }
}
Set-Location $env:TEMP
ApagarPrograma $base
[Windows.Forms.MessageBox]::Show('A Estante 3 foi desinstalada.', 'Estante 3') | Out-Null
