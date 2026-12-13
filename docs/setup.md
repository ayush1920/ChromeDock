[ChromeDock](../README.md) / Installation and client setup

# Installation and client setup

## 1. Install ChromeDock

Requires **Python 3.11+** (`mcp` and `playwright` only — zero Node.js or npm):

**Clone & install locally (recommended for IDE workspaces):**
```powershell
git clone https://github.com/ayush1920/ChromeDock.git
cd ChromeDock
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

**Or install directly from GitHub:**
```bash
pip install git+https://github.com/ayush1920/ChromeDock.git
```

## 2. Launch Chrome with Remote Debugging

Start Chrome with a dedicated profile directory and loopback debugging on port `9222`:

<details open>
<summary><strong>Windows (PowerShell)</strong></summary>

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 `
  --remote-debugging-address=127.0.0.1 `
  --user-data-dir="C:\BrowserProfiles\chromedock" `
  --profile-directory="Default"
```

</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --remote-debugging-port=9222 \
  --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$HOME/.chromedock-profile" \
  --profile-directory="Default"
```

</details>

<details>
<summary><strong>Linux</strong></summary>

```bash
google-chrome \
  --remote-debugging-port=9222 \
  --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$HOME/.chromedock-profile" \
  --profile-directory="Default"
```

</details>

> **Tip:** If you use Chrome's built-in `chrome://inspect` / `DevToolsActivePort` flow, point `CHROMEDOCK_USER_DATA_DIR` or `CHROMEDOCK_DEVTOOLS_ACTIVE_PORT` to your profile directory. Approve Chrome's debugging prompt **once** on first dock — the WebSocket stays open across all subsequent agent tasks.

---

## MCP Client Setup

### VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "chromedock": {
      "type": "stdio",
      "command": "${workspaceFolder}/.venv/Scripts/python.exe",
      "args": ["-m", "chromedock"],
      "cwd": "${workspaceFolder}",
      "env": {
        "CHROMEDOCK_CDP_PORT": "9222",
        "CHROMEDOCK_ALLOW_ACTIONS": "1",
        "CHROMEDOCK_KEEP_WEBSOCKET_ALIVE": "1"
      }
    }
  }
}
```

### Claude Code / Cursor / Windsurf / Generic MCP Clients

If installed globally or into a dedicated venv, point your client to the `chromedock` console script (or `python -m chromedock`):

```json
{
  "mcpServers": {
    "chromedock": {
      "command": "chromedock",
      "env": {
        "CHROMEDOCK_CDP_PORT": "9222",
        "CHROMEDOCK_ALLOW_ACTIONS": "1",
        "CHROMEDOCK_KEEP_WEBSOCKET_ALIVE": "1"
      }
    }
  }
}
```

## Configuration

| Environment Variable | Default | Description |
| :--- | :--- | :--- |
| `CHROMEDOCK_CDP_PORT` | `9222` | Local Chrome remote debugging port (`1..65535`). |
| `CHROMEDOCK_ALLOW_ACTIONS` | `1` | Set to `0` to run ChromeDock in strict read-only inspection mode. |
| `CHROMEDOCK_KEEP_WEBSOCKET_ALIVE` | `1` | Blocks accidental `disconnect_browser()` calls unless `force=True`. |
| `CHROMEDOCK_AGENT_ID` | *auto-detected* | Explicit agent label shown in connection status and telemetry. |
| `CHROMEDOCK_USER_DATA_DIR` | *OS default* | Chrome user data directory searched for `DevToolsActivePort`. |
| `CHROMEDOCK_DEVTOOLS_ACTIVE_PORT` | *auto-discovered* | Direct path to Chrome's `DevToolsActivePort` file. |
| `CHROMEDOCK_LIVE_TEST` | *unset* | Set to `1` to enable live Chrome integration tests in `test_chromedock.py`. |

---

## Security & Privacy Guardrails

- **Loopback-Only WebSocket Validation** — Explicit and discovered `ws://` endpoints are strictly validated to `127.0.0.1` / `localhost` on the configured port.
- **No Password Injection** — `fill` explicitly blocks `<input type="password">` fields so credentials stay inside Chrome, never in MCP transcripts.
- **URL & Credential Redaction** — Query strings, URL fragments, and embedded userinfo credentials are stripped from tab lists, network logs, and inspection responses.
- **Safe Navigation Rules** — `navigate` and `manage_tabs(action="new")` allow only `http://` and `https://` URLs without embedded credentials (blocking `javascript:` and `file://`).
- **Read-Only Mode Available** — Set `CHROMEDOCK_ALLOW_ACTIONS=0` to disable every mutating tool before it ever touches a page.
- **Cookie Value Redaction** — `get_storage_state` exposes cookie metadata (`name`, `domain`, `path`, `httpOnly`, `secure`, `sameSite`) without dumping raw secret cookie values.
