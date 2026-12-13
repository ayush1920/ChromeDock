import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ModuleNotFoundError:
    ClientSession = None  # type: ignore[misc,assignment]
    StdioServerParameters = None  # type: ignore[misc,assignment]
    stdio_client = None  # type: ignore[misc,assignment]

import chromedock
from chromedock import AGENT_INSTRUCTIONS, ChromeDockHandler, detect_agent_identity, public_url


class ChromeDockHandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.state_file = Path(self.temp_dir.name) / "chromedock_state.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _connected_handler(self, allow_actions: bool = True) -> ChromeDockHandler:
        handler = ChromeDockHandler(allow_actions=allow_actions, state_file=self.state_file)
        handler.browser = MagicMock()
        handler.browser.is_connected.return_value = True
        handler.active_ws_endpoint = "ws://127.0.0.1:9222/devtools/browser/persistent-123"
        handler.connected_at_mono = 100.0
        handler.connected_at_wall = 1700000000.0
        return handler

    async def test_deterministic_gate_blocks_tools_when_websocket_not_maintained(self):
        """Tools must reject calls when the agent has not established a persistent WebSocket connection."""
        handler = ChromeDockHandler(allow_actions=True, state_file=self.state_file)
        with patch("chromedock.handler", handler):
            for tool_call in [
                lambda: chromedock.list_tabs(),
                lambda: chromedock.select_tab("target-1"),
                lambda: chromedock.inspect_page("target-1"),
                lambda: chromedock.page_context("target-1"),
                lambda: chromedock.get_console_logs("target-1"),
                lambda: chromedock.get_network_requests("target-1"),
                lambda: chromedock.modify_dom("target-1", "#app", "set_text", "hi"),
                lambda: chromedock.click("target-1", "button"),
                lambda: chromedock.cdp_send("target-1", "DOM.getDocument"),
            ]:
                with self.assertRaisesRegex(
                    RuntimeError,
                    "trying to connect to ChromeDock MCP .* without maintaining a persistent WebSocket connection",
                ):
                    await tool_call()

    async def test_agent_identification_and_live_uptime_tracking(self):
        with patch.dict(os.environ, {"CHROMEDOCK_AGENT_ID": "env-dock-agent"}, clear=False):
            env_ident = detect_agent_identity()
            self.assertEqual(env_ident["agent_id"], "env-dock-agent")
            self.assertEqual(env_ident["detection_source"], "env:CHROMEDOCK_AGENT_ID")

        with patch.dict(os.environ, {"CLAUDE_CODE": "1"}, clear=False):
            os.environ.pop("CHROMEDOCK_AGENT_ID", None)
            ident = detect_agent_identity()
            self.assertEqual(ident["agent_id"], "claude-code")

        explicit = detect_agent_identity("cursor-composer-agent")
        self.assertEqual(explicit["agent_id"], "cursor-composer-agent")
        self.assertEqual(explicit["detection_source"], "explicit_argument")

        browser = MagicMock()
        browser.is_connected.return_value = True
        driver = MagicMock()
        driver.chromium.connect_over_cdp = AsyncMock(return_value=browser)
        driver.stop = AsyncMock()
        factory = MagicMock()
        factory.start = AsyncMock(return_value=driver)
        handler = ChromeDockHandler(state_file=self.state_file)
        ws_url = "ws://127.0.0.1:9222/devtools/browser/persistent-123"
        with patch("chromedock.async_playwright", return_value=factory), patch.object(
            handler, "websocket_endpoint", return_value=ws_url
        ):
            first = await handler.connect(prefer_websocket=True, agent_id="claude-code-session-1")
            self.assertTrue(first["connected"])
            self.assertEqual(first["agent"]["agent_id"], "claude-code-session-1")
            self.assertGreaterEqual(first["connection_uptime_seconds"], 0.0)
            self.assertIn("connection_uptime_human", first)
            self.assertFalse(first["reused_existing_websocket"])

            # Calling connect again while connected warns the agent and reuses the existing socket
            second = await handler.connect(prefer_websocket=True, agent_id="claude-code-session-1")
            self.assertTrue(second["reused_existing_websocket"])
            self.assertEqual(second["redundant_connect_attempts"], 1)
            self.assertIn("Persistent WebSocket is ALREADY active", second["warning"])

        driver.chromium.connect_over_cdp.assert_awaited_once_with(ws_url, timeout=15000)
        await handler.disconnect()

    async def test_ephemeral_connection_churn_detected_across_handshakes(self):
        browser = MagicMock()
        browser.is_connected.return_value = True
        driver = MagicMock()
        driver.chromium.connect_over_cdp = AsyncMock(return_value=browser)
        driver.stop = AsyncMock()
        factory = MagicMock()
        factory.start = AsyncMock(return_value=driver)
        ws_url = "ws://127.0.0.1:9222/devtools/browser/persistent-123"

        with patch("chromedock.async_playwright", return_value=factory):
            for _ in range(3):
                h = ChromeDockHandler(state_file=self.state_file)
                with patch.object(h, "websocket_endpoint", return_value=ws_url):
                    res = await h.connect(prefer_websocket=True, agent_id="ephemeral-agent")
                await h.disconnect()

        self.assertEqual(res["recent_handshakes_last_60s"], 3)
        self.assertIn("opened 3 separate CDP connections", res["ephemeral_connection_warning"])

    async def test_connect_attaches_to_9222_without_launching(self):
        browser = MagicMock()
        browser.is_connected.return_value = True
        driver = MagicMock()
        driver.chromium.connect_over_cdp = AsyncMock(return_value=browser)
        driver.stop = AsyncMock()
        factory = MagicMock()
        factory.start = AsyncMock(return_value=driver)
        handler = ChromeDockHandler(state_file=self.state_file)
        with patch("chromedock.async_playwright", return_value=factory), patch.object(
            handler, "websocket_endpoint", return_value=None
        ):
            first = await handler.connect()
            self.assertTrue(first["connected"])
            self.assertFalse(first["reused_existing_websocket"])
            self.assertEqual(first["handshake_count"], 1)
            second = await handler.connect()
            self.assertTrue(second["reused_existing_websocket"])
            self.assertEqual(second["handshake_count"], 1)
        driver.chromium.connect_over_cdp.assert_awaited_once_with(
            "http://127.0.0.1:9222", timeout=15000
        )
        driver.chromium.launch.assert_not_called()
        await handler.disconnect()
        driver.stop.assert_awaited_once()
        browser.close.assert_not_called()

    async def test_connect_uses_active_port_when_http_discovery_unavailable(self):
        browser = MagicMock()
        browser.is_connected.return_value = True
        driver = MagicMock()
        driver.chromium.connect_over_cdp = AsyncMock(side_effect=[RuntimeError("404"), browser])
        driver.stop = AsyncMock()
        factory = MagicMock()
        factory.start = AsyncMock(return_value=driver)
        handler = ChromeDockHandler(devtools_active_port="DevToolsActivePort", state_file=self.state_file)
        with patch("chromedock.async_playwright", return_value=factory), patch(
            "chromedock.Path.read_text", return_value="9222\n/devtools/browser/test-browser\n"
        ):
            self.assertTrue((await handler.connect())["connected"])
        self.assertEqual(driver.chromium.connect_over_cdp.await_count, 2)
        driver.chromium.connect_over_cdp.assert_awaited_with(
            "ws://127.0.0.1:9222/devtools/browser/test-browser", timeout=15000
        )
        await handler.disconnect()

    def test_active_port_never_changes_configured_port_or_host(self):
        handler = ChromeDockHandler(devtools_active_port="DevToolsActivePort", state_file=self.state_file)
        for contents in ["9333\n/devtools/browser/test", "9222\nws://remote.example/test", "bad"]:
            with patch("chromedock.Path.read_text", return_value=contents):
                self.assertIsNone(handler.websocket_endpoint())

    async def test_failed_connection_cleans_up(self):
        driver = MagicMock()
        driver.chromium.connect_over_cdp = AsyncMock(side_effect=RuntimeError("failure"))
        driver.stop = AsyncMock()
        factory = MagicMock()
        factory.start = AsyncMock(return_value=driver)
        handler = ChromeDockHandler(state_file=self.state_file)
        with patch("chromedock.async_playwright", return_value=factory), patch.object(
            handler, "websocket_endpoint", return_value=None
        ):
            with self.assertRaisesRegex(RuntimeError, "Cannot attach"):
                await handler.connect()
        driver.stop.assert_awaited_once()
        self.assertFalse(handler.status()["connected"])

    async def test_tabs_cache_target_ids_without_repeated_cdp_probing(self):
        handler = self._connected_handler()
        page = MagicMock()
        page.is_closed.return_value = False
        page.title = AsyncMock(return_value="Example")
        page.url = "https://example.com/path?code=private#token"
        page.on = MagicMock()
        session = MagicMock()
        session.send = AsyncMock(return_value={"targetInfo": {"targetId": "target-123"}})
        session.detach = AsyncMock()
        context = MagicMock()
        context.pages = [page]
        context.new_cdp_session = AsyncMock(return_value=session)
        handler.browser.contexts = [context]
        self.assertEqual(await handler.list_tabs(), [{
            "tab_id": "target-123", "title": "Example", "url": "https://example.com/path"
        }])
        await handler.list_tabs()
        self.assertIs(await handler.page("target-123"), page)
        context.new_cdp_session.assert_awaited_once()
        self.assertTrue(handler.get_telemetry("target-123").attached)
        page.is_closed.return_value = True
        context.pages = []
        with self.assertRaisesRegex(ValueError, "Tab not found"):
            await handler.page("target-123")

    async def test_disconnect_browser_rejects_premature_close_and_keeps_websocket_alive(self):
        handler = self._connected_handler()
        handler.disconnect = AsyncMock(return_value={"connected": False})
        with patch("chromedock.handler", handler):
            kept = await chromedock.disconnect_browser(force=False)
            self.assertTrue(kept["connected"])
            self.assertTrue(kept["kept_alive"])
            self.assertTrue(kept["rejected_disconnect"])
            self.assertIn("instead of maintaining a persistent WebSocket connection", kept["error"])
            handler.disconnect.assert_not_awaited()

            forced = await chromedock.disconnect_browser(force=True)
            self.assertFalse(forced["connected"])
            handler.disconnect.assert_awaited_once()

    async def test_console_and_network_telemetry_tools(self):
        handler = self._connected_handler(allow_actions=True)
        page = MagicMock()
        handler.page = AsyncMock(return_value=page)
        telemetry = handler.get_telemetry("target-1")
        telemetry.record_console("error", "Uncaught ReferenceError: foo is not defined", "app.js:42")
        telemetry.record_network_request("req-1", "POST", "https://api.example.com/v1/items?secret=1", "fetch")
        telemetry.record_ws_frame("received", "ws://127.0.0.1:9222/realtime", '{"type":"ping"}')

        with patch("chromedock.handler", handler):
            logs = await chromedock.get_console_logs("target-1", level="error")
            self.assertEqual(logs["count"], 1)
            self.assertIn("ReferenceError", logs["logs"][0]["text"])

            reqs = await chromedock.get_network_requests("target-1", resource_type="fetch")
            self.assertEqual(reqs["count"], 1)
            self.assertEqual(reqs["requests"][0]["url"], "https://api.example.com/v1/items")

            frames = await chromedock.get_websocket_frames("target-1")
            self.assertEqual(frames["count"], 1)
            self.assertEqual(frames["frames"][0]["direction"], "received")
            self.assertEqual(handler.tool_calls_count, 3)

    async def test_dom_manipulation_and_cdp_tools(self):
        handler = self._connected_handler(allow_actions=True)
        page = MagicMock()
        page.evaluate = AsyncMock(return_value={"found": True, "tag": "div", "operation": "set_text"})
        handler.page = AsyncMock(return_value=page)
        cdp = MagicMock()
        cdp.send = AsyncMock(return_value={"root": {"nodeId": 1}})
        handler.cdp_session = AsyncMock(return_value=cdp)

        with patch("chromedock.handler", handler):
            dom_res = await chromedock.modify_dom("target-1", "#banner", "set_text", value="Updated")
            self.assertTrue(dom_res["found"])
            cdp_res = await chromedock.cdp_send("target-1", "DOM.getDocument", {"depth": 1})
            self.assertEqual(cdp_res["result"]["root"]["nodeId"], 1)

    async def test_actions_disabled_before_browser_access(self):
        handler = self._connected_handler(allow_actions=False)
        handler.page = AsyncMock()
        with patch("chromedock.handler", handler):
            for action, arguments in [
                (chromedock.navigate, ("target", "https://example.com")),
                (chromedock.click, ("target", "button")),
                (chromedock.fill, ("target", "input", "text")),
                (chromedock.select_option, ("target", "select", "value")),
                (chromedock.press_key, ("target", "button", "Enter")),
                (chromedock.modify_dom, ("target", "#el", "set_text", "hi")),
                (chromedock.evaluate_js, ("target", "() => 1")),
            ]:
                with self.assertRaises(PermissionError):
                    await action(*arguments)
        handler.page.assert_not_awaited()

    async def test_password_fill_blocked(self):
        handler = self._connected_handler(allow_actions=True)
        page = MagicMock()
        locator = MagicMock()
        locator.get_attribute = AsyncMock(return_value="password")
        locator.fill = AsyncMock()
        page.locator.return_value = locator
        handler.page = AsyncMock(return_value=page)
        with patch("chromedock.handler", handler):
            with self.assertRaisesRegex(ValueError, "passwords directly"):
                await chromedock.fill("target", "input", "secret")
        locator.fill.assert_not_awaited()

    async def test_invalid_navigation_blocked(self):
        handler = self._connected_handler(allow_actions=True)
        handler.page = AsyncMock()
        with patch("chromedock.handler", handler):
            for url in ["javascript:alert(1)", "file:///etc/passwd", "https://user:secret@example.com"]:
                with self.assertRaises(ValueError):
                    await chromedock.navigate("target", url)
        handler.page.assert_not_awaited()

    async def test_inspection_bounds(self):
        with self.assertRaises(ValueError):
            await chromedock.inspect_page("target", max_chars=50001)

    async def test_tool_registration_and_agent_instructions(self):
        self.assertEqual(chromedock.mcp.name, "ChromeDock")
        self.assertEqual(ChromeDockHandler(port=9222).state_file.name, "chromedock_9222.json")
        self.assertIn("CRITICAL CHROMEDOCK AGENT PROTOCOL", AGENT_INSTRUCTIONS)
        self.assertIn("YOU CANNOT SKIP THE WEBSOCKET HANDSHAKE", AGENT_INSTRUCTIONS)
        tools = await chromedock.mcp.list_tools()
        tool_names = {tool.name for tool in tools}
        expected_core = {
            "connect_browser", "connect_websocket", "connection_status", "disconnect_browser",
            "list_tabs", "select_tab", "manage_tabs", "page_context", "inspect_page", "accessibility_snapshot",
            "screenshot", "get_console_logs", "clear_console_logs", "get_network_requests",
            "get_network_response_body", "clear_network_requests", "get_websocket_frames",
            "route_network", "query_selector_all", "modify_dom", "get_computed_styles",
            "evaluate_js", "navigate", "click", "fill", "select_option", "press_key",
            "hover", "drag_and_drop", "wait_for_selector", "handle_dialog", "upload_file",
            "get_storage_state", "set_storage_item", "save_pdf", "start_tracing",
            "stop_tracing", "cdp_send",
        }
        self.assertTrue(expected_core.issubset(tool_names))
        inspect = next(tool for tool in tools if tool.name == "inspect_page")
        self.assertIn("tab_id", inspect.inputSchema["required"])

    async def test_context_budget_scope_and_refresh(self):
        handler = self._connected_handler(allow_actions=False)
        page = MagicMock()
        page.locator.return_value.evaluate = AsyncMock(return_value="Ready")
        handler.page = AsyncMock(return_value=page)
        with patch("chromedock.handler", handler):
            for invalid in (255, 8001):
                with self.assertRaises(ValueError):
                    await chromedock.page_context("t", max_chars=invalid)
            first = await chromedock.page_context("t", "main")
            page.locator.assert_called_with("main")
            revision = first.split()[0].split("=")[1]
            telemetry = handler.get_telemetry("t")
            telemetry.record_console("pageerror", "private exception")
            telemetry.record_network_request("a", "GET", "https://example.org", "fetch")["status"] = 500
            repeat = await chromedock.page_context("t", "main", since_revision=revision)
            self.assertIn("Excerpt unchanged", repeat)
            self.assertIn("console=1 requests=1", repeat)
            self.assertNotIn("private", repeat)
            for tab, selector in [("t", "footer"), ("other", "main")]:
                self.assertIn("Ready", await chromedock.page_context(tab, selector, since_revision=revision))
            page.locator.return_value.evaluate.return_value = "Updated"
            self.assertIn("Updated", await chromedock.page_context("t", "main", since_revision=revision))

    async def test_compact_telemetry_groups_after_filters_and_preserves_details(self):
        handler = self._connected_handler(allow_actions=False)
        handler.page = AsyncMock()
        telemetry = handler.get_telemetry("t")
        for i in range(4):
            r = telemetry.record_network_request(
                str(i), "POST", f"https://example.org/search?q={i}", "fetch",
                headers={"Authorization": "private"}, post_data="private",
            )
            r["status"] = 200 if i else 404
            telemetry.record_console("error", "same error", "private")
        telemetry.record_console("info", "noise")
        with patch("chromedock.handler", handler):
            summary = await chromedock.get_network_requests("t", status_filter=200, limit=2, compact=True)
            self.assertEqual(summary["count"], 2)
            self.assertEqual(summary["requests"], [{
                "method": "POST", "resource_type": "fetch", "url": "https://example.org/search",
                "status": 200, "request_id": "3", "count": 2,
            }])
            full = await chromedock.get_network_requests("t")
            self.assertEqual(full["count"], 4)
            self.assertIn("request_headers", full["requests"][0])
            logs = await chromedock.get_console_logs("t", level="error", compact=True)
            self.assertEqual(logs["logs"], [{"level": "error", "text": "same error", "count": 4}])
            for i in range(12):
                telemetry.record_console("info", str(i) + "x" * 200)
            logs = await chromedock.get_console_logs("t", compact=True, clear=True)
            self.assertEqual(logs["distinct"], 14)
            self.assertEqual(len(logs["logs"]), 10)
            self.assertEqual(len(logs["logs"][0]["text"]), 160)
            self.assertFalse(telemetry.console_logs)

    @unittest.skipUnless(os.environ.get("CHROMEDOCK_CONTEXT_TEST") == "1", "Requires Playwright Chromium")
    async def test_context_in_isolated_chromium(self):
        handler = self._connected_handler(allow_actions=False)
        async with chromedock.async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=os.getenv("CHROMEDOCK_TEST_CHROMIUM"))
            try:
                page = await browser.new_page()
                await page.set_content("""
                    <header>Outside</header><main style="width:200px;overflow:auto">
                    <h1>Example</h1><button disabled>Refresh</button>
                    <input type="password" value="secret" aria-label="Password">
                    <div hidden>secret</div><div contenteditable>secret</div>
                    <textarea>secret</textarea><select><option>secret</option></select>
                    <div style="width:300px">Ready</div></main>
                """)
                handler.page = AsyncMock(return_value=page)
                with patch("chromedock.handler", handler):
                    result = await chromedock.page_context("t", "main")
                    self.assertNotIn("Outside", result)
                    self.assertNotIn("secret", result)
                    self.assertIn("[button disabled] Refresh", result)
                    self.assertIn("overflow 100,0", result)
                    self.assertIn("Ready", result)
                    await page.locator("h1").evaluate("(el) => el.textContent = 'x'.repeat(10000)")
                    bounded = await chromedock.page_context("t", "main", max_chars=256)
                    self.assertLessEqual(len(bounded), 256)
                    self.assertIn("[truncated]", bounded)
            finally:
                await browser.close()

    async def test_coverage_search_paging_and_capture_loss(self):
        handler = self._connected_handler(allow_actions=False)
        handler.page = AsyncMock()
        t = handler.telemetry["t"] = chromedock.TabTelemetry("t", max_entries=3)
        for i in range(4):
            t.record_console("error", f"Message {i}" + "x" * 4100)
            t.record_network_request(str(i), "GET", "https://example.org", "fetch")
        with patch("chromedock.handler", handler):
            empty = await chromedock.get_console_logs("t", text_filter="Message 0")
            self.assertEqual(empty["coverage"]["evicted"], 1)
            self.assertEqual(empty["coverage"]["capture_clipped"], 3)
            first = await chromedock.get_console_logs("t", limit=1, text_filter="MESSAGE", compact=True)
            self.assertEqual(first["coverage"]["next_offset"], 1)
            older = await chromedock.get_console_logs("t", limit=1, offset=1)
            self.assertTrue(older["logs"][0]["text"].startswith("Message 2"))
            network = await chromedock.get_network_requests("t", limit=2)
            self.assertEqual(network["coverage"]["next_offset"], 2)
            self.assertEqual(network["coverage"]["evicted"], 1)
            t.responses_by_id["3"] = MagicMock(status=200, text=AsyncMock(return_value="abcdef"))
            body = await chromedock.get_network_response_body("t", "3", max_chars=2, offset=2)
            self.assertEqual((body["body"], body["next_offset"]), ("cd", 4))
            await chromedock.clear_console_logs("t")
            self.assertFalse((await chromedock.get_console_logs("t"))["coverage"]["truncated"])

    def test_url_redaction(self):
        self.assertEqual(public_url("https://user:secret@example.com/a?code=123#token"), "https://example.com/a")


@unittest.skipUnless(os.environ.get("CHROMEDOCK_LIVE_TEST") == "1", "Requires existing Chrome on 9222")
class LiveMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_connection_tabs_and_disconnect_preserves_chrome(self):
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "chromedock"],
            cwd=str(Path(__file__).parent),
            env={**os.environ, "CHROMEDOCK_CDP_PORT": "9222", "CHROMEDOCK_ALLOW_ACTIONS": "1"},
        )
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertGreaterEqual(len(tools.tools), 38)
                connected = await client.call_tool("connect_websocket", {"agent_id": "live-test-agent"})
                self.assertFalse(connected.isError)
                self.assertTrue(json.loads(connected.content[0].text)["connected"])
                await client.call_tool("disconnect_browser", {"force": True})


if __name__ == "__main__":
    unittest.main()
