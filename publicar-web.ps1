# Publica la web de Baquiano en AWS Amplify Hosting (despliegue manual, sin Git).
# Uso: powershell -ExecutionPolicy Bypass -File .\publicar-web.ps1
param([string]$Perfil = "baquiano", [string]$Region = "us-east-2")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force build | Out-Null

Write-Host "1/4 Compilando la web..."
# La configuracion publica de la web (URL de la API e ids de Cognito) se genera a partir
# de las salidas del despliegue; no se guarda en el repositorio.
if (-not (Test-Path "build\salidas.json")) { throw "Primero corre deploy.ps1 (falta build\salidas.json)." }
$salidas = (Get-Content "build\salidas.json" -Raw | ConvertFrom-Json).BaquianoBackend
$envWeb = @(
    "VITE_API_URL=$($salidas.ApiUrl.TrimEnd('/'))",
    "VITE_USER_POOL_ID=$($salidas.UserPoolId)",
    "VITE_USER_POOL_CLIENT_ID=$($salidas.UserPoolClientId)"
)
if ($salidas.CognitoDominio) { $envWeb += "VITE_COGNITO_DOMAIN=$($salidas.CognitoDominio)" }
Set-Content -Path "frontend\.env.production" -Value $envWeb -Encoding ascii
Set-Content -Path "frontend\.env.development" -Value $envWeb -Encoding ascii
Push-Location frontend
npm ci --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Fallo npm ci." }
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Fallo la compilacion de la web." }
Pop-Location

Write-Host "2/4 Empaquetando..."
$zip = Join-Path $PSScriptRoot "build\web.zip"
if (Test-Path $zip) { Remove-Item $zip }
# tar de Windows genera rutas con "/" (Compress-Archive usa "\" y Amplify no las acepta).
Push-Location frontend\dist
tar -a -c -f $zip *
Pop-Location
if (-not (Test-Path $zip)) { throw "No se genero web.zip." }

Write-Host "3/4 App de Amplify..."
$archivoApp = "build\amplify-app.txt"
if (Test-Path $archivoApp) {
    $appId = (Get-Content $archivoApp).Trim()
} else {
    $appId = aws amplify create-app --name baquiano --platform WEB --profile $Perfil --region $Region --query "app.appId" --output text
    if ($LASTEXITCODE -ne 0) { throw "No se pudo crear la app de Amplify." }
    aws amplify create-branch --app-id $appId --branch-name main --stage PRODUCTION --profile $Perfil --region $Region | Out-Null
    Set-Content $archivoApp $appId
}

Write-Host "4/4 Subiendo y publicando..."
$dep = aws amplify create-deployment --app-id $appId --branch-name main --profile $Perfil --region $Region | ConvertFrom-Json
Invoke-WebRequest -Uri $dep.zipUploadUrl -Method Put -InFile $zip -ContentType "application/zip" -UseBasicParsing | Out-Null
aws amplify start-deployment --app-id $appId --branch-name main --job-id $dep.jobId --profile $Perfil --region $Region | Out-Null

do {
    Start-Sleep -Seconds 5
    $estado = aws amplify get-job --app-id $appId --branch-name main --job-id $dep.jobId --profile $Perfil --region $Region --query "job.summary.status" --output text
    Write-Host "   estado: $estado"
} while ($estado -in @("PENDING", "PROVISIONING", "RUNNING"))

$url = "https://main.$appId.amplifyapp.com"
Set-Content "build\url-web.txt" $url
if ($estado -ne "SUCCEED") { throw "La publicacion termino en estado $estado." }
Write-Host ""
Write-Host "Web publicada: $url"
Write-Host "Si es la primera vez, actualiza CORS del backend con:"
Write-Host "  powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -ModeloVision amazon.nova-lite-v1:0 -Origenes `"$url,http://localhost:5173`""
