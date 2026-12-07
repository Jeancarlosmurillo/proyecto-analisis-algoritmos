$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host '=== VALIDACION DE VARIANTES G2 ===' -ForegroundColor Cyan

python --version
if ($LASTEXITCODE -ne 0) {
    throw 'Python no esta disponible en PATH.'
}

Write-Host "`n1. Pruebas automatizadas" -ForegroundColor Cyan
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) {
    throw 'Fallaron las pruebas automatizadas.'
}

Write-Host "`n2. Ejecucion de los tres JSON G2" -ForegroundColor Cyan
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$output = "results/g2_variantes_prueba_powershell_$stamp"
python -m red_project.cli g2-variants --input-dir data/g2 --output $output
if ($LASTEXITCODE -ne 0) {
    throw 'La ejecucion de las variantes G2 termino con error.'
}

Write-Host "`n3. Lectura de la verificacion global" -ForegroundColor Cyan
$verificationPath = Join-Path $output 'verificacion_global.json'
if (-not (Test-Path $verificationPath)) {
    throw 'No se genero verificacion_global.json.'
}
$verification = Get-Content -Raw -Path $verificationPath | ConvertFrom-Json
$verification.checks.PSObject.Properties | ForEach-Object {
    Write-Host ("{0}: {1}" -f $_.Name, $(if ($_.Value) { 'OK' } else { 'FALLA' }))
}
if (-not $verification.all_passed) {
    throw 'Una o mas verificaciones G2 fallaron.'
}

Write-Host "`n4. Resumenes CSV" -ForegroundColor Cyan
Get-Content (Join-Path $output 'variante_1_costos/costos_resumen.csv')
Get-Content (Join-Path $output 'variante_2_rondas/rondas_resumen.csv')
Get-Content (Join-Path $output 'variante_3_grafo/grafo_aditivo_resumen.csv')
Get-Content (Join-Path $output 'variante_3_grafo/grafo_competencia_resumen.csv')

Write-Host "`nTODAS LAS PRUEBAS G2 FINALIZARON CORRECTAMENTE." -ForegroundColor Green
Write-Host "Resultados: $output" -ForegroundColor Green
