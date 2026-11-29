# NBRLux — Script de instalação para Windows
# Corre como Administrador: botão direito → "Executar com PowerShell como Administrador"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  NBRLux — Instalação do sistema" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verificar Docker
Write-Host "A verificar Docker..." -ForegroundColor Yellow
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    Write-Host "ERRO: Docker não está instalado." -ForegroundColor Red
    Write-Host ""
    Write-Host "Instala o Docker Desktop em:" -ForegroundColor White
    Write-Host "  https://docs.docker.com/desktop/install/windows-install/" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Depois de instalar, reinicia o computador e corre este script novamente." -ForegroundColor White
    Read-Host "Carrega Enter para fechar"
    exit 1
}
Write-Host "Docker encontrado." -ForegroundColor Green

# 2. Verificar Git
Write-Host "A verificar Git..." -ForegroundColor Yellow
$git = Get-Command git -ErrorAction SilentlyContinue
if (-not $git) {
    Write-Host "ERRO: Git não está instalado." -ForegroundColor Red
    Write-Host "Instala em: https://git-scm.com/download/win" -ForegroundColor Cyan
    Read-Host "Carrega Enter para fechar"
    exit 1
}
Write-Host "Git encontrado." -ForegroundColor Green

# 3. Clonar repositório
$destino = "C:\NBRLux"
if (Test-Path $destino) {
    Write-Host "Pasta $destino já existe — a actualizar..." -ForegroundColor Yellow
    Set-Location $destino
    git pull origin claude/clarify-session-purpose-c8cnB
} else {
    Write-Host "A descarregar o sistema..." -ForegroundColor Yellow
    git clone -b claude/clarify-session-purpose-c8cnB https://github.com/NSTB8/drivo.git $destino
    Set-Location $destino
}
Write-Host "Código actualizado." -ForegroundColor Green

# 4. Verificar .env
if (-not (Test-Path "$destino\.env")) {
    Write-Host ""
    Write-Host "ATENÇÃO: Ficheiro .env não encontrado!" -ForegroundColor Red
    Write-Host "Copia o ficheiro .env para a pasta $destino antes de continuar." -ForegroundColor White
    Write-Host "(O ficheiro foi enviado pelo Claude no Telegram/chat)" -ForegroundColor White
    Read-Host "Carrega Enter depois de copiares o ficheiro"
    if (-not (Test-Path "$destino\.env")) {
        Write-Host "Ficheiro .env ainda não encontrado. Instalação cancelada." -ForegroundColor Red
        exit 1
    }
}
Write-Host "Ficheiro .env encontrado." -ForegroundColor Green

# 5. Criar pasta de dados
New-Item -ItemType Directory -Force -Path "$destino\data" | Out-Null
New-Item -ItemType Directory -Force -Path "$destino\logs" | Out-Null

# 6. Arrancar o sistema
Write-Host ""
Write-Host "A arrancar o sistema NBRLux..." -ForegroundColor Yellow
docker compose up -d --build

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "  Sistema NBRLux a correr!" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "O bot Telegram está activo." -ForegroundColor White
    Write-Host "Para ver os logs: docker compose logs -f" -ForegroundColor Cyan
    Write-Host "Para parar: docker compose down" -ForegroundColor Cyan
    Write-Host ""
} else {
    Write-Host "Erro ao arrancar. Verifica os logs com: docker compose logs" -ForegroundColor Red
}

Read-Host "Carrega Enter para fechar"
