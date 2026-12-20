<#
.SYNOPSIS
  Triple A Studio v4.0 — Unlimited Free Video Assets PowerShell Installer

.EXAMPLE
  .\install.ps1 -Agent claude
  .\install.ps1 -Agent all
  .\install.ps1 -Dir C:\custom\unlimited-video-asset -NoDoctor
  .\install.ps1 -Agent cursor -Uninstall
#>
param(
  [ValidateSet("", "claude", "antigravity", "gemini", "cursor", "codex", "windsurf", "cline", "roo", "opencode", "copilot", "openclaw", "all")]
  [string]$Agent = "",
  [string]$Dir = "",
  [switch]$Uninstall,
  [switch]$NoDoctor,
  [switch]$PrintMcpConfig
)

$ErrorActionPreference = "Stop"
$SkillName = "unlimited-video-asset"
$RepoUrl = if ($env:UVA_REPO_URL) { $env:UVA_REPO_URL } else { "https://github.com/thatsokdude/unlimited-video-asset.git" }
$ScriptDir = if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "SKILL.md"))) { $PSScriptRoot } else { "" }

function Show-McpConfig([string]$BaseDir) {
  $McpPath = (Join-Path $BaseDir "scripts\mcp_server.py") -replace "\\", "/"
  @{
    mcpServers = @{
      "unlimited-video-asset" = @{
        command = "python"
        args    = @($McpPath)
      }
    }
  } | ConvertTo-Json -Depth 5
}

if ($PrintMcpConfig) {
  $Base = if ($Dir) { $Dir } elseif ($ScriptDir) { $ScriptDir } else { Join-Path $HOME ".claude\skills\$SkillName" }
  Show-McpConfig $Base
  exit 0
}

function Resolve-Targets {
  if ($Dir) { return @($Dir) }
  $Map = [ordered]@{
    claude      = Join-Path $HOME ".claude\skills\$SkillName"
    antigravity = Join-Path $HOME ".gemini\antigravity\skills\$SkillName"
    cursor      = Join-Path $HOME ".cursor\skills\$SkillName"
    codex       = Join-Path $HOME ".codex\skills\$SkillName"
    windsurf    = Join-Path $HOME ".codeium\windsurf\skills\$SkillName"
    cline       = Join-Path $HOME ".cline\skills\$SkillName"
    roo         = Join-Path $HOME ".roo\skills\$SkillName"
    opencode    = Join-Path $HOME ".config\opencode\skills\$SkillName"
    copilot     = Join-Path $HOME ".copilot\skills\$SkillName"
    openclaw    = Join-Path $HOME ".openclaw\skills\$SkillName"
  }
  if ($Agent -eq "gemini") { return @($Map.antigravity) }
  if ($Agent -eq "all") { return @($Map.Values) }
  if ($Agent) { return @($Map[$Agent]) }

  $Found = @()
  foreach ($Entry in $Map.GetEnumerator()) {
    $AgentRoot = Split-Path (Split-Path $Entry.Value -Parent) -Parent
    if (Test-Path $AgentRoot) { $Found += $Entry.Value }
  }
  if ($Found.Count -eq 0) { $Found += $Map.claude }
  return $Found
}

function Assert-SafeTarget([string]$Path) {
  $Full = [System.IO.Path]::GetFullPath($Path)
  $HomeFull = [System.IO.Path]::GetFullPath($HOME)
  if ($Full -eq $HomeFull -or $Full -eq [System.IO.Path]::GetPathRoot($Full)) {
    throw "Refusing unsafe target directory: $Full"
  }
  if ((Test-Path $Full) -and -not (Test-Path (Join-Path $Full "SKILL.md"))) {
    $Items = Get-ChildItem -LiteralPath $Full -Force
    if ($Items.Count -gt 0) {
      throw "Refusing to modify existing non-skill directory (no SKILL.md found): $Full"
    }
  }
  return $Full
}

$Targets = Resolve-Targets

if ($Uninstall) {
  Write-Host "==> Uninstalling Unlimited Video Asset..."
  foreach ($T in $Targets) {
    if (Test-Path $T) {
      $Safe = Assert-SafeTarget $T
      Remove-Item -LiteralPath $Safe -Recurse -Force
      Write-Host "Removed $Safe"
    } else {
      Write-Host "- Not installed at $T"
    }
  }
  exit 0
}

Write-Host "==> Installing Unlimited Video Asset..."
foreach ($Raw in $Targets) {
  $Dest = Assert-SafeTarget $Raw
  $Parent = Split-Path $Dest -Parent
  New-Item -ItemType Directory -Force -Path $Parent | Out-Null

  if ($ScriptDir) {
    $SrcFull = [System.IO.Path]::GetFullPath($ScriptDir)
    if ($SrcFull -eq $Dest) {
      Write-Host "Already installed in $Dest"
      continue
    }
    if (Test-Path $Dest) { Remove-Item -LiteralPath $Dest -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    foreach ($Item in @("SKILL.md", "README.md", "AGENTS.md", "LICENSE", "pyproject.toml", ".claude-plugin", "studio", "assets", "scripts", "references")) {
      $ItemPath = Join-Path $SrcFull $Item
      if (Test-Path $ItemPath) {
        Copy-Item -LiteralPath $ItemPath -Destination (Join-Path $Dest $Item) -Recurse -Force
      }
    }
    Write-Host "Installed from local checkout to $Dest"
  } else {
    if (Test-Path (Join-Path $Dest ".git")) {
      git -C $Dest pull --ff-only
      Write-Host "Updated existing install in $Dest"
    } else {
      if (Test-Path $Dest) { Remove-Item -LiteralPath $Dest -Recurse -Force }
      git clone --depth=1 $RepoUrl $Dest
      Write-Host "Cloned $SkillName to $Dest"
    }
  }
}

if (-not $NoDoctor -and $Targets.Count -gt 0) {
  Write-Host ""
  Write-Host "==> Running environment checkup (doctor.py)..."
  $DoctorPy = Join-Path $Targets[0] "scripts\doctor.py"
  python $DoctorPy
}

Write-Host ""
Write-Host "Done! Run '.\install.ps1 -PrintMcpConfig' to connect as an MCP server too."
