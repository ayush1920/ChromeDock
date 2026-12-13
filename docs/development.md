[ChromeDock](../README.md) / Architecture and testing

# Architecture and testing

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
