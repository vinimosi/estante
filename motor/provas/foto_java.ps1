# Só lê. Retrato do Java da pessoa: arquivos, PATH, JAVA_HOME, registro e o que abre um .jar
$d = 'C:\Program Files\Java','C:\Program Files (x86)\Common Files\Oracle\Java'
Get-ChildItem $d -Recurse -File -Force -ErrorAction SilentlyContinue | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$((Get-FileHash $_.FullName -Algorithm SHA256).Hash)" }
foreach ($e in 'Machine','User') { foreach ($v in 'Path','JAVA_HOME','JDK_HOME','CLASSPATH','_JAVA_OPTIONS','JAVA_TOOL_OPTIONS') { "$e|$v|$([Environment]::GetEnvironmentVariable($v,$e))" } }
Get-ChildItem 'HKLM:\SOFTWARE\JavaSoft','HKLM:\SOFTWARE\WOW6432Node\JavaSoft' -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $k = $_; $k.Name; foreach ($n in $k.GetValueNames()) { "  $n=$($k.GetValue($n))" } }
foreach ($k in 'Registry::HKEY_CLASSES_ROOT\.jar','Registry::HKEY_CLASSES_ROOT\jarfile\shell\open\command') { "$k|$((Get-ItemProperty $k -ErrorAction SilentlyContinue).'(default)')" }
