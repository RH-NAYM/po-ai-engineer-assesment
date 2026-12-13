# The Windows version of docker-start.sh. Run it through docker-start.bat.
param([string]$Mode = "")
Set-Location (Join-Path $PSScriptRoot "..")
$model = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { "qwen3-vl:4b-instruct" }
$port = if ($env:PORT) { $env:PORT } else { "8000" }

if ($Mode -notin @("", "cpu", "quick")) { Write-Host "Unknown option: $Mode (possible: cpu, quick)"; exit 2 }

docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker is not running. Start Docker Desktop and try again."; exit 1 }

function Test-NvidiaInDocker {
    if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { return $false }
    Write-Host "NVIDIA card found. Checking whether Docker can use it..."
    docker compose pull --quiet ollama *> $null
    $image = docker compose config --images ollama
    docker run --rm --gpus all --entrypoint nvidia-smi $image *> $null
    if ($LASTEXITCODE -eq 0) { return $true }
    Write-Host "Docker cannot use the card. Docker Desktop needs the WSL 2 engine and a current NVIDIA driver for that."
    return $false
}

# Windows also has AMD and Intel cards, which Docker cannot use but an installed Ollama often can.
function Test-OllamaOnWindows {
    try { $tags = Invoke-RestMethod http://localhost:11434/api/tags -TimeoutSec 3 } catch { return $false }
    return (@($tags.models | ForEach-Object { $_.name }) -contains $model)
}

if ($Mode -eq "quick") {
    Write-Host "Quick look: no AI, the samples use saved readings."
    $env:READER = "recorded"
    docker compose up --build --detach --wait --no-deps accounting app
} elseif ($Mode -ne "cpu" -and (Test-NvidiaInDocker)) {
    $runsOn = "the graphics card"
    Write-Host "Using the graphics card. The first start downloads about 7 GB, so it can take a while."
    $files = @("-f", "docker-compose.yml", "-f", "docker-compose.gpu.yml")
    docker compose @files up --build --detach accounting model
    docker compose logs --follow --no-log-prefix model
    docker compose @files up --detach --wait app
} elseif ($Mode -ne "cpu" -and (Test-OllamaOnWindows)) {
    $runsOn = "the Ollama installed on this computer"
    Write-Host "Using the Ollama installed on this computer."
    $env:DOCKER_OLLAMA_URL = "http://host.docker.internal:11434"
    $env:DOCKER_OLLAMA_TUNED = "false"
    docker compose up --build --detach --wait --no-deps accounting app
} else {
    $runsOn = "the processor, a few minutes per page"
    Write-Host "Using the processor. This works, but one page takes minutes instead of seconds."
    Write-Host "Faster: install https://ollama.com, run 'ollama pull $model', then start this again."
    Write-Host "The first start downloads about 7 GB, so it can take a while."
    docker compose up --build --detach accounting model
    docker compose logs --follow --no-log-prefix model
    docker compose up --detach --wait app
}
if ($LASTEXITCODE -ne 0) { Write-Host "Something did not start. See: docker compose logs"; exit 1 }

Write-Host ""
Write-Host "  Open:  http://localhost:$port"
if ($runsOn) { Write-Host "  AI:    runs on $runsOn" }
Write-Host "  Logs:  docker compose logs -f app"
Write-Host "  Stop:  docker compose down"
