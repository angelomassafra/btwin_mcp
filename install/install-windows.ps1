# BTWIN MCP - Windows installer
# Installs uv (if missing), downloads BTWIN and registers it in Claude Desktop
# (and in Claude Code, if present). Safe to run again: it also updates BTWIN.
#
# One-line install (PowerShell):
#   irm https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install-windows.ps1 | iex

$ErrorActionPreference = 'Stop'
$Source     = 'https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip'
if ($env:BTWIN_SOURCE) { $Source = $env:BTWIN_SOURCE }   # e.g. a fork, a tag zip or a local folder
$ServerName = 'btwin'

function Say($msg, $color = 'Cyan') { Write-Host $msg -ForegroundColor $color }

Say "`n=== BTWIN MCP installer ===`n"

# 1. uv (manages Python and all dependencies automatically) -----------------
$uvx = (Get-Command uvx -ErrorAction SilentlyContinue).Source
if (-not $uvx) {
    $candidate = Join-Path $env:USERPROFILE '.local\bin\uvx.exe'
    if (Test-Path $candidate) { $uvx = $candidate }
}
if (-not $uvx) {
    Say '[1/3] Installing uv (Python package manager by Astral)...'
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    $candidate = Join-Path $env:USERPROFILE '.local\bin\uvx.exe'
    if (Test-Path $candidate) { $uvx = $candidate }
    else { $uvx = (Get-Command uvx -ErrorAction SilentlyContinue).Source }
    if (-not $uvx) { throw 'uv installation failed. See https://docs.astral.sh/uv/getting-started/installation/' }
} else {
    Say "[1/3] uv already installed: $uvx"
}

# 2. Download BTWIN + dependencies now, so Claude starts it instantly --------
Say '[2/3] Downloading BTWIN and its dependencies (first time: 1-3 minutes)...'
& $uvx --refresh --from $Source btwin-mcp --version
if ($LASTEXITCODE -ne 0) { throw 'Could not download or start BTWIN. Check your internet connection and retry.' }

# 3. Register in Claude Desktop ---------------------------------------------
Say '[3/3] Registering BTWIN in Claude Desktop...'
$entry = [pscustomobject]@{ command = $uvx; args = @('--from', $Source, 'btwin-mcp') }

$configDirs = @(Join-Path $env:APPDATA 'Claude')
# Microsoft Store / MSIX builds of Claude keep their config in a virtualised folder.
Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue |
    ForEach-Object {
        $d = Join-Path $_.FullName 'LocalCache\Roaming\Claude'
        if (Test-Path $d) { $configDirs += $d }
    }

foreach ($dir in $configDirs) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $cfgPath = Join-Path $dir 'claude_desktop_config.json'
    $cfg = $null
    if (Test-Path $cfgPath) {
        $raw = [IO.File]::ReadAllText($cfgPath)
        Copy-Item $cfgPath "$cfgPath.bak" -Force
        if ($raw.Trim()) {
            try { $cfg = $raw | ConvertFrom-Json }
            catch { throw "Your Claude config is not valid JSON: $cfgPath (a backup was saved as .bak). Fix or delete it and run again." }
        }
    }
    if (-not $cfg) { $cfg = [pscustomobject]@{} }
    if (-not ($cfg.PSObject.Properties.Name -contains 'mcpServers')) {
        $cfg | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{})
    }
    if ($cfg.mcpServers.PSObject.Properties.Name -contains $ServerName) {
        $cfg.mcpServers.$ServerName = $entry
    } else {
        $cfg.mcpServers | Add-Member -NotePropertyName $ServerName -NotePropertyValue $entry
    }
    $json = $cfg | ConvertTo-Json -Depth 32
    [IO.File]::WriteAllText($cfgPath, $json, (New-Object Text.UTF8Encoding $false))
    Say "      updated $cfgPath" 'Gray'
}

# Optional: Claude Code CLI
if (-not $env:BTWIN_SKIP_CLAUDE_CODE -and (Get-Command claude -ErrorAction SilentlyContinue)) {
    Say '      Claude Code detected: registering BTWIN there too...' 'Gray'
    & claude mcp remove --scope user $ServerName 2>$null | Out-Null
    & claude mcp add --scope user $ServerName -- $uvx --from $Source btwin-mcp | Out-Null
}

$docs = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'BTWIN'
Say "`nDone! BTWIN is installed." 'Green'
Say '  -> Quit Claude Desktop completely (tray icon > Quit) and open it again.' 'Green'
Say "  -> Files created by BTWIN are saved in: $docs`n" 'Green'
