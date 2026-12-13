[ChromeDock](../README.md) / Tool result compression

# Tool result compression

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

## Find a missing console error

Search the retained messages first. If the preview is too short, repeat the same search in detail. To read older matches, use the latest coverage.next_offset when present.

```python
get_console_logs(tab_id, text_filter="timeout", compact=True, limit=5)
get_console_logs(tab_id, text_filter="timeout", compact=False, limit=5)
get_console_logs(tab_id, text_filter="timeout", limit=5, offset=next_offset)
```

## Benchmark method

The README compares tool return values in an isolated test with a mocked connection and a real headless Chromium page. Count strings directly and serialize objects with Python's `json.dumps(result, separators=(',', ':'))`. Compute the reduction as `100 * (1 - compact / detailed)`.

- Render 200 consecutive buttons labelled Action 0 through Action 199. Compare default `inspect_page` (up to 100 controls) with default `page_context` on the body. Pass the returned revision to the next call without changing the page. The 90-character reply is 94.2% smaller than the first outline.
- Record 100 console errors saying `Request timed out` and 100 successful GET fetches to `https://example.org/search?q=N` with request IDs and N from 0 through 99. Compare each default telemetry call with `compact=True`. Each sample collapses into one group, a favorable case for compression.
- These figures exclude client formatting and protocol overhead. They measure output size only. The session reuse example assumes an existing authenticated tab and counts additional tabs and login prompts during attachment.
