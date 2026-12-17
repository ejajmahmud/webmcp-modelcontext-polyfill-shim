"""Core HTML declarative form & OpenAPI compiler for WebMCP navigator.modelContext shims."""
import hashlib
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple


TOOL_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]{1,63}$")


class WebMcpCompileError(ValueError):
    """Raised when HTML declarative tools or OpenAPI specs are invalid."""


@dataclass(frozen=True)
class WebMcpToolDef:
    """Normalized WebMCP tool definition with JSON-Schema inputSchema."""

    name: str
    description: str
    input_schema: Dict[str, Any]
    read_only_hint: bool
    autosubmit: bool
    source_kind: str  # html-form | openapi
    endpoint_method: str
    endpoint_path: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {"readOnlyHint": self.read_only_hint},
            "autosubmit": self.autosubmit,
            "sourceKind": self.source_kind,
            "endpoint": {"method": self.endpoint_method, "path": self.endpoint_path},
        }


@dataclass(frozen=True)
class WebMcpBundle:
    """Compiled collection of WebMCP tools with canonical fingerprint."""

    base_url: str
    tools: Tuple[WebMcpToolDef, ...]
    manifest_sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "baseUrl": self.base_url,
            "manifestSha256": self.manifest_sha256,
            "tools": [t.to_dict() for t in self.tools],
        }


class _WebMcpHtmlFormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: List[Dict[str, Any]] = []
        self._cur_form: Optional[Dict[str, Any]] = None
        self._cur_select: Optional[Dict[str, Any]] = None
        self._in_option = False
        self._option_val: Optional[str] = None
        self._option_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        attr_keys = {k.lower() for k, _ in attrs}

        if tag_l == "form" and "toolname" in attr_map:
            self._cur_form = {
                "toolname": attr_map.get("toolname", "").strip(),
                "tooldescription": attr_map.get("tooldescription", "").strip(),
                "toolautosubmit": "toolautosubmit" in attr_keys,
                "action": attr_map.get("action", "/").strip() or "/",
                "method": attr_map.get("method", "GET").strip().upper(),
                "fields": [],
            }
        elif self._cur_form is not None and tag_l in ("input", "textarea"):
            name = attr_map.get("name", "").strip()
            if not name or attr_map.get("type", "").lower() in ("submit", "button", "hidden"):
                return
            self._cur_form["fields"].append({
                "tag": tag_l,
                "name": name,
                "type": attr_map.get("type", "text").lower(),
                "required": "required" in attr_keys,
                "description": attr_map.get("title") or attr_map.get("placeholder") or name,
                "enum": [],
            })
        elif self._cur_form is not None and tag_l == "select":
            name = attr_map.get("name", "").strip()
            if name:
                self._cur_select = {
                    "tag": "select",
                    "name": name,
                    "type": "select",
                    "required": "required" in attr_keys,
                    "description": attr_map.get("title") or name,
                    "enum": [],
                }
        elif self._cur_select is not None and tag_l == "option":
            self._in_option = True
            self._option_val = attr_map.get("value")
            self._option_text = []

    def handle_data(self, data: str) -> None:
        if self._in_option:
            self._option_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "option" and self._in_option and self._cur_select is not None:
            val = self._option_val if self._option_val is not None else "".join(self._option_text).strip()
            if val:
                self._cur_select["enum"].append(val)
            self._in_option = False
        elif tag_l == "select" and self._cur_select is not None and self._cur_form is not None:
            self._cur_form["fields"].append(self._cur_select)
            self._cur_select = None
        elif tag_l == "form" and self._cur_form is not None:
            self.forms.append(self._cur_form)
            self._cur_form = None


def _html_type_to_json_schema(field: Dict[str, Any]) -> Dict[str, Any]:
    ft = field["type"]
    prop: Dict[str, Any] = {"description": field["description"]}
    if ft in ("number", "range"):
        prop["type"] = "number"
    elif ft == "checkbox":
        prop["type"] = "boolean"
    elif ft == "email":
        prop["type"] = "string"
        prop["format"] = "email"
    elif ft == "url":
        prop["type"] = "string"
        prop["format"] = "uri"
    else:
        prop["type"] = "string"

    if field.get("enum"):
        prop["enum"] = list(field["enum"])
    return prop


def _fingerprint_tools(base_url: str, tools: List[WebMcpToolDef]) -> str:
    payload = {"baseUrl": base_url, "tools": [t.to_dict() for t in tools]}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def compile_html_to_webmcp(html_content: str, base_url: str = "https://localhost") -> WebMcpBundle:
    """Compile HTML forms annotated with WebMCP toolname attributes into a WebMcpBundle."""
    if not isinstance(html_content, str) or not html_content.strip():
        raise WebMcpCompileError("HTML content must be a non-empty string")

    parser = _WebMcpHtmlFormParser()
    parser.feed(html_content)
    parser.close()

    if not parser.forms:
        raise WebMcpCompileError("No <form toolname=...> declarative WebMCP tools found in HTML")

    tools: List[WebMcpToolDef] = []
    seen_names = set()
    for form in parser.forms:
        name = form["toolname"]
        if not TOOL_NAME_RE.match(name):
            raise WebMcpCompileError(f"Invalid WebMCP toolname '{name}'")
        if name in seen_names:
            raise WebMcpCompileError(f"Duplicate WebMCP toolname '{name}'")
        seen_names.add(name)

        props: Dict[str, Any] = {}
        required: List[str] = []
        for fld in sorted(form["fields"], key=lambda x: x["name"]):
            props[fld["name"]] = _html_type_to_json_schema(fld)
            if fld["required"]:
                required.append(fld["name"])

        schema: Dict[str, Any] = {"type": "object", "properties": props, "additionalProperties": False}
        if required:
            schema["required"] = required

        method = form["method"] or "GET"
        tools.append(
            WebMcpToolDef(
                name=name,
                description=form["tooldescription"] or f"Invoke {name}",
                input_schema=schema,
                read_only_hint=(method == "GET"),
                autosubmit=bool(form["toolautosubmit"]),
                source_kind="html-form",
                endpoint_method=method,
                endpoint_path=form["action"],
            )
        )

    tools.sort(key=lambda t: t.name)
    return WebMcpBundle(base_url=base_url.rstrip("/"), tools=tuple(tools), manifest_sha256=_fingerprint_tools(base_url, tools))


def compile_openapi_to_webmcp(spec: Dict[str, Any], base_url: Optional[str] = None) -> WebMcpBundle:
    """Compile an OpenAPI 3.x spec dict into deterministic WebMCP tool bindings."""
    if not isinstance(spec, dict) or "paths" not in spec or not isinstance(spec["paths"], dict):
        raise WebMcpCompileError("OpenAPI spec must be a dict with 'paths'")

    resolved_base = base_url or ((spec.get("servers") or [{}])[0].get("url") or "https://localhost")
    tools: List[WebMcpToolDef] = []
    seen_names = set()

    for path in sorted(spec["paths"].keys()):
        path_item = spec["paths"][path]
        if not isinstance(path_item, dict):
            continue
        for method in sorted(path_item.keys()):
            if method.lower() not in ("get", "post", "put", "patch", "delete"):
                continue
            op = path_item[method]
            if not isinstance(op, dict):
                continue
            op_id = str(op.get("operationId") or f"{method.lower()}_{path.strip('/').replace('/', '_') or 'root'}")
            clean_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", op_id)
            if not TOOL_NAME_RE.match(clean_name):
                raise WebMcpCompileError(f"Derived OpenAPI toolname '{clean_name}' is invalid")
            if clean_name in seen_names:
                raise WebMcpCompileError(f"Duplicate OpenAPI operationId '{clean_name}'")
            seen_names.add(clean_name)

            props: Dict[str, Any] = {}
            required: List[str] = []
            for param in op.get("parameters", []):
                if isinstance(param, dict) and param.get("name"):
                    p_schema = dict(param.get("schema") or {"type": "string"})
                    if param.get("description"):
                        p_schema["description"] = param["description"]
                    props[param["name"]] = p_schema
                    if param.get("required"):
                        required.append(param["name"])

            req_body = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
            if isinstance(req_body, dict) and isinstance(req_body.get("properties"), dict):
                for k, v in req_body["properties"].items():
                    props[k] = dict(v)
                for r in req_body.get("required", []):
                    if r not in required:
                        required.append(r)

            schema: Dict[str, Any] = {"type": "object", "properties": dict(sorted(props.items())), "additionalProperties": False}
            if required:
                schema["required"] = sorted(required)

            m_upper = method.upper()
            tools.append(
                WebMcpToolDef(
                    name=clean_name,
                    description=str(op.get("summary") or op.get("description") or f"{m_upper} {path}"),
                    input_schema=schema,
                    read_only_hint=(m_upper == "GET"),
                    autosubmit=True,
                    source_kind="openapi",
                    endpoint_method=m_upper,
                    endpoint_path=path,
                )
            )

    if not tools:
        raise WebMcpCompileError("No HTTP operations found in OpenAPI paths")

    tools.sort(key=lambda t: t.name)
    return WebMcpBundle(base_url=resolved_base.rstrip("/"), tools=tuple(tools), manifest_sha256=_fingerprint_tools(resolved_base, tools))


def render_polyfill_js(bundle: WebMcpBundle) -> str:
    """Render deterministic navigator.modelContext polyfill and registerTool JavaScript shim."""
    tools_json = json.dumps([t.to_dict() for t in bundle.tools], indent=2, sort_keys=True)
    lines = [
        f"// WebMCP ModelContext Polyfill Shim (manifest={bundle.manifest_sha256[:16]})",
        "(function (globalScope) {",
        "  'use strict';",
        "  const nav = globalScope.navigator || (globalScope.navigator = {});",
        "  const registry = new Map();",
        "  if (!nav.modelContext) {",
        "    nav.modelContext = {",
        "      registerTool(def) { registry.set(def.name, def); return { unregister: () => registry.delete(def.name) }; },",
        "      provideContext({ tools = [] } = {}) { registry.clear(); tools.forEach((t) => registry.set(t.name, t)); },",
        "      unregisterTool(name) { return registry.delete(name); },",
        "      clearContext() { registry.clear(); },",
        "      listTools() { return Array.from(registry.values()); },",
        "    };",
        "  }",
        f"  const COMPILED_TOOLS = {tools_json};",
        f"  const BASE_URL = {json.dumps(bundle.base_url)};",
        "  for (const tool of COMPILED_TOOLS) {",
        "    nav.modelContext.registerTool({",
        "      name: tool.name,",
        "      description: tool.description,",
        "      inputSchema: tool.inputSchema,",
        "      annotations: tool.annotations,",
        "      async execute(args) {",
        "        const req = tool.inputSchema.required || [];",
        "        for (const k of req) { if (!(k in (args || {}))) throw new Error('Missing required arg: ' + k); }",
        "        return { endpoint: BASE_URL + tool.endpoint.path, method: tool.endpoint.method, args };",
        "      },",
        "    });",
        "  }",
        "})(typeof window !== 'undefined' ? window : globalThis);",
    ]
    return "\n".join(lines) + "\n"
