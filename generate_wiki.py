import os
import sys
import json
import re
import yaml
from collections import OrderedDict

import argparse

TAG_EMOJIS = {
    "Achievements": "\U0001F3C6", "Entitlements": "\U0001F511", "Game Clips": "\U0001F3AE",
    "Inventory": "\U0001F4E6", "Leaderboards": "\U0001F4CA", "Lists": "\U0001F4CB",
    "Messaging": "\u2709\uFE0F", "Multiplayer": "\U0001F579\uFE0F", "Presence": "\U0001F7E2",
    "Privacy": "\U0001F512", "Profile": "\U0001F464", "Reputation": "\u2B50",
    "Social": "\U0001F465", "Storage": "\U0001F4BE", "System": "\u2699\uFE0F", "User Stats": "\U0001F4C8",
}

DOMAIN_TAGS = OrderedDict([
    ("achievements.xboxlive.com", "Achievements"),
    ("client-strings.xboxlive.com", "System"),
    ("eds.xboxlive.com", "Entitlements"),
    ("eplists.xboxlive.com", "Lists"),
    ("gameserverms.xboxlive.com", "Multiplayer"),
    ("gameserverds.xboxlive.com", "Multiplayer"),
    ("inventory.xboxlive.com", "Inventory"),
    ("leaderboards.xboxlive.com", "Leaderboards"),
    ("msg.xboxlive.com", "Messaging"),
    ("profile.xboxlive.com", "Profile"),
    ("reputation.xboxlive.com", "Reputation"),
    ("social.xboxlive.com", "Social"),
    ("titlestorage.xboxlive.com", "Storage"),
    ("userpresence.xboxlive.com", "Presence"),
    ("userstats.xboxlive.com", "User Stats"),
    ("privacy.xboxlive.com", "Privacy"),
    ("sessiondirectory.xboxlive.com", "Multiplayer"),
    ("momatch.xboxlive.com", "Multiplayer"),
    ("gameclipsmetadata.xboxlive.com", "Game Clips"),
    ("gameclipstransfer.xboxlive.com", "Game Clips"),
])

TAG_PRIMARY_DOMAIN = OrderedDict([
    ("Achievements", "achievements.xboxlive.com"),
    ("Entitlements", "eds.xboxlive.com"),
    ("Game Clips", "gameclipsmetadata.xboxlive.com"),
    ("Inventory", "inventory.xboxlive.com"),
    ("Leaderboards", "leaderboards.xboxlive.com"),
    ("Lists", "eplists.xboxlive.com"),
    ("Messaging", "msg.xboxlive.com"),
    ("Multiplayer", "gameserverds.xboxlive.com"),
    ("Presence", "userpresence.xboxlive.com"),
    ("Privacy", "privacy.xboxlive.com"),
    ("Profile", "profile.xboxlive.com"),
    ("Reputation", "reputation.xboxlive.com"),
    ("Social", "social.xboxlive.com"),
    ("Storage", "titlestorage.xboxlive.com"),
    ("System", "client-strings.xboxlive.com"),
    ("User Stats", "userstats.xboxlive.com"),
])

TAG_SLUG = {
    "Achievements": "achievements", "Entitlements": "entitlements",
    "Game Clips": "game-clips", "Inventory": "inventory",
    "Leaderboards": "leaderboards", "Lists": "lists",
    "Messaging": "messaging", "Multiplayer": "multiplayer",
    "Presence": "presence", "Privacy": "privacy",
    "Profile": "profile", "Reputation": "reputation",
    "Social": "social", "Storage": "storage",
    "System": "system", "User Stats": "user-stats",
}

TAG_ORDER = [
    "Achievements", "Entitlements", "Game Clips", "Inventory",
    "Leaderboards", "Lists", "Messaging", "Multiplayer",
    "Presence", "Privacy", "Profile", "Reputation",
    "Social", "Storage", "System", "User Stats",
]


_schemas = {}


def load_schemas(spec):
    _schemas.clear()
    for name, s in spec.get("components", {}).get("schemas", {}).items():
        _schemas[name] = s


def resolve(ref_str):
    if not ref_str or not ref_str.startswith("#/components/schemas/"):
        return None
    name = ref_str.split("/")[-1]
    return _schemas.get(name)


def clean(desc):
    if not desc:
        return ""
    return re.sub(r'\s+', ' ', desc).strip()


def fmt_type(schema, depth=0):
    if not schema:
        return "string"
    if "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        return name[5:] if name.startswith("JSON_") else name
    t = schema.get("type", "string")
    if t == "array":
        items = schema.get("items", {})
        inner = fmt_type(items, depth + 1)
        return f"array of {inner}"
    if t == "object":
        if schema.get("properties"):
            return "object"
        if schema.get("additionalProperties"):
            return "map"
        return "object"
    fmt = schema.get("format", "")
    return f"{t}({fmt})" if fmt else t


def is_ref(schema):
    return bool(schema and "$ref" in schema)


def schema_props(schema_name):
    s = resolve(f"#/components/schemas/{schema_name}")
    if not s:
        return None
    return s


def schema_property_rows(schema, required_set=None, depth=0):
    if not schema:
        return []
    if "$ref" in schema:
        resolved = resolve(schema["$ref"])
        if resolved:
            return schema_property_rows(resolved, depth=depth + 1)
        return []
    rows = []
    props = schema.get("properties", {})
    if not props:
        return rows
    if required_set is None:
        required_set = set(schema.get("required", []))
    for pname, pinfo in props.items():
        required = pname in required_set
        ptype_str = fmt_type(pinfo)
        pdesc = clean(pinfo.get("description", ""))
        rows.append((pname, ptype_str, required, pdesc))
        nested = None
        if "$ref" in pinfo:
            name = pinfo["$ref"].split("/")[-1]
            nested = resolve(pinfo["$ref"])
        elif pinfo.get("type") == "array" and "$ref" in (pinfo.get("items") or {}):
            name = pinfo["items"]["$ref"].split("/")[-1]
            nested = resolve(pinfo["items"]["$ref"])
        elif pinfo.get("type") == "object" and pinfo.get("properties"):
            nested = pinfo
        if nested and depth == 0:
            sub = schema_property_rows(nested, depth=depth + 1)
            for s in sub:
                rows.append((f"  {s[0]}", s[1], s[2], s[3]))
    return rows


def extract_domain(desc):
    if not desc:
        return None
    m = re.search(r'\*\*Domain:\*\*\s*`([^`]+)`', desc)
    return m.group(1) if m else None


def strip_domain(desc):
    if not desc:
        return ""
    return re.sub(r'\*\*Domain:\*\*\s*`[^`]+`', '', desc).strip()


def esc_pipe(s):
    return s.replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;").replace("{", "&#123;").replace("}", "&#125;")


def _split_xrb(text):
    text = text.strip()
    if not text:
        return (text, None)

    patterns = [
        r'\n*Sample response:\s*\n*Body:\s*\n*',
        r'\n*Body:\s*\n*',
        r'\n*Sample response:\s*\n*',
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            preamble = text[:m.start()].strip()
            code = text[m.end():].strip()
            if code and (code.startswith("{") or code.startswith("[")):
                return (preamble, code)

    m = re.search(r'\n\n(\{.*)', text, re.DOTALL)
    if m:
        preamble = text[:m.start()].strip()
        code = m.group(1).strip()
        if code:
            return (preamble, code)

    m = re.search(r'\n\n(\[.*)', text, re.DOTALL)
    if m:
        preamble = text[:m.start()].strip()
        code = m.group(1).strip()
        if code:
            return (preamble, code)

    return (text, None)


def gen_tag_page(tag_name, tag_data):
    slug = TAG_SLUG.get(tag_name, tag_name.lower().replace(" ", "-"))
    emoji = TAG_EMOJIS.get(tag_name, "")
    domain = TAG_PRIMARY_DOMAIN.get(tag_name, "")
    endpoints = tag_data["endpoints"]

    lines = [
        "---",
        f"title: {tag_name}",
        f"description: Operations for {tag_name}",
        "---",
        "",
        f"# {emoji} {tag_name}" if emoji else f"# {tag_name}",
        "",
        f"Operations for {tag_name}",
        "",
        f"**Total:** {len(endpoints)} endpoints",
        "",
    ]
    if domain:
        lines.append(f"**Domain:** `{domain}`")
        lines.append("")

    endpoints.sort(key=lambda e: (e["path"], {"get": 0, "post": 1, "put": 2, "patch": 3, "delete": 4}.get(e["method"], 5)))

    for ep in endpoints:
        method = ep["method"].upper()
        path = ep["path"]
        summary = ep.get("summary", "")
        op_id = ep.get("operationId", "")
        params = ep.get("parameters", [])
        req_body = ep.get("requestBody")
        responses = ep.get("responses", {})
        description = ep.get("description", "")

        ep_domain = extract_domain(description)
        ep_desc = strip_domain(description)

        lines.append(f"## {method} `{path}`")
        lines.append("")
        if summary:
            lines.append(f"**{summary}**")
            lines.append("")
        if op_id:
            lines.append(f"**OperationId:** `{op_id}`")
            lines.append("")

        if params:
            lines.append("### Parameters")
            lines.append("")
            lines.append("| Name | In | Type | Required | Description |")
            lines.append("|------|----|------|----------|-------------|")
            for p in params:
                name = p.get("name", "").lstrip("?")
                pin = p.get("in", "")
                ptype = fmt_type(p.get("schema"))
                preq = "True" if p.get("required", False) else "False"
                pdesc = esc_pipe(clean(p.get("description", "")))
                lines.append(f"| `{name}` | {pin} | {ptype} | {preq} | {pdesc} |")
            lines.append("")

        if req_body:
            for ct, cinfo in req_body.get("content", {}).items():
                schema = cinfo.get("schema", {})
                lines.append("### Request Body")
                lines.append("")
                lines.append(f"**Content-Type:** `{ct}`")
                lines.append("")
                if is_ref(schema):
                    ref_name = schema["$ref"].split("/")[-1]
                    resolved = schema_props(ref_name)
                    if resolved and resolved.get("properties"):
                        req_required = set(resolved.get("required", []))
                        lines.append("| Property | Type | Required | Description |")
                        lines.append("|----------|------|----------|-------------|")
                        rows = schema_property_rows(resolved)
                        for r_name, r_type, r_req, r_desc in rows:
                            r_desc = esc_pipe(r_desc)
                            r_req_str = "Yes" if r_req else "No"
                            indent = "  " if r_name.startswith("  ") else ""
                            clean_name = r_name.strip()
                            lines.append(f"| {indent}`{clean_name}` | {indent}{r_type} | {indent}{r_req_str} | {indent}{r_desc} |")
                        lines.append("")
                    else:
                        lines.append(f"**Schema:** `{ref_name}`")
                        lines.append("")
                else:
                    stype = fmt_type(schema)
                    sdesc = clean(schema.get("description", ""))
                    if sdesc:
                        lines.append(f"**Type:** {stype} — {sdesc}")
                    else:
                        lines.append(f"**Type:** {stype}")
                    lines.append("")

        if responses:
            lines.append("### Responses")
            lines.append("")
            for code in sorted(responses.keys()):
                resp = responses[code]
                rdesc = clean(resp.get("description", ""))
                lines.append(f"**{code}** — {rdesc}")

                resp_schema = None
                content = resp.get("content", {})
                for _ct, _ci in content.items():
                    resp_schema = _ci.get("schema", {})
                    break

                xrb = resp.get("x-response-body")
                xrb_clean = clean(xrb) if xrb else ""

                expanded = False
                if is_ref(resp_schema):
                    ref_name = resp_schema["$ref"].split("/")[-1]
                    resolved = schema_props(ref_name)
                    if resolved and resolved.get("properties"):
                        lines.append("")
                        lines.append("| Property | Type | Required | Description |")
                        lines.append("|----------|------|----------|-------------|")
                        rows = schema_property_rows(resolved)
                        for r_name, r_type, r_req, r_desc in rows:
                            r_desc = esc_pipe(r_desc)
                            r_req_str = "Yes" if r_req else "No"
                            indent = "  " if r_name.startswith("  ") else ""
                            clean_name = r_name.strip()
                            lines.append(f"| {indent}`{clean_name}` | {indent}{r_type} | {indent}{r_req_str} | {indent}{r_desc} |")
                        expanded = True
                elif resp_schema:
                    stype = fmt_type(resp_schema)
                    sdesc = clean(resp_schema.get("description", ""))
                    if sdesc:
                        lines.append(f"\n**Type:** {stype} — {sdesc}")
                    else:
                        lines.append(f"\n**Type:** {stype}")

                if xrb_clean and xrb_clean not in ("", "No objects are sent in the body of the response."):
                    deduped = xrb_clean
                    if resp_schema:
                        sdesc = clean(resp_schema.get("description", ""))
                        if sdesc and deduped.startswith(sdesc):
                            deduped = deduped[len(sdesc):].strip().lstrip(".,;: \t\n\r")
                    if deduped:
                        preamble, code = _split_xrb(deduped)
                        if preamble:
                            lines.append("")
                            lines.append(preamble)
                        if code:
                            lines.append("")
                            lines.append("```json")
                            lines.append(code)
                            lines.append("```")
                        elif not preamble:
                            lines.append("")
                            lines.append(deduped)

                lines.append("")

        if ep_domain:
            if ep_desc:
                lines.append(ep_desc)
                lines.append("")
            lines.append(f"**Domain:** `{ep_domain}`")
            lines.append("")

    return "\n".join(lines)


def gen_index(tag_data_map):
    lines = [
        "---",
        "title: API Reference",
        "description: Complete reference for all Xbox Live REST API endpoints.",
        "---",
        "",
        "# API Reference",
        "",
        f"The Xbox Live REST API is organized into **{len(TAG_ORDER)} service categories**. Each category corresponds to a different service domain.",
        "",
        "| Tag | Endpoints | Domain |",
        "|-----|-----------|--------|",
    ]
    for tag_name in TAG_ORDER:
        if tag_name in tag_data_map:
            slug = TAG_SLUG.get(tag_name, tag_name.lower().replace(" ", "-"))
            domain = TAG_PRIMARY_DOMAIN.get(tag_name, "")
            count = len(tag_data_map[tag_name]["endpoints"])
            lines.append(f"| [{tag_name}](/reference/{slug}) | {count} | `{domain}` |")
    lines += [
        "",
        "## Common Parameters",
        "",
        "Many endpoints share common path parameters:",
        "",
        "- `{xuid}` — Xbox User ID (64-bit unsigned integer)",
        "- `{scid}` — Service Configuration ID",
        "- `{titleId}` — Title ID",
        "",
        "## Authentication",
        "",
        "Most endpoints require authentication via Xbox Live tokens. Refer to the [Microsoft documentation](https://learn.microsoft.com/en-us/gaming/xbox-live/rest/) for details on authentication flows.",
        "",
    ]
    return "\n".join(lines)


def gen_meta(used_tags):
    pages = ["---Reference---", "index"]
    for tag_name in TAG_ORDER:
        if tag_name in used_tags:
            pages.append(TAG_SLUG.get(tag_name, tag_name.lower().replace(" ", "-")))
    return {"pages": pages}


def main():
    parser = argparse.ArgumentParser(description="Generate wiki pages from an OpenAPI spec")
    parser.add_argument("spec_file", help="Path to the OpenAPI YAML spec file")
    parser.add_argument("wiki_ref_dir", help="Path to the wiki reference output directory")
    args = parser.parse_args()

    spec_file = args.spec_file
    wiki_ref_dir = args.wiki_ref_dir

    print(f"Loading spec: {spec_file}")
    with open(spec_file, "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)

    print(f"  {spec.get('info', {}).get('title', '?')} v{spec.get('info', {}).get('version', '?')}")

    paths = spec.get("paths", {})
    spec_tags = {t["name"] for t in spec.get("tags", [])}

    tag_data = OrderedDict()
    for t in TAG_ORDER:
        tag_data[t] = {"endpoints": []}
    for t in spec_tags:
        if t not in tag_data:
            tag_data[t] = {"endpoints": []}

    total_ops = 0
    for path, item in paths.items():
        for method in ("get", "post", "put", "delete", "patch"):
            op = item.get(method)
            if not op:
                continue
            total_ops += 1
            tag = op.get("tags", ["Miscellaneous"])[0]
            if tag not in tag_data:
                tag_data[tag] = {"endpoints": []}
            tag_data[tag]["endpoints"].append({
                "method": method,
                "path": path,
                "operationId": op.get("operationId", ""),
                "summary": op.get("summary", ""),
                "description": op.get("description", ""),
                "parameters": op.get("parameters", []),
                "requestBody": op.get("requestBody"),
                "responses": op.get("responses", {}),
            })

    print(f"  Paths: {len(paths)}, Endpoints: {total_ops}, Tags: {len(tag_data)}")

    load_schemas(spec)
    print(f"  Schemas: {len(_schemas)}")

    os.makedirs(wiki_ref_dir, exist_ok=True)

    used_tags = set()
    for tag_name, data in tag_data.items():
        if not data["endpoints"]:
            continue
        used_tags.add(tag_name)
        slug = TAG_SLUG.get(tag_name, tag_name.lower().replace(" ", "-"))
        path = os.path.join(wiki_ref_dir, f"{slug}.mdx")
        content = gen_tag_page(tag_name, data)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  {slug}.mdx ({len(data['endpoints'])} endpoints)")

    idx_path = os.path.join(wiki_ref_dir, "index.mdx")
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write(gen_index(tag_data))
    print(f"  index.mdx")

    meta_path = os.path.join(wiki_ref_dir, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(gen_meta(used_tags), f, indent=2)
    print(f"  meta.json")

    print(f"\nDone — {len(used_tags)} tag pages + index + meta.json")


if __name__ == "__main__":
    main()
