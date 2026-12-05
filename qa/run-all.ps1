param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9_.-][A-Za-z0-9_.@-]*$')]
    [string]$QaHost,

    [Parameter(Mandatory)]
    [ValidatePattern('^/[A-Za-z0-9_./-]+$')]
    [string]$RemoteRepo
)

$ErrorActionPreference = "Continue"
$date = Get-Date -Format "yyyy-MM-dd"
$repoRoot = Split-Path -Parent $PSScriptRoot
$reportDir = Join-Path $PSScriptRoot 'reports'
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
$reportFile = Join-Path $reportDir "$date-summary.md"
$exitCode = 0

"# QA Summary ($date)`n" | Out-File -FilePath $reportFile -Encoding utf8

Write-Host "== 1. Core pytest (toptovar_test) =="
$coreOut = ssh -o BatchMode=yes $QaHost "cd ${RemoteRepo}/services && sudo -u postgres env PYTHONPATH=${RemoteRepo}:${RemoteRepo}/services CORE_TEST_DATABASE_URL='postgresql:///toptovar_test' ${RemoteRepo}/../.venv-core/bin/python -m pytest -q -p no:cacheprovider core/tests/" 2>&1
if ($LASTEXITCODE -ne 0) { $exitCode = 1 }
"## Core API & PostgreSQL (pytest)`n``````n$($coreOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "== 2. Bot E2E pytest =="
$botOut = ssh -o BatchMode=yes $QaHost "cd ${RemoteRepo} && ${RemoteRepo}/.venv311/bin/python -m pytest -q -p no:cacheprovider tests/bot_e2e/" 2>&1
if ($LASTEXITCODE -ne 0) { $exitCode = 1 }
"## Bot E2E (pytest)`n``````n$($botOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "== 3. Playwright E2E =="
$requiredEnv = 'TOPTOVAR_E2E_BASE_URL', 'TOPTOVAR_E2E_CORE_URL', 'BOT_TOKEN', 'CORE_SERVICE_TOKEN'
$missingEnv = $requiredEnv | Where-Object { -not [Environment]::GetEnvironmentVariable($_) }
if ($missingEnv) {
    $pwOut = "Skipped Playwright. Set these variables for the isolated test environment: $($missingEnv -join ', ')."
    Write-Host $pwOut
    $exitCode = 1
} else {
    Push-Location (Join-Path $repoRoot 'vue_site')
    try {
        $pwOut = npx.cmd playwright test --reporter=list 2>&1
        if ($LASTEXITCODE -ne 0) { $exitCode = 1 }
    } finally {
        Pop-Location
    }
}
"## Playwright E2E (Site & Mini App)`n``````n$($pwOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "Report saved to $reportFile"
exit $exitCode
