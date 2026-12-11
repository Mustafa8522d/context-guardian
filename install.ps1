[CmdletBinding()]
param(
    [switch]$Codex,
    [switch]$Cursor,
    [switch]$Windsurf,
    [switch]$Project,
    [string]$ProjectDir = "",
    [switch]$AllAgents,
    [switch]$DryRun,
    [switch]$Help,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$ErrorActionPreference = "Stop"

function Show-Usage {
    Write-Host @"
Usage: install.ps1 [OPTIONS]

Install or update context-guardian across AI coding agents.
With no target flags, auto-detects ~/.claude and ~/.gemini (installs to both if neither exists).

Options:
  -Codex, --codex            Install/update for Codex (~/.codex/skills/context-guardian)
  -Cursor, --cursor          Install/update for Cursor (~/.cursor/skills/context-guardian)
  -Windsurf, --windsurf      Install/update for Windsurf (~/.codeium/windsurf/skills/context-guardian)
  -Project, --project        Install/update into current project (.agents/skills/context-guardian)
                             and copy selected editor rules (.cursor/rules, .windsurf/rules)
  -ProjectDir, --project-dir <DIR>
                             Target project directory (implies --project)
  -AllAgents, --all-agents   Install/update for Antigravity, Claude Code, Codex, Cursor, and Windsurf
  -DryRun, --dry-run         Print planned targets and actions without modifying disk
  -Help, --help, -h          Show this help message
"@
}

# Accept POSIX-style --flags in addition to native PowerShell -Switches
if ($ExtraArgs) {
    $i = 0
    while ($i -lt $ExtraArgs.Count) {
        $arg = $ExtraArgs[$i]
        switch ($arg) {
            "--codex"       { $Codex = $true }
            "--cursor"      { $Cursor = $true }
            "--windsurf"    { $Windsurf = $true }
            "--project"     { $Project = $true }
            "--project-dir" {
                if ($i + 1 -ge $ExtraArgs.Count) {
                    Write-Error "Option '--project-dir' requires a directory argument."
                    exit 1
                }
                $i++
                $ProjectDir = $ExtraArgs[$i]
                $Project = $true
            }
            "--all-agents"  { $AllAgents = $true }
            "--dry-run"     { $DryRun = $true }
            "--help"        { $Help = $true }
            "-h"            { $Help = $true }
            default {
                Write-Error "Unknown option: $arg. Use --help for usage."
                exit 1
            }
        }
        $i++
    }
}

if ($Help) {
    Show-Usage
    exit 0
}

if ($ProjectDir) {
    $Project = $true
}

$RepoUrl = "https://github.com/Mustafa8522d/context-guardian.git"
$UserHome = if ($env:CG_HOME) { $env:CG_HOME } else { $HOME }
$ClaudeRoot = Join-Path $UserHome ".claude"
$GeminiRoot = Join-Path $UserHome ".gemini"
$CodexRoot = Join-Path $UserHome ".codex"
$CursorRoot = Join-Path $UserHome ".cursor"
$WindsurfRoot = Join-Path $UserHome ".codeium\windsurf"

if (-not $DryRun -and -not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required to install context-guardian. Install Git and re-run."
    exit 1
}

$Targets = New-Object System.Collections.Generic.List[string]
function Add-Target([string]$PathValue) {
    if (-not $Targets.Contains($PathValue)) {
        $Targets.Add($PathValue)
    }
}

$ExplicitGlobal = $AllAgents -or (($Codex -or $Cursor -or $Windsurf) -and -not $Project)
if ($AllAgents) {
    Add-Target (Join-Path $ClaudeRoot "skills\context-guardian")
    Add-Target (Join-Path $GeminiRoot "config\skills\context-guardian")
    Add-Target (Join-Path $CodexRoot "skills\context-guardian")
    Add-Target (Join-Path $CursorRoot "skills\context-guardian")
    Add-Target (Join-Path $WindsurfRoot "skills\context-guardian")
}
elseif (-not $Project) {
    if ($Codex)    { Add-Target (Join-Path $CodexRoot "skills\context-guardian") }
    if ($Cursor)   { Add-Target (Join-Path $CursorRoot "skills\context-guardian") }
    if ($Windsurf) { Add-Target (Join-Path $WindsurfRoot "skills\context-guardian") }
}

$ResolvedProject = ""
$ProjectSkillTarget = ""
if ($Project) {
    $BaseProj = if ($ProjectDir) { $ProjectDir } else { (Get-Location).Path }
    if (-not [System.IO.Path]::IsPathRooted($BaseProj)) {
        $BaseProj = Join-Path (Get-Location).Path $BaseProj
    }
    $ResolvedProject = [System.IO.Path]::GetFullPath($BaseProj)
    $ProjectSkillTarget = Join-Path $ResolvedProject ".agents\skills\context-guardian"
    Add-Target $ProjectSkillTarget
}

# Default behavior when no explicit targets were passed: auto-detect ~/.claude and ~/.gemini
if (-not $ExplicitGlobal -and -not $Project) {
    if (Test-Path $ClaudeRoot) {
        Add-Target (Join-Path $ClaudeRoot "skills\context-guardian")
    }
    if (Test-Path $GeminiRoot) {
        Add-Target (Join-Path $GeminiRoot "config\skills\context-guardian")
    }
    if ($Targets.Count -eq 0) {
        Add-Target (Join-Path $ClaudeRoot "skills\context-guardian")
        Add-Target (Join-Path $GeminiRoot "config\skills\context-guardian")
    }
}

function Copy-RuleTemplate([string]$SourceFile, [string]$DestFile, [string]$SkillDirReplacement) {
    if ($DryRun) {
        Write-Host "[dry-run] Write rule: $DestFile"
        return
    }
    if (-not (Test-Path $SourceFile)) {
        Write-Warning "Rule template not found: $SourceFile"
        return
    }
    $DestParent = Split-Path -Parent $DestFile
    if (-not (Test-Path $DestParent)) {
        New-Item -ItemType Directory -Path $DestParent -Force | Out-Null
    }
    $Content = [System.IO.File]::ReadAllText($SourceFile).Replace("<skill_dir>", $SkillDirReplacement)
    [System.IO.File]::WriteAllText($DestFile, $Content, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Installed rule: $DestFile"
}

foreach ($Target in $Targets) {
    $GitDir = Join-Path $Target ".git"
    if (Test-Path $GitDir) {
        if ($DryRun) {
            Write-Host "[dry-run] Update: $Target"
        }
        else {
            Write-Host "Updating context-guardian in $Target ..."
            & git -C $Target pull --ff-only
            if ($LASTEXITCODE -ne 0) {
                throw "Failed to update $Target (git exit code $LASTEXITCODE)."
            }
        }
    }
    elseif (Test-Path $Target) {
        Write-Warning "Skipping ${Target}: directory exists but is not a git repository."
        continue
    }
    else {
        if ($DryRun) {
            Write-Host "[dry-run] Install: $Target"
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
}

# Project-scoped rule files & clean .ai/ init
if ($Project) {
    if ($Cursor -or $AllAgents) {
        Copy-RuleTemplate `
            (Join-Path $ProjectSkillTarget "extras\cursor-rule.mdc") `
            (Join-Path $ResolvedProject ".cursor\rules\context-guardian.mdc") `
            ".agents/skills/context-guardian"
    }
    if ($Windsurf -or $AllAgents) {
        Copy-RuleTemplate `
            (Join-Path $ProjectSkillTarget "extras\windsurf-rule.md") `
            (Join-Path $ResolvedProject ".windsurf\rules\context-guardian.md") `
            ".agents/skills/context-guardian"
    }
    $DoctorScript = Join-Path $ProjectSkillTarget "scripts\cg_doctor.py"
    if ($DryRun) {
        Write-Host "[dry-run] Initialize .ai/ via cg_doctor.py --path `"$ResolvedProject`" --init"
    }
    elseif (Test-Path $DoctorScript) {
        $PyCmd = Get-Command python -ErrorAction SilentlyContinue
        $Py3Cmd = Get-Command python3 -ErrorAction SilentlyContinue
        $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($PyCmd -and $PyCmd.Source -notmatch "WindowsApps\\python\.exe$") {
            & $PyCmd.Source -B $DoctorScript --path $ResolvedProject --init | Out-Null
        }
        elseif ($Py3Cmd -and $Py3Cmd.Source -notmatch "WindowsApps\\python3\.exe$") {
            & $Py3Cmd.Source -B $DoctorScript --path $ResolvedProject --init | Out-Null
        }
        elseif ($PyLauncher) {
            & $PyLauncher.Source -3 -B $DoctorScript --path $ResolvedProject --init | Out-Null
        }
    }
}

Write-Host ""
if ($DryRun) {
    Write-Host "Dry run complete (no files were modified)." -ForegroundColor Cyan
}
else {
    Write-Host "context-guardian is ready!" -ForegroundColor Green
}
Write-Host "Targets:"
foreach ($Target in $Targets) {
    Write-Host "  - $Target"
}
if ($Cursor -and -not $Project) {
    Write-Host "Tip (Cursor): copy extras/cursor-rule.mdc to <project>/.cursor/rules/context-guardian.mdc (or re-run with --project --cursor)."
}
if ($Windsurf -and -not $Project) {
    Write-Host "Tip (Windsurf): copy extras/windsurf-rule.md to <project>/.windsurf/rules/context-guardian.md (or re-run with --project --windsurf)."
}
if ($Codex -or $AllAgents) {
    Write-Host "Tip (Codex / AGENTS.md): optional snippet available at extras/agents-snippet.md."
}
Write-Host ""
Write-Host "Quick commands:"
Write-Host "  /context-guardian   Activate the full protocol"
Write-Host "  cg init             Create .ai/ and exclude it via .git/info/exclude"
Write-Host "  cg status           Check stale STATE/HANDOFF refs and token savings"
Write-Host "  cg map              Map repo + symbols with zero token bloat"
Write-Host "  cg diff             Map only modified/untracked git files + symbols"
Write-Host "  cg handoff          Generate .ai/HANDOFF.md for a clean chat switch"
Write-Host "  cg resume           Continue immediately from .ai/HANDOFF.md"
