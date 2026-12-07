$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/Mustafa8522d/context-guardian.git"
$ClaudeRoot = Join-Path $HOME ".claude"
$GeminiRoot = Join-Path $HOME ".gemini"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required to install context-guardian. Install Git and re-run."
    exit 1
}

$Targets = @()
if (Test-Path $ClaudeRoot) {
    $Targets += (Join-Path $ClaudeRoot "skills\context-guardian")
}
if (Test-Path $GeminiRoot) {
    $Targets += (Join-Path $GeminiRoot "config\skills\context-guardian")
}

# If neither agent directory exists yet, install to both
if ($Targets.Count -eq 0) {
    $Targets = @(
        (Join-Path $ClaudeRoot "skills\context-guardian"),
        (Join-Path $GeminiRoot "config\skills\context-guardian")
    )
}

foreach ($Target in $Targets) {
    $GitDir = Join-Path $Target ".git"
    if (Test-Path $GitDir) {
        Write-Host "Updating context-guardian in $Target ..."
        & git -C $Target pull --ff-only
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to update $Target (git exit code $LASTEXITCODE)."
        }
    }
    elseif (Test-Path $Target) {
        Write-Warning "Skipping ${Target}: directory exists but is not a git repository."
        continue
    }
    else {
        $Parent = Split-Path -Parent $Target
        if (-not (Test-Path $Parent)) {
            New-Item -ItemType Directory -Path $Parent -Force | Out-Null
        }
        Write-Host "Installing context-guardian to $Target ..."
        & git clone --depth 1 $RepoUrl $Target
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to clone into $Target (git exit code $LASTEXITCODE)."
        }
    }
}

Write-Host ""
Write-Host "context-guardian is ready!" -ForegroundColor Green
Write-Host "Installed/updated targets:"
foreach ($Target in $Targets) {
    Write-Host "  - $Target"
}
Write-Host ""
Write-Host "Quick commands:"
Write-Host "  /context-guardian   Activate the full protocol"
Write-Host "  cg init             Create .ai/ and exclude it via .git/info/exclude"
Write-Host "  cg status           Check .ai/ memory health and estimate token savings"
Write-Host "  cg map              Map repo + symbols with zero token bloat"
Write-Host "  cg diff             Map only modified/untracked git files + symbols"
Write-Host "  cg handoff          Generate .ai/HANDOFF.md for a clean chat switch"
Write-Host "  cg resume           Continue immediately from .ai/HANDOFF.md"
