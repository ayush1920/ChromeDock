[ChromeDock](../README.md) / Tool catalog

# Tool catalog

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

## Dock & Session Control
- `connect_websocket` *(Read-Only)* — Establish and lock the persistent `ws://127.0.0.1:<port>/devtools/browser/<id>` session for an `agent_id`.
- `connect_browser` *(Read-Only)* — Attach to existing Chrome over a persistent WebSocket CDP session (reuses active connection if already docked).
- `connection_status` *(Read-Only)* — Report live connection state, detected `agent_id`, uptime (`seconds` & human-readable), tool calls, and attached tabs.
- `disconnect_browser` *(Read-Only)* — Guarded disconnect (blocked unless `force=True` when `CHROMEDOCK_KEEP_WEBSOCKET_ALIVE=1`).

## Tab Management
- `list_tabs` *(Read-Only)* — List open tabs with cached `tab_id`s, titles, and sanitized URLs.
- `select_tab` *(Read-Only)* — Bind telemetry listeners to a `tab_id` and return title, URL, buffer counts, and uptime.
- `manage_tabs` *(Action)* — Run `new`, `close`, `activate`, `reload`, `go_back`, or `go_forward`.

## Console & Network Telemetry
- `get_console_logs` / `clear_console_logs` *(Read-Only)* — Stream, filter by level (`log`, `info`, `warn`, `error`, `pageerror`), or clear captured console messages.
- `get_network_requests` / `clear_network_requests` *(Read-Only)* — Inspect or clear captured HTTP/XHR/Fetch requests filtered by resource type, status code, or URL substring.
- `get_network_response_body` *(Read-Only)* — Read the decoded response body for a captured `request_id`.
- `get_websocket_frames` *(Read-Only)* — Inspect page-level WebSocket open events plus sent and received frames.
- `route_network` *(Action)* — Intercept, mock (`fulfill`), `abort`, `continue`, or `unroute` network requests by URL pattern.

## DOM, Styles & Accessibility
- `page_context` *(Read-Only)* — Read a bounded outline and tab error counts, optionally omitting an unchanged excerpt.
- `inspect_page` *(Read-Only)* — Extract visible text and interactive controls (excluding input values).
- `accessibility_snapshot` *(Read-Only)* — Capture the Playwright ARIA accessibility snapshot of the page or a root selector.
- `query_selector_all` *(Read-Only)* — Query matching DOM elements with tags, classes, attributes, visibility, and bounding boxes.
- `modify_dom` *(Action)* — Mutate live DOM elements (`set_text`, `set_html`, `set_attribute`, `remove_attribute`, `add_class`, `remove_class`, `set_style`, `remove`).
- `get_computed_styles` *(Read-Only)* — Read computed CSS styles and layout box geometry for an element.
- `evaluate_js` *(Action)* — Evaluate a JavaScript expression or function in the active tab context.

## Playwright Interactions
- `navigate`, `click`, `fill`, `select_option`, `press_key`, `hover`, `drag_and_drop`, `handle_dialog`, `upload_file` *(Action)* — Full interactive automation suite directly on your existing Chrome tab.
- `wait_for_selector` *(Read-Only)* — Wait for an element to reach `attached`, `detached`, `visible`, or `hidden`.

## Storage, Artifacts & Raw CDP
- `screenshot` *(Read-Only)* — Capture viewport, full-page, or element PNG screenshots.
- `get_storage_state` *(Read-Only)* — Inspect cookie metadata (values redacted), `localStorage`, and `sessionStorage`.
- `set_storage_item` *(Action)* — Write keys to `localStorage` or `sessionStorage`.
- `save_pdf` *(Action)* — Export the current tab as a PDF.
- `start_tracing` / `stop_tracing` *(Action)* — Record and save Playwright trace archives (`artifacts/trace.zip`).
- `cdp_send` *(Action)* — Send raw Chrome DevTools Protocol commands (`<Domain>.<command>`) over the tab's persistent `CDPSession`.

</details>
