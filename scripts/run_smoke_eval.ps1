# Day 14, task 6: run the smoke eval on a throw-away database.
#
#   powershell -NoProfile -File scripts/run_smoke_eval.ps1                    compare with the baseline
#   powershell -NoProfile -File scripts/run_smoke_eval.ps1 --write-baseline   measure and save a new baseline
#
# Needs Docker running and the image pgvector/pgvector:pg16 (the one of docker-compose.yml).
# It starts its own PostgreSQL on port 5441, applies the migrations, runs scripts/ci_smoke_eval.py
# and removes the container at the end. It does not touch the project database on port 5433, and
# it restores DATABASE_URL and SECRET_KEY in this terminal when it ends.
# The exit code is the exit code of the check: 0 passed, 1 failed.

$ErrorActionPreference = "Stop"
$name = "day14-smoke-pg"
$port = 5441
$oldUrl = $env:DATABASE_URL
$oldKey = $env:SECRET_KEY
$code = 1

if (docker ps -a --filter "name=$name" --format "{{.Names}}") {
    Write-Error "A container called $name exists. Remove it first: docker rm -f $name"
}
docker run -d --rm --name $name -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres `
    -e POSTGRES_DB=ai_service_smoke -p "${port}:5432" pgvector/pgvector:pg16 | Out-Null
try {
    $ready = $false
    for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        docker exec $name pg_isready -U postgres -d ai_service_smoke 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $ready = $true } else { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { throw "the database did not start in 60 seconds" }
    $env:DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:$port/ai_service_smoke"
    $env:SECRET_KEY = "local-placeholder-not-a-real-secret-key-000"
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "the migrations failed" }
    uv run python scripts/ci_smoke_eval.py @args
    $code = $LASTEXITCODE
}
finally {
    $env:DATABASE_URL = $oldUrl
    $env:SECRET_KEY = $oldKey
    docker stop $name 2>$null | Out-Null
}
exit $code
