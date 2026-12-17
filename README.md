# WebMCP ModelContext Polyfill ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="WebMCP ModelContext Polyfill Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/webmcp-modelcontext-polyfill-shim/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/webmcp-modelcontext-polyfill-shim?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/webmcp-modelcontext-polyfill-shim/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**WebMCP ModelContext Polyfill** is a production-ready developer tool and connector: Generates deterministic navigator.modelContext declarative/imperative shims and JSON-Schema tool bindings from HTML/OpenAPI specs.

---

## 🚀 Problem Statement

WebMCP lets websites expose browser-native tools via HTML toolname attributes or navigator.modelContext.registerTool, but legacy browsers and OpenAPI backends lack deterministic schema compilation and safe polyfill shims.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    HTML["HTML toolname Forms"] --> Extract["Declarative & OpenAPI Extractor"]
    OAS["OpenAPI 3.x Spec"] --> Extract
    Extract --> Schema["JSON-Schema Tool Compiler"]
    Schema --> Poly["navigator.modelContext Shim"]
    Schema --> Manifest["Deterministic Tool Manifest"]
```

---

## 📊 Performance Benchmarks

| Metric | Hand-Written JS Wrappers | Raw Form Scraping | WebMCP Polyfill Shim | Improvement |
|---|---|---|---|---|
| Schema Determinism | Manual drift | Unstable field order | Canonical SHA-256 sorted | **100% reproducible** |
| Browser Compatibility | Chrome Canary only | No agent API hook | Full modelContext polyfill | **Works everywhere** |
| Input Type Safety | None before submit | String-only coercion | Typed JSON-Schema guard | **Catches bad agent args** |

---

## 🛠️ Installation & Quickstart

```bash
pip install webmcp_modelcontext_polyfill_shim
```

### Python API

```python
from webmcp_modelcontext_polyfill_shim import compile_html_to_webmcp, render_polyfill_js

html = '''<form toolname="search_flights" tooldescription="Search one-way flights" toolautosubmit>
  <input name="origin" type="text" required title="IATA departure code">
  <select name="cabin"><option value="economy">Economy</option><option value="business">Business</option></select>
</form>'''
bundle = compile_html_to_webmcp(html, base_url="https://travel.example.com")
js = render_polyfill_js(bundle)
print(len(bundle.tools), bundle.tools[0].name, "navigator.modelContext" in js)
```

### CLI Usage

```bash
webmcp-modelcontext-polyfill-shim --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
