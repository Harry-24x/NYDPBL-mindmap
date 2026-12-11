"""Check a single XMind canvas, native links, layout and optional JSON/XML parity."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile
from xmind_core import topics, children, layout_plan, layout_state, display_warnings, json_signature, xml_signature

def inspect(filename, strict=False):
    xml_bytes = None
    with zipfile.ZipFile(filename) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip() is not None:
            raise ValueError("Invalid ZIP container")
        for name in ("content.json", "metadata.json", "manifest.json"):
            if name not in names:
                raise ValueError(f"Missing member: {name}")
        sheets = json.loads(archive.read("content.json"))
        metadata = json.loads(archive.read("metadata.json"))
        manifest = json.loads(archive.read("manifest.json"))
        entries = manifest.get("file-entries")
        if not isinstance(entries, dict):
            raise ValueError("Manifest needs file-entries")
        if not {"content.json", "metadata.json"} <= set(entries):
            raise ValueError("Manifest omits core files")
        for member in entries:
            if member not in names:
                raise ValueError(f"Missing manifest target: {member}")
        if "content.xml" in names:
            if "content.xml" not in entries:
                raise ValueError("Manifest omits content.xml")
            xml_bytes = archive.read("content.xml")
    if not isinstance(sheets, list) or len(sheets) != 1:
        raise ValueError("Expected one complete sheet")
    sheet = sheets[0]
    ids = set()
    def unique(identifier):
        if not isinstance(identifier, str) or not identifier or identifier in ids:
            raise ValueError(f"Invalid or duplicate ID: {identifier}")
        ids.add(identifier)
    unique(sheet.get("id"))
    root = sheet["rootTopic"]
    node_list = list(topics(root))
    for n in node_list:
        unique(n.get("id"))
        if n.get("class", "topic") != "topic" or not isinstance(n.get("title"), str) or not n["title"].strip():
            raise ValueError("Invalid native topic")
        if "notes" in n and not isinstance(n["notes"].get("plain", {}).get("content"), str):
            raise ValueError("Invalid plain notes")
        if not isinstance(children(n), list):
            raise ValueError("Invalid attached children")
    node_ids = {n["id"] for n in node_list}
    for rel in sheet.get("relationships", []):
        unique(rel.get("id"))
        if rel.get("end1Id") not in node_ids or rel.get("end2Id") not in node_ids:
            raise ValueError("Dangling relationship endpoint")
        if not isinstance(rel.get("title"), str) or not rel["title"].strip():
            raise ValueError("Missing relationship label")
    if metadata.get("activeSheetId") != sheet["id"]:
        raise ValueError("Invalid active sheet")
    xml_checked = False
    if xml_bytes:
        xml = ET.fromstring(xml_bytes)
        ns = xml.tag.split("}")[0] + "}" if xml.tag.startswith("{") else ""
        tag = lambda name: ns + name
        xml_sheets = xml.findall(tag("sheet"))
        if len(xml_sheets) != 1 or json_signature(sheet) != xml_signature(xml_sheets[0], tag):
            raise ValueError("JSON/XML topic hierarchy, title, ID, structure or relationship mismatch")
        split = layout_state(root)
        if split is not None:
            xml_root = xml_sheets[0].find(tag("topic"))
            extension = xml_root.find(tag("extensions")+"/"+tag("extension")+"[@provider='org.xmind.ui.map.unbalanced']")
            value = None if extension is None else extension.findtext(tag("content")+"/"+tag("right-number"))
            if value != str(split):
                raise ValueError("JSON/XML right-number mismatch")
        xml_checked = True
    warnings = display_warnings(root)
    if strict and warnings:
        raise ValueError("Rendered label checks need review: " + json.dumps(warnings))
    if strict and layout_state(root) is None:
        raise ValueError("Expected an explicit two-sided layout")
    return {"status": "structurally_valid", "sheet_count": 1,
            "topics": len(node_list), "relationships": len(sheet.get("relationships", [])),
            "notes": sum("notes" in n for n in node_list), "display_warnings": warnings,
            "json_xml_parity_checked": xml_checked, "right_number": layout_state(root),
            "layout_plan": layout_plan(root),
            "application_open_verified": False, "visual_layout_verified": False,
            "medical_content_verified": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(args.file, args.strict), ensure_ascii=False, indent=2))
