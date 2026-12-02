# BTWIN MCP - Windows installer
# Installs uv (if missing), downloads BTWIN and registers it in the MCP clients
# found on this computer: Claude Desktop, Claude Code, ChatGPT desktop / OpenAI
# Codex. Safe to run again: it also updates BTWIN.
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

# 3. Register in the MCP clients found on this computer -----------------------
Say '[3/3] Registering BTWIN in the MCP clients found on this computer...'
$registered = @()
$uv = Join-Path (Split-Path $uvx) 'uv.exe'
if (-not (Test-Path $uv)) { $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source }

# 3a. Claude Desktop (JSON config) -------------------------------------------
$entry = [pscustomobject]@{ command = $uvx; args = @('--from', $Source, 'btwin-mcp') }
$configDirs = @()
$d = Join-Path $env:APPDATA 'Claude'
if (Test-Path $d) { $configDirs += $d }
# Microsoft Store / MSIX builds of Claude keep their config in a virtualised folder.
Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue |
    ForEach-Object {
        $d = Join-Path $_.FullName 'LocalCache\Roaming\Claude'
        if (Test-Path $d) { $configDirs += $d }
    }

foreach ($dir in $configDirs) {
    $cfgPath = Join-Path $dir 'claude_desktop_config.json'
    $cfg = $null
    if (Test-Path $cfgPath) {
        $raw = [IO.File]::ReadAllText($cfgPath)
        Copy-Item $cfgPath "$cfgPath.bak" -Force
        if ($raw.Trim()) {
            try { $cfg = $raw | ConvertFrom-Json }
            catch { throw "Your Claude Desktop config is not valid JSON: $cfgPath (a backup was saved as .bak). Fix or delete it and run again." }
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
    Say "      Claude Desktop: updated $cfgPath" 'Gray'
    $registered += 'Claude Desktop'
}

# 3b. Claude Code (CLI) -------------------------------------------------------
if (-not $env:BTWIN_SKIP_CLAUDE_CODE -and (Get-Command claude -ErrorAction SilentlyContinue)) {
    & claude mcp remove --scope user $ServerName 2>$null | Out-Null
    & claude mcp add --scope user $ServerName -- $uvx --from $Source btwin-mcp | Out-Null
    Say '      Claude Code: registered (user scope)' 'Gray'
    $registered += 'Claude Code'
}

# 3c. ChatGPT desktop / OpenAI Codex (shared TOML config) --------------------
$codexHome = $env:CODEX_HOME
if (-not $codexHome) { $codexHome = Join-Path $env:USERPROFILE '.codex' }
if (-not $env:BTWIN_SKIP_CODEX -and ((Test-Path $codexHome) -or (Get-Command codex -ErrorAction SilentlyContinue))) {
    New-Item -ItemType Directory -Force -Path $codexHome | Out-Null
    $toml = Join-Path $codexHome 'config.toml'
    if (Test-Path $toml) { Copy-Item $toml "$toml.bak" -Force }
    $py = @'
import json, os, re, sys
path, name, uvx, source = sys.argv[1:5]
text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
# Drop the previous [mcp_servers.<name>] table (its sub-tables, e.g. .env, are kept).
text = re.sub(r"(?ms)^\[mcp_servers\." + re.escape(name) + r"\][ \t]*\r?\n.*?(?=^\[|\Z)", "", text).rstrip()
block = ("[mcp_servers.%s]\ncommand = %s\nargs = %s\nstartup_timeout_sec = 120\n"
         % (name, json.dumps(uvx), json.dumps(["--from", source, "btwin-mcp"])))
open(path, "w", encoding="utf-8", newline="\n").write((text + "\n\n" if text else "") + block)
'@
    $py | & $uv run --no-project --quiet python - $toml $ServerName $uvx $Source
    if ($LASTEXITCODE -ne 0) { throw "Could not update $toml (a backup was saved as .bak)." }
    Say "      ChatGPT desktop / Codex: updated $toml" 'Gray'
    $registered += 'ChatGPT desktop / Codex'
}

$docs = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'BTWIN'
Say "`nDone! BTWIN is installed." 'Green'
if ($registered.Count -gt 0) {
    Say ("  -> Registered in: " + ($registered -join ', ')) 'Green'
    Say '  -> Restart these applications completely (tray icon > Quit) and open them again.' 'Green'
} else {
    Say '  -> No MCP client was found. Install and open Claude Desktop or ChatGPT desktop once,' 'Yellow'
    Say '     then run this installer again, or add BTWIN to your client manually:' 'Yellow'
    Say "     command: $uvx" 'Yellow'
    Say "     args:    --from $Source btwin-mcp" 'Yellow'
}
Say "  -> Files created by BTWIN are saved in: $docs`n" 'Green'
