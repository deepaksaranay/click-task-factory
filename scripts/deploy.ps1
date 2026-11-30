# Publish this project to a new public GitHub repository.
#   powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1 -User deepaksaranay -Repo click-task-factory
param(
    [string]$User = "deepaksaranay",
    [string]$Repo = "click-task-factory"
)
$ErrorActionPreference = "Continue"
Set-Location (Join-Path $PSScriptRoot "..")
$url = "https://github.com/$User/$Repo"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git is not installed. Install it from https://git-scm.com/download/win and re-run."
}

if (-not (Test-Path .git)) {
    git init -b main
}
if (-not (git config user.name))  { git config user.name  $User }
if (-not (git config user.email)) { git config user.email "$User@users.noreply.github.com" }

git add -A
# Windows does not keep the executable bit; mark the shell scripts explicitly.
git ls-files "*.sh" | ForEach-Object { git update-index --chmod=+x $_ }
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git commit -m "Click task factory: Harbor 0.25 pipeline, 5 validated tasks, evidence"
}

if (Get-Command gh -ErrorAction SilentlyContinue) {
    # GitHub CLI path: creates the public repo and pushes in one step.
    gh auth status 2>$null
    if ($LASTEXITCODE -ne 0) { gh auth login --web }
    gh repo view "$User/$Repo" 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        gh repo create "$User/$Repo" --public --source . --remote origin --push `
            --description "Automated Harbor 0.25 feature-task factory for pallets/click (Innodata AI Hackathon)"
    } else {
        if (-not (git remote | Select-String -Quiet "^origin$")) { git remote add origin "$url.git" }
        git push -u origin main
    }
} else {
    Write-Host ""
    Write-Host "GitHub CLI (gh) not found. One-time manual step:" -ForegroundColor Yellow
    Write-Host "  1. Open https://github.com/new"
    Write-Host "  2. Repository name: $Repo   Visibility: Public   (do NOT add a README)"
    Write-Host "  3. Click 'Create repository', then press Enter here."
    Read-Host | Out-Null
    if (-not (git remote | Select-String -Quiet "^origin$")) { git remote add origin "$url.git" }
    git push -u origin main
}

if ($LASTEXITCODE -ne 0) {
    Write-Host "Push failed. Check that the repo exists and you are signed in to GitHub, then re-run." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Done. Paste this into the submission form:" -ForegroundColor Green
Write-Host "  $url" -ForegroundColor Green
