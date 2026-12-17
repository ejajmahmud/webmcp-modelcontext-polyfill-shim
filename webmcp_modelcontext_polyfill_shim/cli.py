"""CLI entrypoint for webmcp-modelcontext-polyfill-shim."""
import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .core import (
    WebMcpCompileError,
    compile_html_to_webmcp,
    compile_openapi_to_webmcp,
    render_polyfill_js,
)


DEMO_HTML = """<form toolname="search_catalog" tooldescription="Search store catalog items" action="/api/search" method="GET" toolautosubmit>
  <input name="query" type="text" required title="Search keywords">
  <input name="limit" type="number" title="Maximum results">
  <select name="category"><option value="all">All</option><option value="hardware">Hardware</option></select>
</form>"""


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="webmcp-modelcontext-polyfill-shim", description="Compile HTML/OpenAPI specs to WebMCP shims.")
    parser.add_argument("--demo", action="store_true", help="Run built-in HTML to WebMCP polyfill demo")
    parser.add_argument("--input", type=str, help="Path to HTML or OpenAPI JSON file")
    parser.add_argument("--format", choices=("json", "js"), default="json", help="Output manifest JSON or JS polyfill")
    parser.add_argument("--base-url", type=str, default="https://shop.example.com", help="Base URL for endpoints")
    args = parser.parse_args(argv)

    if args.demo:
        bundle = compile_html_to_webmcp(DEMO_HTML, base_url=args.base_url)
        if args.format == "js":
            print(render_polyfill_js(bundle))
        else:
            print(json.dumps({"demo": True, "bundle": bundle.to_dict(), "js_preview_lines": len(render_polyfill_js(bundle).splitlines())}, indent=2))
        return 0

    if not args.input:
        parser.error("Provide --input <file> or --demo")

    try:
        path = Path(args.input)
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            bundle = compile_openapi_to_webmcp(json.loads(raw), base_url=args.base_url)
        else:
            bundle = compile_html_to_webmcp(raw, base_url=args.base_url)
    except (OSError, json.JSONDecodeError, WebMcpCompileError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    if args.format == "js":
        print(render_polyfill_js(bundle))
    else:
        print(json.dumps(bundle.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
