[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Backup', 'Restore')][string] $Action,
    [Parameter(Mandatory)][string] $Archive,
    [switch] $Isolated,
    [string] $TargetDatabase,
    [switch] $ConfirmRestore
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compose = @('compose', '--project-directory', $root, '-f', (Join-Path $root 'docker-compose.yml'))
if ($Isolated) {
    $compose += @('-p', 'finora-release', '-f', (Join-Path $root 'compose.release.yml'))
}
$path = [IO.Path]::GetFullPath($Archive)
if ([IO.Path]::GetExtension($path) -ne '.dump') { throw 'Use a .dump archive path.' }
$checksum = "$path.sha256"

function Invoke-Docker([string[]] $Command, [string] $Step) {
    # Windows PowerShell treats native stderr as an error record even when redirected.
    $ErrorActionPreference = 'Continue'
    $output = & docker @Command 2>$null
    if ($LASTEXITCODE -ne 0) { throw "$Step failed. Check the local Compose service and input files." }
    return $output
}

if ($Action -eq 'Backup') {
    if ((Test-Path -LiteralPath $path) -or (Test-Path -LiteralPath $checksum)) {
        throw 'Choose an unused destination for the archive and checksum.'
    }
} else {
    if (-not $ConfirmRestore -or $TargetDatabase -cnotmatch '^finora_restore_[a-z0-9_]{1,45}$') {
        throw 'Supply -ConfirmRestore and an unused destination name starting with finora_restore_.'
    }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or -not (Test-Path -LiteralPath $checksum -PathType Leaf)) {
        throw 'The archive and its checksum file are required.'
    }
    $expected = [IO.File]::ReadAllText($checksum).Trim()
    if ($expected -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -LiteralPath $path).Hash -ne $expected) {
        throw 'Archive checksum validation failed.'
    }
}

$container = Invoke-Docker ($compose + @('ps', '-q', 'postgres')) 'Find PostgreSQL'
if (-not $container -or $container -notmatch '^[a-f0-9]{12,64}$') { throw 'Start the selected PostgreSQL service first.' }
$owner = Invoke-Docker @('exec', $container, 'printenv', 'POSTGRES_USER') 'Read database role'
$source = Invoke-Docker @('exec', $container, 'printenv', 'POSTGRES_DB') 'Read database name'
if (-not $owner -or -not $source) { throw 'PostgreSQL container settings are incomplete.' }
if ($Action -eq 'Restore' -and $TargetDatabase -eq $source) { throw 'The configured database is protected.' }

$scratch = Invoke-Docker @('exec', $container, 'mktemp', '-d', '/tmp/finora-archive-XXXXXXXX') 'Create private archive workspace'
if ($scratch -cnotmatch '^/tmp/finora-archive-[A-Za-z0-9]{8}$') { throw 'Unexpected archive workspace path.' }
$remote = "$scratch/archive.dump"
try {
    if ($Action -eq 'Backup') {
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path)) | Out-Null
        [void] (Invoke-Docker @('exec', $container, 'pg_dump', '--no-password', '--format=custom', "--username=$owner", "--file=$remote", "--dbname=$source") 'Create archive')
        [void] (Invoke-Docker @('exec', $container, 'pg_restore', '--list', $remote) 'Validate archive catalog')
        # CreateNew protects an existing path even if it appeared after the first check.
        $reserved = [IO.File]::Open($path, [IO.FileMode]::CreateNew)
        $reserved.Dispose()
        [void] (Invoke-Docker @('cp', "${container}:$remote", $path) 'Copy archive')
        $hash = (Get-FileHash -LiteralPath $path).Hash
        $sidecar = [IO.File]::Open($checksum, [IO.FileMode]::CreateNew)
        try {
            $bytes = [Text.Encoding]::ASCII.GetBytes($hash + [Environment]::NewLine)
            $sidecar.Write($bytes, 0, $bytes.Length)
        } finally { $sidecar.Dispose() }
        Write-Output 'Custom archive and SHA-256 checksum created.'
    } else {
        [void] (Invoke-Docker @('cp', $path, "${container}:$remote") 'Copy archive')
        $copied = Invoke-Docker @('exec', $container, 'sha256sum', $remote) 'Verify copied archive'
        if (($copied -split '\s+')[0] -ne $expected) { throw 'Copied archive checksum validation failed.' }
        [void] (Invoke-Docker @('exec', $container, 'pg_restore', '--list', $remote) 'Validate archive catalog')
        # createdb fails for an existing target. No clean or drop behavior is supported.
        [void] (Invoke-Docker @('exec', $container, 'createdb', '--no-password', "--username=$owner", '--template=template0', $TargetDatabase) 'Create fresh destination')
        [void] (Invoke-Docker @('exec', $container, 'pg_restore', '--no-password', '--single-transaction', '--no-owner', '--no-privileges', "--username=$owner", "--dbname=$TargetDatabase", $remote) 'Restore archive')
        Write-Output 'Archive restored into a new database.'
    }
} finally {
    try {
        [void] (Invoke-Docker @('exec', $container, 'rm', '-f', '--', $remote) 'Remove temporary archive')
        [void] (Invoke-Docker @('exec', $container, 'rmdir', '--', $scratch) 'Remove temporary directory')
    } catch {
        Write-Warning 'A temporary archive directory could remain inside the selected PostgreSQL container.'
    }
}
