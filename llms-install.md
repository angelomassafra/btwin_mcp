# Installing BTWIN MCP — instructions for AI agents

These steps are for an AI agent that can run commands on the user's computer
(Claude Code, OpenAI Codex, GitHub Copilot agent mode, Gemini CLI, Cline, …) and that
a user has asked to "install this MCP". The user is usually **not a programmer**: do the
work, keep explanations short, and do not ask them to edit files.

BTWIN is a local MCP server (stdio transport) started with:

```
uvx --from https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip btwin-mcp
```

## 1. Run the official installer for the user's OS

It installs [uv](https://docs.astral.sh/uv/) if missing, downloads BTWIN with its
Python dependencies (no system Python needed) and registers the `btwin` server in every
supported client it finds: Claude Desktop (`claude_desktop_config.json`), Claude Code
(user scope) and ChatGPT desktop / OpenAI Codex (`~/.codex/config.toml`). Other
servers and settings are kept; each modified file is backed up as `.bak`. It is safe to
run again (that is also how BTWIN is updated).

**Windows (PowerShell):**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install-windows.ps1 | iex"
```

**macOS / Linux:**

```bash
curl -LsSf https://raw.githubusercontent.com/angelomassafra/btwin_mcp/main/install/install.sh | sh
```

The first run takes 1–3 minutes. Success ends with `Done! BTWIN is installed.` followed
by the list of clients in which BTWIN was registered.

## 2. Register BTWIN in the client you are running in, if the installer did not

If the installer reports that no client was found, or if you are running in a client it
does not configure, register the server in that client's own MCP configuration using
the absolute path of `uvx` printed by the installer:

- Claude Code: `claude mcp add --scope user btwin -- <uvx> --from <zip-url> btwin-mcp`
- OpenAI Codex / ChatGPT desktop: `codex mcp add btwin -- <uvx> --from <zip-url> btwin-mcp`,
  or a `[mcp_servers.btwin]` table in `~/.codex/config.toml` with `command`, `args` and
  `startup_timeout_sec = 120`
- VS Code (GitHub Copilot): an entry under `"servers"` in `.vscode/mcp.json` (or the
  user-level `mcp.json`)
- Cursor, Gemini CLI, LM Studio, Cline and other JSON-configured clients: an entry under
  `"mcpServers"` in the client's MCP config file:

  ```json
  "btwin": {
    "command": "<absolute path of uvx>",
    "args": ["--from", "https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip", "btwin-mcp"]
  }
  ```

`<zip-url>` is `https://github.com/angelomassafra/btwin_mcp/archive/refs/heads/main.zip`.
The default `uvx` location is `%USERPROFILE%\.local\bin\uvx.exe` on Windows and
`~/.local/bin/uvx` on macOS/Linux.

Verify with `<uvx> --from <zip-url> btwin-mcp --version` (prints `btwin-mcp <version>`).

The ChatGPT web and mobile apps only accept remote HTTPS MCP servers: they cannot start
BTWIN. Suggest the ChatGPT desktop app instead.

## 3. Tell the user what to do next

- Fully quit and reopen the desktop clients that were configured (Windows: tray icon →
  Quit; macOS: Cmd+Q). In CLI agents, start a new session and check `/mcp`.
- Files created by BTWIN are saved in **Documents/BTWIN** (override with the
  `BTWIN_WORKDIR` environment variable).
- A first prompt to try: *"Use BTWIN to build a small building with 2 floors and 3 rooms
  per floor, save it as `test.json` and draw its graph as `test.png`."*

The server exposes two tools: `btwin_help` (search the API) and `btwin_exec`
(run a Python script with the BTWIN API pre-loaded).
