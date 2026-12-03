$ErrorActionPreference = "Continue"
$date = Get-Date -Format "yyyy-MM-dd"
$reportDir = "d:\tovarbotr\bot-source-inspection\qa\reports"
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
$reportFile = Join-Path $reportDir "$date-summary.md"

"# QA Summary ($date)`n" | Out-File -FilePath $reportFile -Encoding utf8

Write-Host "== 1. Core pytest (toptovar_test) =="
$coreOut = ssh -o BatchMode=yes root@41.216.182.201 "cd /opt/toptovar/Toptovarbot/services && sudo -u postgres env PYTHONPATH=/opt/toptovar/Toptovarbot:/opt/toptovar/Toptovarbot/services CORE_TEST_DATABASE_URL='postgresql:///toptovar_test' /opt/toptovar/.venv-core/bin/python -m pytest -q -p no:cacheprovider core/tests/" 2>&1
"## Core API & PostgreSQL (pytest)`n``````n$($coreOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "== 2. Bot E2E pytest =="
$botOut = ssh -o BatchMode=yes root@41.216.182.201 "cd /opt/toptovar/Toptovarbot && /opt/toptovar/Toptovarbot/.venv311/bin/python -m pytest -q -p no:cacheprovider tests/bot_e2e/" 2>&1
"## Bot E2E (pytest)`n``````n$($botOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "== 3. Playwright E2E =="
Push-Location "d:\tovarbotr\bot-source-inspection\vue_site"
$pwOut = npx playwright test --reporter=list 2>&1
Pop-Location
"## Playwright E2E (Site & Mini App)`n``````n$($pwOut -join "`n")`n```````n" | Out-File -FilePath $reportFile -Append -Encoding utf8

Write-Host "Report saved to $reportFile"
