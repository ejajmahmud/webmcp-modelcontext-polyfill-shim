"""WebMCP ModelContext Polyfill Shim: compiles HTML/OpenAPI specs to navigator.modelContext shims."""
from .core import (
    WebMcpBundle,
    WebMcpCompileError,
    WebMcpToolDef,
    compile_html_to_webmcp,
    compile_openapi_to_webmcp,
    render_polyfill_js,
)

__version__ = "0.1.0"
__all__ = [
    "WebMcpBundle",
    "WebMcpCompileError",
    "WebMcpToolDef",
    "compile_html_to_webmcp",
    "compile_openapi_to_webmcp",
    "render_polyfill_js",
]
