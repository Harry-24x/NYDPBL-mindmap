"""Build native editable XMind from a curated PBL JSON outline (stdlib only)."""
import argparse
import json
from pathlib import Path
import uuid
import zipfile

BRANCHES = ["病因", "发病机制", "症状", "诊断", "鉴别诊断", "治疗", "预后"]
COLORS = ["#35738B", "#6D65A8", "#BD8151", "#467D67", "#A86574", "#497FB5", "#8A784A"]

def uid():
    return uuid.uuid4().hex

def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)

def validate_input(data, custom=False):
    if not isinstance(data, dict):
        raise ValueError("Input must be an object")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("A non-empty title is required")
    if "notes" in data and not isinstance(data["notes"], str):
        raise ValueError("Root notes must be a string")
    branches = data.get("branches")
    if not isinstance(branches, list) or len(branches) != 7:
        raise ValueError("Exactly seven branches are required")
    seen = set()
    def check(node):
        if not isinstance(node, dict):
            raise ValueError("Each topic must be an object")
        for key in ("id", "title"):
            if not isinstance(node.get(key), str) or not node[key].strip():
                raise ValueError(f"Each topic needs a non-empty {key}")
        if node["id"] in seen:
            raise ValueError(f"Duplicate input ID: {node['id']}")
        seen.add(node["id"])
        if "notes" in node and not isinstance(node["notes"], str):
            raise ValueError(f"Notes must be a string: {node['id']}")
        if not isinstance(node.get("children", []), list):
            raise ValueError(f"Children must be an array: {node['id']}")
        for child in node.get("children", []):
            check(child)
    for branch in branches:
        check(branch)
    if not custom and [b["title"] for b in branches] != BRANCHES:
        raise ValueError("Branch titles/order must match the seven PBL themes")
    branch_ids = seen.copy()
    if "reasoning" in data:
        raise ValueError("Put case reasoning in topic notes; output is one complete sheet")
    relations = data.get("relationships", [])
    if not isinstance(relations, list):
        raise ValueError("Relationships must be an array")
    pairs = set()
    for rel in relations:
        if not isinstance(rel, dict):
            raise ValueError("Each relationship must be an object")
        for key in ("from", "to", "title"):
            if not isinstance(rel.get(key), str) or not rel[key].strip():
                raise ValueError(f"Relationship needs non-empty {key}")
        if rel["from"] not in branch_ids or rel["to"] not in branch_ids:
            raise ValueError(f"Unknown relationship endpoint: {rel}")
        if rel["from"] == rel["to"]:
            raise ValueError("Self-relations are not supported")
        signature = (rel["from"], rel["to"], rel["title"])
        if signature in pairs:
            raise ValueError(f"Duplicate relationship: {signature}")
        pairs.add(signature)

def make_sheet(title, tree, relations):
    mapping = {}
    def topic(node, depth=0, color=None):
        new_id = uid()
        if node.get("id"):
            mapping[node["id"]] = new_id
        t = {"id": new_id, "class": "topic", "title": node["title"]}
        if depth == 0:
            t["structureClass"] = "org.xmind.ui.map.unbalanced"
        if node.get("notes"):
            t["notes"] = {"plain": {"content": node["notes"]}}
        if color:
            t["style"] = {"properties": {"line-color": color, "fo:color": color}}
        children = []
        for index, child in enumerate(node.get("children", [])):
            child_color = COLORS[index % len(COLORS)] if depth == 0 else color
            children.append(topic(child, depth + 1, child_color))
        if children:
            t["children"] = {"attached": children}
        return t
    root = topic(tree)
    links = []
    for rel in relations:
        if rel["from"] in mapping and rel["to"] in mapping:
            links.append({
                "id": uid(), "end1Id": mapping[rel["from"]], "end2Id": mapping[rel["to"]],
                "title": rel["title"], "style": {"properties": {
                    "arrow-end-class": "org.xmind.arrowShape.triangle",
                    "line-pattern": "dash", "line-color": "#AD6B63"}}
            })
    return {"id": uid(), "class": "sheet", "title": title,
            "rootTopic": root, "relationships": links}

def markdown(data):
    lines = ["# " + data["title"], ""]
    if data.get("notes"):
        lines.extend([data["notes"], ""])
    def add(node, depth):
        lines.append("  " * depth + "- " + node["title"].replace("\n", " "))
        if node.get("notes"):
            for line in node["notes"].splitlines():
                lines.append("  " * (depth + 1) + "> " + line)
        for child in node.get("children", []):
            add(child, depth + 1)
    for branch in data["branches"]:
        add(branch, 0)
    labels = {n["id"]: n["title"] for b in data["branches"] for n in walk(b)}
    if data.get("relationships"):
        lines.extend(["", "## 关键关系", ""])
        for rel in data["relationships"]:
            lines.append(f"- {labels[rel['from']]} → {labels[rel['to']]}：{rel['title']}")
    return "\n".join(lines) + "\n"

def build(data):
    root = {"title": data["title"], "notes": data.get("notes", ""),
            "children": data["branches"]}
    return [make_sheet("完整导图", root, data.get("relationships", []))]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Output stem (without extension)")
    parser.add_argument("--allow-custom-branches", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    validate_input(data, args.allow_custom_branches)
    stem = str(args.out)
    targets = [Path(stem + ext) for ext in (".xmind", ".md", ".audit.json")]
    if args.input.resolve() in [p.resolve() for p in targets]:
        raise ValueError("Output must not overwrite input")
    if not args.overwrite and any(p.exists() for p in targets):
        raise FileExistsError("Output exists; choose a new stem or pass --overwrite")
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
    sheets = build(data)
    with zipfile.ZipFile(targets[0], "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("content.json", json.dumps(sheets, ensure_ascii=False))
        archive.writestr("metadata.json", json.dumps({
            "creator": {"name": "NYDPBL mindmap"}, "activeSheetId": sheets[0]["id"]}))
        archive.writestr("manifest.json", json.dumps({
            "file-entries": {"content.json": {}, "metadata.json": {}}}))
    from check_xmind import inspect
    report = inspect(targets[0])
    targets[1].write_text(markdown(data), encoding="utf-8")
    targets[2].write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"outputs": [str(p) for p in targets], "audit": report}, ensure_ascii=False))

if __name__ == "__main__":
    main()
