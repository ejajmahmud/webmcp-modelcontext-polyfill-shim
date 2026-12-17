"""Unit tests for webmcp-modelcontext-polyfill-shim."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from webmcp_modelcontext_polyfill_shim import (
    WebMcpCompileError,
    compile_html_to_webmcp,
    compile_openapi_to_webmcp,
    render_polyfill_js,
)
from webmcp_modelcontext_polyfill_shim.cli import main as cli_main


class TestWebmcpModelcontextPolyfillShim(unittest.TestCase):
    def test_compile_html_form_deterministic(self) -> None:
        html = """<form toolname="book_room" tooldescription="Book meeting room" action="/rooms/book" method="POST">
          <input name="room_id" type="text" required>
          <input name="attendees" type="number">
          <input name="private" type="checkbox">
          <select name="tier"><option value="std">Standard</option><option value="av">AV</option></select>
        </form>"""
        b1 = compile_html_to_webmcp(html, base_url="https://office.example/")
        b2 = compile_html_to_webmcp(html, base_url="https://office.example/")
        self.assertEqual(b1.manifest_sha256, b2.manifest_sha256)
        tool = b1.tools[0]
        self.assertFalse(tool.read_only_hint)
        self.assertEqual(tool.input_schema["required"], ["room_id"])
        self.assertEqual(tool.input_schema["properties"]["attendees"]["type"], "number")
        self.assertEqual(tool.input_schema["properties"]["private"]["type"], "boolean")
        self.assertEqual(tool.input_schema["properties"]["tier"]["enum"], ["std", "av"])

    def test_compile_openapi_spec(self) -> None:
        spec = {
            "servers": [{"url": "https://api.store.example"}],
            "paths": {
                "/orders": {
                    "post": {
                        "operationId": "createOrder",
                        "summary": "Create order",
                        "requestBody": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"sku": {"type": "string"}, "qty": {"type": "integer"}},
                                        "required": ["sku"],
                                    }
                                }
                            }
                        },
                    }
                }
            },
        }
        bundle = compile_openapi_to_webmcp(spec)
        self.assertEqual(bundle.base_url, "https://api.store.example")
        self.assertEqual(bundle.tools[0].name, "createOrder")
        self.assertEqual(bundle.tools[0].input_schema["required"], ["sku"])

    def test_render_polyfill_js_contains_runtime_hooks(self) -> None:
        bundle = compile_html_to_webmcp('<form toolname="ping_api"><input name="q" required></form>')
        js = render_polyfill_js(bundle)
        self.assertIn("nav.modelContext", js)
        self.assertIn("registerTool", js)
        self.assertIn("ping_api", js)

    def test_rejects_missing_toolname_or_duplicates(self) -> None:
        with self.assertRaises(WebMcpCompileError):
            compile_html_to_webmcp("<form><input name='x'></form>")
        with self.assertRaises(WebMcpCompileError):
            compile_html_to_webmcp('<form toolname="dup"></form><form toolname="dup"></form>')

    def test_openapi_query_params_and_invalid_spec(self) -> None:
        spec = {
            "paths": {
                "/items/{id}": {
                    "get": {
                        "operationId": "getItem",
                        "parameters": [
                            {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}, "description": "Item ID"},
                            {"name": "verbose", "in": "query", "schema": {"type": "boolean"}},
                        ],
                    }
                }
            }
        }
        bundle = compile_openapi_to_webmcp(spec, base_url="https://api.example.com")
        self.assertTrue(bundle.tools[0].read_only_hint)
        self.assertEqual(bundle.tools[0].input_schema["required"], ["id"])
        with self.assertRaises(WebMcpCompileError):
            compile_openapi_to_webmcp({"paths": {}})

    def test_cli_demo_and_input_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["bundle"]["tools"][0]["name"], "search_catalog")

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "openapi.json"
            p.write_text(json.dumps({
                "paths": {"/health": {"get": {"operationId": "getHealth", "summary": "Health check"}}}
            }), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = cli_main(["--input", str(p), "--format", "js"])
            self.assertEqual(rc2, 0)
            self.assertIn("getHealth", out.getvalue())
