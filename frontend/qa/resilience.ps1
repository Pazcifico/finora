# Run from the repository root after the isolated browser journey.
$ErrorActionPreference = 'Stop'
$project = @('compose', '-p', 'finora-release', '-f', 'docker-compose.yml', '-f', 'compose.release.yml')

function Invoke-Compose {
    docker @project @args
    if ($LASTEXITCODE) { throw 'Isolated Compose command failed.' }
}

function Test-Endpoint([string] $endpoint) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:8081/api/v1/$endpoint" -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Wait-Ready {
    for ($attempt = 0; $attempt -lt 12; $attempt++) {
        if (Test-Endpoint 'ready') { return }
        Start-Sleep -Seconds 1
    }
    throw 'The isolated backend did not recover readiness.'
}

function Get-EntryCount {
    $count = 'SELECT count(*) FROM financial_transactions;' | docker @project exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -tA'
    if ($LASTEXITCODE) { throw 'The isolated database count failed.' }
    return [int] ($count | Select-Object -Last 1)
}

$database = Invoke-Compose ps -q postgres
$backend = Invoke-Compose ps -q backend
if (-not $database -or -not $backend) { throw 'Start the finora-release stack first.' }
Wait-Ready
$before = Get-EntryCount
if ($before -lt 1) { throw 'Run the isolated browser journey to seed ledger rows first.' }

Invoke-Compose stop backend
try {
    if (Test-Endpoint 'health') { throw 'The stopped backend still answered.' }
} finally {
    Invoke-Compose start backend
}
Wait-Ready
'Backend outage and restart recovered.'

docker pause $database
if ($LASTEXITCODE) { throw 'Could not pause the isolated database.' }
try {
    if (-not (Test-Endpoint 'health')) { throw 'Backend liveness failed during database interruption.' }
    if (Test-Endpoint 'ready') { throw 'Readiness succeeded while the database was paused.' }
} finally {
    docker unpause $database
    if ($LASTEXITCODE) { throw 'Could not resume the isolated database.' }
}
Wait-Ready
if ((Get-EntryCount) -ne $before) { throw 'The financial entry count changed during recovery.' }
"Database interruption recovered, with the same $before synthetic entries."
