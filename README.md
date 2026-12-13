![ChromeDock](assets/banner.png)

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-32688e?style=flat-square)](https://www.python.org/downloads/)
[![MCP over stdio](https://img.shields.io/badge/MCP-stdio-334155?style=flat-square)](docs/setup.md)
[![38 browser tools](https://img.shields.io/badge/Browser_tools-38-087f78?style=flat-square)](docs/tools.md)
[![Compact results](https://img.shields.io/badge/Tool_results-compact-087f78?style=flat-square)](docs/compression.md)

**ChromeDock lets an AI agent debug the Chrome tab you already have open.**

**1 connection, 0 new tabs, 0 repeat logins** when the target tab is already signed in and its session is valid. Connect once, list tabs and select the live tab. The agent can inspect your current filters, scroll position and open dialog without reloading the page or replaying your steps.

Chrome must have remote debugging enabled. Sign in once in the dedicated profile. Expired sessions still require authentication, and console and network capture starts at attachment.

[Quick start](#quick-start) | [Client setup](docs/setup.md) | [Tool catalog](docs/tools.md) | [Architecture and tests](docs/development.md)

## Tool result compression

Keep browser output small by asking for the part that matters. ChromeDock does the filtering locally, before results enter the model's context.

| Synthetic workload | Detailed | Compact | Fewer characters |
| --- | ---: | ---: | ---: |
| Page with 200 buttons | 10,584 | 1,561 | 85.3% |
| Same page, unchanged revision | 10,584 | 90 | 99.1% |
| 100 identical console errors | 9,052 | 173 | 98.1% |
| 100 requests to one endpoint | 24,046 | 239 | 99.0% |

Measured in **result characters** before MCP framing. Summaries omit detail. Savings vary with repetition and model tokenization. [Benchmark method](docs/compression.md#benchmark-method)

| When you need to | Use | What comes back |
| --- | --- | --- |
| Check a panel | `page_context` with `root_selector` | A bounded outline, layout measurements and tab-wide error counts |
| Recheck after an action | Pass the last revision as `since_revision` | An unchanged signal instead of a repeated outline when the excerpt matches |
| Find repeated failures | `compact=True` on console or network calls | Up to ten groups with counts and short previews |
| Investigate a missing log | Inspect `coverage`, filter by `text_filter` or follow `next_offset` | A targeted slice and information about capture limits |

An unchanged excerpt only covers the visible result. Compact previews can omit details, and evicted events are gone. [See limits and recovery examples](docs/compression.md).

## Quick start

1. Install with Python 3.11+ in your preferred virtual environment.

   ```sh
   python -m pip install git+https://github.com/ayush1920/ChromeDock.git
   ```

2. [Start Chrome with a dedicated profile and configure your MCP client](docs/setup.md). Keep debugging on loopback. Use `chromedock` as the stdio command or run `python -m chromedock` with the environment's interpreter.

3. Ask the agent to connect once, choose a tab from the list and inspect the relevant region. These are MCP tool calls.

   ```python
   connect_websocket(agent_id="my-agent")
   list_tabs()
   select_tab(tab_id)  # Use the ID returned by list_tabs.
   page_context(tab_id, root_selector="main", max_chars=1200)
   get_console_logs(tab_id, level="error", compact=True, limit=10)
   ```

**Browser access is sensitive.** Actions are enabled by default. Set `CHROMEDOCK_ALLOW_ACTIONS=0` for inspection and only connect trusted clients. Page text and logs can contain private data.
