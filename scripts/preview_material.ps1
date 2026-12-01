# preview_material.ps1 - renderiza a previa de um material gerado (esfera + caixa + plano), sem abrir nenhuma cena.
# Ex.: .\preview_material.ps1 -Material "...\material_Nogueira_Escura.ms" -Out "...\previa.png"
# NUNCA rode com outro 3ds Max aberto (maquina de 16 GB).
param(
    [Parameter(Mandatory)][string]$Material,
    [Parameter(Mandatory)][string]$Out,
    [string]$Luz = "0.03",
    [string]$Tempo = "25"
)
$maxBatch = Get-ChildItem "C:\Program Files\Autodesk\3ds Max *\3dsmaxbatch.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (-not $maxBatch) { Write-Error "3dsmaxbatch.exe nao encontrado"; exit 2 }
if (Get-Process 3dsmax -ErrorAction SilentlyContinue) { Write-Error "Ja existe um 3ds Max aberto. Feche-o antes."; exit 3 }
if (-not (Test-Path $Material)) { Write-Error "Material nao encontrado: $Material"; exit 2 }

$script = Join-Path $PSScriptRoot "preview_material.ms"
$log = Join-Path $env:TEMP ("preview_material_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))
Remove-Item "$Out", "$Out.txt" -ErrorAction SilentlyContinue
$matArg = (Resolve-Path $Material).Path.Replace('\', '/')
$outArg = $Out.Replace('\', '/')
& $maxBatch $script -v 3 -log $log `
    -mxsString "mat:$matArg" -mxsString "out:$outArg" `
    -mxsString "luz:$Luz" -mxsString "tempo:$Tempo" | Out-Null
"EXIT: $LASTEXITCODE"
if (Test-Path "$Out.txt") { Get-Content "$Out.txt" } else { "SEM RELATORIO. Log: $log" }
