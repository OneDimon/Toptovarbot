# Use an SSH account with test-runner access to the isolated database.
# Supply the host and repository path at runtime.
& "$PSScriptRoot/run-all.ps1" -QaHost $env:TOPTOVAR_QA_HOST -RemoteRepo $env:TOPTOVAR_QA_REPO
