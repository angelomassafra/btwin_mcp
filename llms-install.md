# Installing BTWIN MCP — instructions for AI assistants

These steps are for an AI assistant (Claude Code, Claude Desktop with a shell tool,
Cline, etc.) that a user has asked to "install this MCP". The user is usually **not a
programmer**: do the work, keep explanations short, and do not ask them to edit files.

## 1. Run the official installer for the user's OS

It installs [uv](https://docs.astral.sh/uv/) if missing, downloads BTWIN with its
Python dependencies (no system Python needed), registers the `btwin` server in
Claude Desktop's `claude_desktop_config.json` (keeping other servers and saving a
`.bak` backup) and, if the `claude` CLI is present, in Claude Code (user scope).
It is safe to run again (that is also how BTWIN is updated).

**Windows (PowerShell):**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install-windows.ps1 | iex"
```

**macOS / Linux:**

```bash
curl -LsSf https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install.sh | sh
```

The first run takes 1–3 minutes. Success ends with `Done! BTWIN is installed.`

## 2. If the installer cannot be used

Register the server manually. It needs only `uvx` (from uv):

- Claude Code:
  `claude mcp add --scope user btwin -- uvx --from https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip btwin-mcp`
- Any other MCP client: add to its `mcpServers` config

  ```json
  "btwin": {
    "command": "uvx",
    "args": ["--from", "https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip", "btwin-mcp"]
  }
  ```

  Use the absolute path of `uvx` if the client cannot find it on `PATH`
  (`%USERPROFILE%\.local\bin\uvx.exe` on Windows, `~/.local/bin/uvx` on macOS/Linux).

Verify with: `uvx --from https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip btwin-mcp --version`
(prints `btwin-mcp <version>`).

## 3. Tell the user what to do next

- **Claude Desktop:** fully quit it (Windows: tray icon → Quit; macOS: Cmd+Q) and reopen it.
- **Claude Code:** start a new session (or run `/mcp` to check that `btwin` is connected).
- Files created by BTWIN are saved in **Documents/BTWIN** (override with the `BTWIN_WORKDIR` env var).
- A good first prompt: *"Use BTWIN to build a small building with 2 floors and 3 rooms
  per floor, save it as `test.json` and draw its graph as `test.png`."*

The server exposes two tools: `btwin_help` (search the API) and `btwin_exec`
(run a Python script with the BTWIN API pre-loaded).
