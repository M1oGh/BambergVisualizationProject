# Used by the "Run All" VS Code task: waits until the login, hub, backend and
# Henri's games answer, then opens the login page in the default browser.

$loginUrl = 'http://localhost:8503'
$required = @(
    'http://127.0.0.1:8000/users',           # backend
    'http://127.0.0.1:8503/_stcore/health',  # login
    'http://127.0.0.1:8501/_stcore/health',  # hub
    'http://127.0.0.1:5500/',                # game 1
    'http://127.0.0.1:8124/'                 # game 3
)
$deadline = (Get-Date).AddSeconds(120)

# Polls one URL until it answers; returns $false if the deadline passes first.
function Wait-Url([string]$url) {
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2 | Out-Null
            Write-Host "up: $url"
            return $true
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

foreach ($url in $required) {
    if (-not (Wait-Url $url)) {
        Write-Host "NOT UP after 120s: $url - login page not opened"
        exit 1
    }
}
Start-Process $loginUrl
