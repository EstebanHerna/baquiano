# Despliegue de Baquiano desde Windows PowerShell.
# Uso: .\deploy.ps1                (primera vez hace bootstrap)
#      .\deploy.ps1 -ModeloVision amazon.nova-lite-v1:0
param(
    [string]$Perfil = "baquiano",
    [string]$Remitente = "",
    [string]$CorreoAlertas = "",
    [string]$GoogleClientId = "",
    [string]$Origenes = "",
    [string]$ModeloVision = "amazon.nova-lite-v1:0"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not $Origenes) {
    $Origenes = "http://localhost:5173"
    if (Test-Path "build\url-web.txt") { $Origenes = "$((Get-Content build\url-web.txt).Trim()),http://localhost:5173" }
}
Write-Host "Origenes permitidos: $Origenes"
# El client id de Google se recuerda entre despliegues (no es secreto; el secreto va en Secrets Manager).
New-Item -ItemType Directory -Force build | Out-Null
if ($GoogleClientId) { Set-Content "build\google-client-id.txt" $GoogleClientId }
elseif (Test-Path "build\google-client-id.txt") { $GoogleClientId = (Get-Content "build\google-client-id.txt").Trim() }
if ($CorreoAlertas) { Set-Content "build\correo-alertas.txt" $CorreoAlertas }
elseif (Test-Path "build\correo-alertas.txt") { $CorreoAlertas = (Get-Content "build\correo-alertas.txt").Trim() }

Write-Host "1/6 Verificando sesion de AWS..."
$cuenta = aws sts get-caller-identity --profile $Perfil --query Account --output text
if ($LASTEXITCODE -ne 0) {
    aws login --profile $Perfil --region us-east-2
    $cuenta = aws sts get-caller-identity --profile $Perfil --query Account --output text
}

Write-Host "2/6 Entorno de Python..."
if (-not (Test-Path .venv)) { py -3.12 -m venv .venv; if ($LASTEXITCODE -ne 0) { python -m venv .venv } }
.\.venv\Scripts\python -m pip install -q --upgrade pip
.\.venv\Scripts\python -m pip install -q -r backend\requirements-dev.txt -r infra\requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Fallo la instalacion de dependencias." }

Write-Host "3/6 Pruebas..."
Push-Location backend; ..\.venv\Scripts\python -m pytest -q; Pop-Location
if ($LASTEXITCODE -ne 0) { throw "Fallaron las pruebas; no se despliega." }

Write-Host "4/6 Capa de dependencias (arm64)..."
.\.venv\Scripts\python scripts\construir_capa.py
if ($LASTEXITCODE -ne 0) { throw "Fallo la capa de dependencias; no se despliega." }

Write-Host "5/6 CDK..."
$env:AWS_PROFILE = $Perfil
$env:AWS_REGION = "us-east-2"
Push-Location infra
$env:PATH = "$((Resolve-Path ..\.venv\Scripts).Path);$env:PATH"
$ctx = @("-c", "origenes=$Origenes", "-c", "modeloVision=$ModeloVision")
if ($Remitente) { $ctx += @("-c", "remitente=$Remitente") }
if ($CorreoAlertas) { $ctx += @("-c", "correoAlertas=$CorreoAlertas") }
if ($GoogleClientId) { $ctx += @("-c", "googleClientId=$GoogleClientId") }
cdk bootstrap "aws://$cuenta/us-east-2" --profile $Perfil @ctx
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Fallo cdk bootstrap." }
cdk deploy --all --require-approval never --profile $Perfil --outputs-file ..\build\salidas.json @ctx
$codigo = $LASTEXITCODE
Pop-Location
if ($codigo -ne 0) { throw "Fallo cdk deploy." }

Write-Host "6/6 Catalogo..."
.\.venv\Scripts\python scripts\cargar_catalogo.py --profile $Perfil
Write-Host "Listo. Salidas en build\salidas.json"
