"""Minimally revise layout/main ordinals, preserving native topics and relationships."""
import argparse
import json
from pathlib import Path
import uuid
import xml.etree.ElementTree as ET
import zipfile
from check_xmind import inspect
from xmind_core import (MAP, topics, children, layout_plan, apply_layout,
                        strip_ordinal, protected_content)

def sync_xml(payload, sheet, balance):
    tree = ET.fromstring(payload)
    namespace = tree.tag[1:].split("}")[0] if tree.tag.startswith("{") else ""
    if namespace:
        ET.register_namespace("", namespace)
    tag = lambda name: "{"+namespace+"}"+name if namespace else name
    xml_sheet = tree.find(tag("sheet"))
    xml_root = xml_sheet.find(tag("topic"))
    xml_topics = {n.get("id"): n for n in xml_root.iter(tag("topic"))}
    for node in topics(sheet["rootTopic"]):
        target = xml_topics[node["id"]]
        title = target.find(tag("title"))
        if title is None:
            title = ET.SubElement(target, tag("title"))
        title.text = node["title"]
        if balance:
            target.set("structure-class", node["structureClass"])
    if balance:
        extension = xml_root.find(tag("extensions"))
        if extension is None:
            extension = ET.SubElement(xml_root, tag("extensions"))
        entry = next((e for e in extension if e.get("provider") == MAP), None)
        if entry is None:
            entry = ET.SubElement(extension, tag("extension"), {"provider": MAP})
        content = entry.find(tag("content"))
        if content is None:
            content = ET.SubElement(entry, tag("content"))
        number = content.find(tag("right-number"))
        if number is None:
            number = ET.SubElement(content, tag("right-number"))
        split = next(x["content"] for e in sheet["rootTopic"]["extensions"]
                     if e["provider"] == MAP for x in e["content"] if x["name"] == "right-number")
        number.text = split
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)

def revise(source, output, balance=False, strip_numbers=False, overwrite=False):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError("Write a new file; the source must remain intact")
    if not balance and not strip_numbers:
        raise ValueError("Select --balance and/or --strip-branch-numbers")
    if output.exists() and not overwrite:
        raise FileExistsError("Output exists; choose a new path or pass --overwrite")
    inspect(source)
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        members = {info.filename: archive.read(info.filename) for info in infos}
    sheets = json.loads(members["content.json"])
    sheet = sheets[0]
    before = protected_content(sheet, normalize_titles=strip_numbers)
    root = sheet["rootTopic"]
    if strip_numbers:
        for branch in children(root):
            branch["title"] = strip_ordinal(branch["title"])
    plan = layout_plan(root)
    if balance:
        apply_layout(root, plan["right_number"])
    sheet["revisionId"] = str(uuid.uuid4())
    if protected_content(sheet, normalize_titles=strip_numbers) != before:
        raise ValueError("Protected content changed")
    members["content.json"] = json.dumps(sheets, ensure_ascii=False).encode("utf8")
    if "content.xml" in members:
        members["content.xml"] = sync_xml(members["content.xml"], sheet, balance)
    # A previous image cannot prove the revised layout. Let XMind recreate it.
    dropped = [name for name in members if name.lower().startswith("thumbnails/")]
    for name in dropped:
        members.pop(name)
    manifest = json.loads(members["manifest.json"])
    for name in dropped:
        manifest["file-entries"].pop(name, None)
    members["manifest.json"] = json.dumps(manifest, ensure_ascii=False).encode("utf8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in infos:
            if info.filename in members:
                archive.writestr(info, members[info.filename])
    report = inspect(output)
    report.update({"protected_content_preserved": True,
                   "removed_stale_previews": dropped,
                   "changes": {"balance": balance, "strip_branch_numbers": strip_numbers}})
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--balance", action="store_true")
    parser.add_argument("--strip-branch-numbers", action="store_true")
    parser.add_argument("--audit", type=Path, help="Optional internal audit path")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if args.audit and args.audit.resolve() in {args.source.resolve(), args.out.resolve()}:
        raise ValueError("Audit path must be distinct")
    if args.audit and args.audit.exists() and not args.overwrite:
        raise FileExistsError("Audit exists; choose a new path or pass --overwrite")
    report = revise(args.source, args.out, args.balance, args.strip_branch_numbers, args.overwrite)
    if args.audit:
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        args.audit.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(report, ensure_ascii=False))
