$ErrorActionPreference = 'Stop'

$backendPath = Join-Path $PSScriptRoot 'backend'
$venvPath = Join-Path $backendPath '.venv'
$pythonPath = Join-Path $venvPath 'Scripts\python.exe'
$uvicornPath = Join-Path $venvPath 'Scripts\uvicorn.exe'

if (-not (Test-Path -LiteralPath $pythonPath)) {
    py -3 -m venv $venvPath
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not create the backend virtual environment. Install Python 3 and try again.'
    }
}

if (-not (Test-Path -LiteralPath $uvicornPath)) {
    & $pythonPath -m pip install -r (Join-Path $backendPath 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not install backend dependencies.'
    }
}

$envPath = Join-Path $backendPath '.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath (Join-Path $backendPath '.env.example') -Destination $envPath
}

Push-Location $backendPath
try {
    & $pythonPath -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        throw 'Database migrations failed.'
    }

    & $pythonPath -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) {
        throw 'Backend server stopped with an error.'
    }
}
finally {
    Pop-Location
}
