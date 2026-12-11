"""Generate one balanced, editable PBL XMind canvas; stdlib only."""
import argparse
import json
from pathlib import Path
import re
import uuid
import zipfile
from xmind_core import THEMES, COLORS, DISPLAY_LABEL, strip_ordinal, layout_plan, apply_layout

def uid():
    return uuid.uuid4().hex

def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)

def validate_input(data, custom=False):
    if not isinstance(data, dict) or not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("A non-empty central title is required")
    branches = data.get("branches")
    if not isinstance(branches, list) or len(branches) < 2:
        raise ValueError("At least two main branches are required")
    if not custom and (len(branches) != 7 or any(
            strip_ordinal(b.get("title", "")) not in aliases
            for b, aliases in zip(branches, THEMES) if isinstance(b, dict))):
        raise ValueError("Use the seven medical themes or --allow-custom-branches")
    if "reasoning" in data:
        raise ValueError("Integrate reasoning in the seven themes, not another sheet")
    seen = set()
    def check(node):
        if not isinstance(node, dict):
            raise ValueError("Each topic must be an object")
        for key in ("id", "title"):
            if not isinstance(node.get(key), str) or not node[key].strip():
                raise ValueError(f"Each topic needs non-empty {key}")
        if node["id"] in seen:
            raise ValueError(f"Duplicate input ID: {node['id']}")
        seen.add(node["id"])
        if "notes" in node and not isinstance(node["notes"], str):
            raise ValueError("Notes must be a string")
        if DISPLAY_LABEL.search(node["title"] + "\n" + node.get("notes", "")):
            raise ValueError("Move class/source labels into internal evidence metadata")
        if not isinstance(node.get("children", []), list):
            raise ValueError("Children must be an array")
        if "color" in node and not re.fullmatch(r"#[0-9a-fA-F]{6}", node["color"]):
            raise ValueError("Color must be a six-digit hex value")
        if "evidence" in node and not isinstance(node["evidence"], list):
            raise ValueError("Evidence must be an internal array")
        for child in node.get("children", []):
            check(child)
    if "notes" in data and not isinstance(data["notes"], str):
        raise ValueError("Central notes must be a string")
    if DISPLAY_LABEL.search(data["title"] + "\n" + data.get("notes", "")):
        raise ValueError("Move central provenance/class labels into internal records")
    for b in branches:
        check(b)
    relations = data.get("relationships", [])
    if not isinstance(relations, list):
        raise ValueError("Relationships must be an array")
    pairs = set()
    for rel in relations:
        if not isinstance(rel, dict) or any(not isinstance(rel.get(k), str) or not rel[k].strip()
                                            for k in ("from", "to", "title")):
            raise ValueError("Each relationship needs from, to and title")
        if rel["from"] not in seen or rel["to"] not in seen:
            raise ValueError("Unknown relationship endpoint")
        if rel["from"] == rel["to"]:
            raise ValueError("Self-relations are not supported")
        signature = (rel["from"], rel["to"], rel["title"])
        if signature in pairs:
            raise ValueError("Duplicate relationship")
        if DISPLAY_LABEL.search(rel["title"]):
            raise ValueError("Relationship label must explain the medical connection")
        pairs.add(signature)

def build(data):
    mapping = {}
    def topic(node, depth=0, color=None):
        identifier = uid()
        if node.get("id"):
            mapping[node["id"]] = identifier
        title = strip_ordinal(node["title"]) if depth == 1 else node["title"]
        result = {"id": identifier, "class": "topic", "title": title}
        if node.get("notes"):
            result["notes"] = {"plain": {"content": node["notes"]}}
        if color:
            props = {"line-color": color, "fo:color": color}
            if depth == 1:
                props["fo:font-weight"] = "bold"
            result["style"] = {"properties": props}
        attached = []
        for i, child in enumerate(node.get("children", [])):
            c = child.get("color", COLORS[i % len(COLORS)]) if depth == 0 else color
            attached.append(topic(child, depth + 1, c))
        if attached:
            result["children"] = {"attached": attached}
        return result
    root = topic({"title": data["title"], "notes": data.get("notes", ""), "children": data["branches"]})
    plan = layout_plan(root)
    apply_layout(root, plan["right_number"])
    links = [{"id": uid(), "end1Id": mapping[r["from"]], "end2Id": mapping[r["to"]],
              "title": r["title"], "style": {"properties": {
                  "arrow-end-class": "org.xmind.arrowShape.triangle",
                  "line-pattern": "dash", "line-color": "#A06C65"}}}
             for r in data.get("relationships", [])]
    return [{"id": uid(), "class": "sheet", "title": "完整导图", "rootTopic": root, "relationships": links}]

def markdown(data):
    lines = ["# " + data["title"], ""]
    def add(node, depth):
        title = strip_ordinal(node["title"]) if depth == 0 else node["title"]
        lines.append("  " * depth + "- " + title.replace("\n", " "))
        for child in node.get("children", []):
            add(child, depth + 1)
    for branch in data["branches"]:
        add(branch, 0)
    labels = {n["id"]: n["title"] for b in data["branches"] for n in walk(b)}
    if data.get("relationships"):
        lines.extend(["", "## 关键关系", ""])
        for r in data["relationships"]:
            lines.append(f"- {labels[r['from']]} → {labels[r['to']]}：{r['title']}")
    return "\n".join(lines) + "\n"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Output stem, without extension")
    parser.add_argument("--plan-only", action="store_true", help="Write an internal .plan.json, not XMind")
    parser.add_argument("--audit", type=Path, help="Optional internal audit path; not a delivery attachment")
    parser.add_argument("--with-outline", action="store_true", help="Only when an outline is requested")
    parser.add_argument("--allow-custom-branches", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    validate_input(data, args.allow_custom_branches)
    sheets = build(data)
    targets = [Path(str(args.out) + (".plan.json" if args.plan_only else ".xmind"))]
    if not args.plan_only and args.with_outline:
        targets.append(Path(str(args.out) + ".md"))
    if args.audit:
        targets.append(args.audit)
    resolved = [p.resolve() for p in targets]
    if args.input.resolve() in resolved or len(set(resolved)) != len(resolved):
        raise ValueError("Input/output paths must be distinct")
    if not args.overwrite and any(p.exists() for p in targets):
        raise FileExistsError("Output exists; choose a new stem or pass --overwrite")
    for p in targets:
        p.parent.mkdir(parents=True, exist_ok=True)
    plan = layout_plan(sheets[0]["rootTopic"])
    if args.plan_only:
        targets[0].write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf8")
        report = {"plan": plan, "file_generated": False}
    else:
        with zipfile.ZipFile(targets[0], "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("content.json", json.dumps(sheets, ensure_ascii=False))
            archive.writestr("metadata.json", json.dumps({
                "creator": {"name": "NYDPBL mindmap"}, "activeSheetId": sheets[0]["id"]}))
            archive.writestr("manifest.json", json.dumps({
                "file-entries": {"content.json": {}, "metadata.json": {}}}))
        from check_xmind import inspect
        report = inspect(targets[0], strict=True)
        if args.with_outline:
            targets[1].write_text(markdown(data), encoding="utf8")
    if args.audit:
        args.audit.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps({"outputs": [str(p) for p in targets], "report": report}, ensure_ascii=False))

if __name__ == "__main__":
    main()
