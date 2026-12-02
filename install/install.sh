#!/bin/sh
# BTWIN MCP - macOS / Linux installer
# Installs uv (if missing), downloads BTWIN and registers it in Claude Desktop
# (and in Claude Code, if present). Safe to run again: it also updates BTWIN.
#
# One-line install (Terminal):
#   curl -LsSf https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install.sh | sh
set -eu

SOURCE="${BTWIN_SOURCE:-https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip}"
SERVER_NAME="btwin"

say() { printf '\033[36m%s\033[0m\n' "$1"; }
ok()  { printf '\033[32m%s\033[0m\n' "$1"; }

say ""
say "=== BTWIN MCP installer ==="
say ""

# 1. uv -----------------------------------------------------------------------
UVX="$(command -v uvx 2>/dev/null || true)"
[ -z "$UVX" ] && [ -x "$HOME/.local/bin/uvx" ] && UVX="$HOME/.local/bin/uvx"
[ -z "$UVX" ] && [ -x "$HOME/.cargo/bin/uvx" ] && UVX="$HOME/.cargo/bin/uvx"
if [ -z "$UVX" ]; then
    say "[1/3] Installing uv (Python package manager by Astral)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    UVX="$HOME/.local/bin/uvx"
    [ -x "$UVX" ] || UVX="$(command -v uvx 2>/dev/null || true)"
    [ -n "$UVX" ] || { echo "uv installation failed. See https://docs.astral.sh/uv/"; exit 1; }
else
    say "[1/3] uv already installed: $UVX"
fi
UV="$(dirname "$UVX")/uv"

# 2. Download BTWIN now so Claude starts it instantly -------------------------
say "[2/3] Downloading BTWIN and its dependencies (first time: 1-3 minutes)..."
"$UVX" --refresh --from "$SOURCE" btwin-mcp --version

# 3. Register in Claude Desktop ----------------------------------------------
say "[3/3] Registering BTWIN in Claude Desktop..."
case "$(uname -s)" in
    Darwin) CFG_DIR="$HOME/Library/Application Support/Claude" ;;
    *)      CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/Claude" ;;
esac
mkdir -p "$CFG_DIR"
CFG="$CFG_DIR/claude_desktop_config.json"
[ -f "$CFG" ] && cp "$CFG" "$CFG.bak"

# Edit the JSON with the Python that uv manages (no system Python needed).
"$UV" run --no-project --quiet python - "$CFG" "$SERVER_NAME" "$UVX" "$SOURCE" <<'PY'
import json, sys, os
cfg_path, name, uvx, source = sys.argv[1:5]
cfg = {}
if os.path.exists(cfg_path):
    text = open(cfg_path, encoding="utf-8").read().strip()
    if text:
        try:
            cfg = json.loads(text)
        except json.JSONDecodeError:
            sys.exit(f"Your Claude config is not valid JSON: {cfg_path} (backup saved as .bak). Fix or delete it and run again.")
cfg.setdefault("mcpServers", {})[name] = {"command": uvx, "args": ["--from", source, "btwin-mcp"]}
with open(cfg_path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2, ensure_ascii=False)
print("      updated", cfg_path)
PY

# Optional: Claude Code CLI
if [ -z "${BTWIN_SKIP_CLAUDE_CODE:-}" ] && command -v claude >/dev/null 2>&1; then
    echo "      Claude Code detected: registering BTWIN there too..."
    claude mcp remove --scope user "$SERVER_NAME" >/dev/null 2>&1 || true
    claude mcp add --scope user "$SERVER_NAME" -- "$UVX" --from "$SOURCE" btwin-mcp >/dev/null
fi

ok ""
ok "Done! BTWIN is installed."
ok "  -> Quit Claude Desktop completely (Cmd+Q on macOS) and open it again."
ok "  -> Files created by BTWIN are saved in: $HOME/Documents/BTWIN"
ok ""
