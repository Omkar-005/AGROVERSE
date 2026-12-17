# Daily database backup for the Docker stack on Windows. Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
# Writes backups\agroverse-YYYY-MM-DD-HHmm.dump, checks it is a readable archive, keeps the
# newest 7. The dump is made INSIDE the db container and lands in .\backups through the
# bind mount in docker-compose.prod.yml. PowerShell's `>` is not used on purpose: it
# re-encodes binary output and silently corrupts a pg_dump archive.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory -Force backups | Out-Null

$name = "agroverse-" + (Get-Date -Format "yyyy-MM-dd-HHmm") + ".dump"
$compose = @("compose", "-f", "docker-compose.prod.yml")

# Single quotes: PowerShell must not expand $POSTGRES_*; the shell inside the container does.
$dump = 'pg_dump -U $POSTGRES_USER -Fc -f /backups/' + $name + ' $POSTGRES_DB'
& docker @compose exec -T db sh -c $dump
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed (is the stack running?)" }

$file = Join-Path "backups" $name
# Presence before absence: an empty or missing file must fail, not pass as 'no errors'.
if (-not (Test-Path $file)) { throw "backup file was not created: $file" }
if ((Get-Item $file).Length -lt 5000) { throw "backup is suspiciously small: $file" }

& docker @compose exec -T db pg_restore -l ("/backups/" + $name) | Out-Null
if ($LASTEXITCODE -ne 0) { throw "backup is not a readable archive: $file" }

Get-ChildItem backups -Filter "agroverse-*.dump" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 7 |
    Remove-Item
Write-Host ("OK " + $file + " (" + [math]::Round((Get-Item $file).Length / 1KB) + " KB)")
