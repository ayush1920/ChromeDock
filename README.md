<div align="center">

<a href="https://github.com/ayush1920/ChromeDock">
  <img src="assets/banner.svg" alt="ChromeDock — Dock into an existing Chrome instance." width="100%" />
</a>

<br />

<p>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" /></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-Model%20Context%20Protocol-0F172A?style=for-the-badge&logo=anthropic&logoColor=38BDF8" alt="MCP" /></a>
  <a href="https://playwright.dev/python/"><img src="https://img.shields.io/badge/Tools-38%20Playwright%20%26%20CDP-2EAD33?style=for-the-badge&logo=playwright&logoColor=white" alt="38 Playwright and CDP Tools" /></a>
  <img src="https://img.shields.io/badge/Transport-Persistent%20WebSocket-0EA5E9?style=for-the-badge" alt="Persistent WebSocket" />
  <img src="https://img.shields.io/badge/Runtime-Zero%20Node.js-F59E0B?style=for-the-badge" alt="Zero Node.js" />
</p>

<h3><strong>Dock into an existing Chrome instance.</strong></h3>

<p>
  Pure-Python MCP server that locks onto your already-running, signed-in Chrome window over a
  <strong>single, deterministically enforced persistent WebSocket CDP session</strong> — giving AI agents
  38 Playwright &amp; DevTools tools with <strong>one Chrome approval prompt, never repeated</strong>.
</p>

<p>
  <a href="#why-chromedock">Why ChromeDock</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#mcp-client-setup">MCP Clients</a> •
  <a href="#complete-tool-catalog-38-tools">38 Tools</a> •
  <a href="#configuration">Configuration</a> •
  <a href="#security--privacy-guardrails">Security</a>
</p>

</div>

---

## Why ChromeDock?

Modern Chrome (136+) shows a manual **"Allow debugging connection?"** confirmation popup every time a new CDP WebSocket handshake opens. Standard browser automation tools and careless AI agents constantly trigger approval fatigue because they spawn ephemeral scripts, reconnect on every turn, or probe `127.0.0.1:9222` from the shell.

**ChromeDock** eliminates that friction at the protocol level inside [`chromedock.py`](chromedock.py):

| Capability | Typical Ephemeral CDP / Browser Tools | **ChromeDock** |
| :--- | :--- | :--- |
| **Chrome Approval Prompts** | Pops up repeatedly on every tool call or turn | **Approve once** — multiplexed over one persistent `ws://` socket |
| **Session Continuity** | Launches blank headless browsers (logged out) | **Docks into your live, signed-in Chrome window** |
| **Agent Discipline** | Agents can skip handshakes or churn connections | **Deterministic WebSocket gate** + churn & uptime telemetry |
| **Accidental Disconnects** | Agents close the connection after each task | **Blocked by default** (`CHROMEDOCK_KEEP_WEBSOCKET_ALIVE=1`) |
| **DevTools Visibility** | Basic clicks & screenshots only | **Console logs, Network bodies, WebSocket frames, live DOM, ARIA, raw CDP** |
| **Dependencies** | Heavy Node.js / npm toolchains | **Pure Python (`mcp` + `playwright`) — zero Node.js** |

---

## Architecture

```mermaid
flowchart LR
    subgraph Agents["AI Clients & Coding Agents"]
        A1["Claude Code"]
        A2["VS Code Copilot"]
        A3["Cursor / Windsurf"]
        A4["Custom MCP Client"]
    end

    subgraph Server["ChromeDock (chromedock.py — Pure Python)"]
        G["Deterministic WS Gate<br/>require_persistent_websocket()"]
        T["Agent Identity &amp; Uptime<br/>chromedock_9222.json"]
        M["38 Playwright &amp; DevTools Tools<br/>Cached Page → targetId Map"]
        G --> T --> M
    end

    subgraph Chrome["Existing Signed-In Chrome (:9222)"]
        C1["Live Tabs &amp; Auth Sessions"]
        C2["Console &amp; PageError Stream"]
        C3["Network &amp; WS Frame Buffer"]
        C4["Persistent CDPSession"]
    end

    Agents -- "MCP over stdio" --> Server
    Server == "1 Single Persistent WebSocket<br/>ws://127.0.0.1:9222/devtools/browser/&lt;id&gt;" ==> Chrome
```

---

## Deterministic Persistent WebSocket Enforcement

### 1. Mandatory Persistent WebSocket Gate (`require_persistent_websocket`)
Agents **cannot** skip the WebSocket handshake. Calling any browser tool (`list_tabs`, `select_tab`, `inspect_page`, `get_console_logs`, `get_network_requests`, `modify_dom`, `click`, `fill`, `cdp_send`, etc.) before docking raises an immediate, deterministic error instructing the agent to establish and keep a live session:

```text
RuntimeError: You are trying to connect to ChromeDock MCP (calling `list_tabs`) without maintaining a persistent WebSocket connection (detected agent: 'claude-code', live_connection_uptime: 0.0s). You MUST NOT skip the WebSocket handshake or make stateless single-call probes. Call `connect_websocket(agent_id='<your-agent-name>')` or `connect_browser(prefer_websocket=True, agent_id='<your-agent-name>')` FIRST to establish a persistent `ws://127.0.0.1:<port>/devtools/browser/<id>` session, and keep that connection alive.
```

### 2. Agent Identification & Live Uptime Telemetry (`detect_agent_identity`)
Every docked session identifies the calling agent (`agent_id` passed explicitly or fingerprinted automatically via `CHROMEDOCK_AGENT_ID`, `MCP_CLIENT_NAME`, `CLAUDE_CODE`, `CURSOR_TRACE_ID`, `VSCODE_PID`, `WINDSURF_SESSION`, or parent PID `ppid`) and tracks:
- **`connection_uptime_seconds` & `connection_uptime_human`** — exact live duration of the docked WebSocket (e.g. `"4m 18s"`).
- **`tool_calls_on_connection`** — total MCP calls multiplexed across the active handshake.
- **`handshake_count` & `redundant_connect_attempts`** — catches redundant `connect_websocket` / `connect_browser` calls and reuses the live socket with a warning instead of opening a second CDP connection.
- **Cross-Process Churn Detection** — records recent handshakes in a local temp state file (`chromedock_9222.json`) and warns if an agent spawns short-lived connections within 60 seconds.

### 3. Disconnect Protection (`CHROMEDOCK_KEEP_WEBSOCKET_ALIVE=1`)
If an agent tries to call `disconnect_browser()` at the end of a turn without `force=True`, ChromeDock blocks the close so your approved WebSocket stays hot for the next prompt:

```text
You are trying to close the ChromeDock MCP connection instead of maintaining a persistent WebSocket connection (agent='claude-code', live for 3m 12s). Disconnecting forces the user to re-approve Chrome on the next tool call. Keep this persistent WebSocket connection alive.
```

### 4. Cached `Page → targetId` Mapping & Live Event Listeners
Once a tab's `targetId` is resolved, `ChromeDockHandler` caches the `Page` handle and binds persistent Playwright listeners (`console`, `pageerror`, `request`, `response`, `requestfailed`, `websocket`, `dialog`). Subsequent calls stream live telemetry with zero per-call CDP session churn.

---

## Quick Start

### 1. Install ChromeDock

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

### 2. Launch Chrome with Remote Debugging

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

---

## Agent Workflow

Every agent follows the same clean 3-step docking sequence:

1. **Dock Once** — Call `connect_websocket(agent_id="your-agent-name")` (or `connect_browser(prefer_websocket=True, agent_id="your-agent-name")`).
2. **Pick a Tab** — Call `list_tabs()` and `select_tab(tab_id)` to target the user's open Chrome tab and ensure telemetry listeners are attached.
3. **Inspect & Automate** — Multiplex any of the **38 tools** below over the live WebSocket without reconnecting or calling `disconnect_browser()`.

### Keeping browser results small

Telemetry starts when the tab is attached. Check `coverage` before treating a missing result as evidence. The console, request and WebSocket buffers each retain the latest 500 entries by default. Clearing a buffer starts a new history.

- `matched` counts retained matches before paging. `next_offset` skips newer matches. Active buffers can move between calls. Use `text_filter` for case-insensitive console search, or narrow requests with `url_filter` and `status_filter`.
- For `omitted_groups` or clipped previews, request the same slice with `compact=False`. A client can also truncate output after delivery. Keep limits small.
- `evicted` counts overwritten entries. `capture_clipped` counts shortened fields (console messages and frames over 4,000 characters, POST data over 2,000). These cannot be recovered by enlarging a preview. Reproduce the event with the tab attached when safe.
- For a long response body, call `get_network_response_body` with a small `max_chars` and pass the returned `next_offset` as `offset` until it is null.

Start with one region. Use its revision for the next check after an interaction.

```python
page_context(tab_id, root_selector="main", max_chars=1200)
# Copy the revision printed on the first line.
page_context(tab_id, root_selector="main", max_chars=1200, since_revision="0123456789abcdef")
get_network_requests(tab_id, resource_type="fetch", compact=True)
get_console_logs(tab_id, level="error", compact=True)
```

- `page_context` defaults to `body` and 1,600 characters (range 256–8,000). The selector must match one element. Geometry is x, y, width, height in CSS pixels. Scroll and overflow are horizontal, vertical pairs. The outline skips form values and editable text. Visible text and labels can still contain sensitive information.
- The revision covers the tab, selector, budget and returned excerpt. Changes outside a truncated excerpt can go undetected. Narrow the selector or use `inspect_page`, `accessibility_snapshot` or a screenshot for more detail. ChromeDock stores no snapshot for repeat checks.
- Error counts always reflect the tab's current telemetry buffers, including console exceptions, failed requests and HTTP status codes of 400 or higher. They can change independently of the excerpt.
- `compact=True` groups the last `limit` matching entries, showing the ten most recent groups. `count` counts entries and `distinct` counts groups. Network groups use method, URL without credentials, query or fragment, resource type and status. They include the latest request ID and omit headers and bodies. Console groups use level and message. Text and URL previews are capped at 160 characters. Omit `compact` to retain the original detailed format.

---

## Complete Tool Catalog (38 Tools)

| Category | Count | Tools |
| :--- | :---: | :--- |
| **Dock & Session Control** | 4 | `connect_websocket`, `connect_browser`, `connection_status`, `disconnect_browser` |
| **Tab Management** | 3 | `list_tabs`, `select_tab`, `manage_tabs` |
| **Console Stream** | 2 | `get_console_logs`, `clear_console_logs` |
| **Network & WebSockets** | 5 | `get_network_requests`, `get_network_response_body`, `clear_network_requests`, `get_websocket_frames`, `route_network` |
| **DOM & Accessibility** | 7 | `page_context`, `inspect_page`, `accessibility_snapshot`, `query_selector_all`, `modify_dom`, `get_computed_styles`, `evaluate_js` |
| **Playwright Interactions** | 10 | `navigate`, `click`, `fill`, `select_option`, `press_key`, `hover`, `drag_and_drop`, `wait_for_selector`, `handle_dialog`, `upload_file` |
| **Storage, Artifacts & Raw CDP** | 7 | `screenshot`, `get_storage_state`, `set_storage_item`, `save_pdf`, `start_tracing`, `stop_tracing`, `cdp_send` |

<details>
<summary><strong>Expand detailed tool descriptions &amp; safety annotations</strong></summary>

#### Dock & Session Control
- `connect_websocket` *(Read-Only)* — Establish and lock the persistent `ws://127.0.0.1:<port>/devtools/browser/<id>` session for an `agent_id`.
- `connect_browser` *(Read-Only)* — Attach to existing Chrome over a persistent WebSocket CDP session (reuses active connection if already docked).
- `connection_status` *(Read-Only)* — Report live connection state, detected `agent_id`, uptime (`seconds` & human-readable), tool calls, and attached tabs.
- `disconnect_browser` *(Read-Only)* — Guarded disconnect (blocked unless `force=True` when `CHROMEDOCK_KEEP_WEBSOCKET_ALIVE=1`).

#### Tab Management
- `list_tabs` *(Read-Only)* — List open tabs with cached `tab_id`s, titles, and sanitized URLs.
- `select_tab` *(Read-Only)* — Bind telemetry listeners to a `tab_id` and return title, URL, buffer counts, and uptime.
- `manage_tabs` *(Action)* — Run `new`, `close`, `activate`, `reload`, `go_back`, or `go_forward`.

#### Console & Network Telemetry
- `get_console_logs` / `clear_console_logs` *(Read-Only)* — Stream, filter by level (`log`, `info`, `warn`, `error`, `pageerror`), or clear captured console messages.
- `get_network_requests` / `clear_network_requests` *(Read-Only)* — Inspect or clear captured HTTP/XHR/Fetch requests filtered by resource type, status code, or URL substring.
- `get_network_response_body` *(Read-Only)* — Read the decoded response body for a captured `request_id`.
- `get_websocket_frames` *(Read-Only)* — Inspect page-level WebSocket open events plus sent and received frames.
- `route_network` *(Action)* — Intercept, mock (`fulfill`), `abort`, `continue`, or `unroute` network requests by URL pattern.

#### DOM, Styles & Accessibility
- `page_context` *(Read-Only)* — Read a bounded outline and tab error counts, optionally omitting an unchanged excerpt.
- `inspect_page` *(Read-Only)* — Extract visible text and interactive controls (excluding input values).
- `accessibility_snapshot` *(Read-Only)* — Capture the Playwright ARIA accessibility snapshot of the page or a root selector.
- `query_selector_all` *(Read-Only)* — Query matching DOM elements with tags, classes, attributes, visibility, and bounding boxes.
- `modify_dom` *(Action)* — Mutate live DOM elements (`set_text`, `set_html`, `set_attribute`, `remove_attribute`, `add_class`, `remove_class`, `set_style`, `remove`).
- `get_computed_styles` *(Read-Only)* — Read computed CSS styles and layout box geometry for an element.
- `evaluate_js` *(Action)* — Evaluate a JavaScript expression or function in the active tab context.

#### Playwright Interactions
- `navigate`, `click`, `fill`, `select_option`, `press_key`, `hover`, `drag_and_drop`, `handle_dialog`, `upload_file` *(Action)* — Full interactive automation suite directly on your existing Chrome tab.
- `wait_for_selector` *(Read-Only)* — Wait for an element to reach `attached`, `detached`, `visible`, or `hidden`.

#### Storage, Artifacts & Raw CDP
- `screenshot` *(Read-Only)* — Capture viewport, full-page, or element PNG screenshots.
- `get_storage_state` *(Read-Only)* — Inspect cookie metadata (values redacted), `localStorage`, and `sessionStorage`.
- `set_storage_item` *(Action)* — Write keys to `localStorage` or `sessionStorage`.
- `save_pdf` *(Action)* — Export the current tab as a PDF.
- `start_tracing` / `stop_tracing` *(Action)* — Record and save Playwright trace archives (`artifacts/trace.zip`).
- `cdp_send` *(Action)* — Send raw Chrome DevTools Protocol commands (`<Domain>.<command>`) over the tab's persistent `CDPSession`.

</details>

---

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

---

## Development & Testing

Run the full unit test suite (works even in isolated Python environments without Chrome running):

```bash
python -m unittest -v
```

Set `CHROMEDOCK_CONTEXT_TEST=1` to include the isolated page outline test. It uses a synthetic page in a separate headless browser. It defaults to Playwright Chromium. Set `CHROMEDOCK_TEST_CHROMIUM` to use an existing Chromium executable.

Run including the live stdio MCP + Chrome integration test (requires Chrome running on port `9222`):

```powershell
$env:CHROMEDOCK_LIVE_TEST="1"
python -m unittest -v
```
