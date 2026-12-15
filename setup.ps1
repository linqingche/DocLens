$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
function Invoke-DocLensCommand {
  param([string]$Program, [string[]]$Parameters)
  & $Program @Parameters
  if ($LASTEXITCODE -ne 0) {throw "$Program failed ($LASTEXITCODE)"}
}
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path $python)){Invoke-DocLensCommand py @('-3.11','-m','venv','.venv')}
Invoke-DocLensCommand $python @('-m','pip','install','--extra-index-url','https://download.pytorch.org/whl/cu130','-r','requirements.lock')
Invoke-DocLensCommand $python @('-m','pip','check')
foreach ($script in 'weights.py','qwen.py','verify_models.py','crawl.py','corpus.py','engine.py','labels.py'){Invoke-DocLensCommand $python @($script)}
Set-Location web
Invoke-DocLensCommand npm.cmd @('ci','--cache',"$env:TEMP\dl-npm")
Invoke-DocLensCommand npm.cmd @('run','build')
Set-Location ..
Invoke-DocLensCommand $python @('-m','pytest','-q')
