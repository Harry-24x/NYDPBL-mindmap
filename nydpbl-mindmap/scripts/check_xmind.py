"""Check native XMind container integrity; does not certify layout or medical content."""
import argparse
import json
from pathlib import Path
import zipfile

def inspect(filename):
    with zipfile.ZipFile(filename) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Duplicate ZIP member")
        if archive.testzip() is not None:
            raise ValueError("Corrupt ZIP member")
        for name in ("content.json", "metadata.json", "manifest.json"):
            if name not in archive.namelist():
                raise ValueError(f"Missing member: {name}")
        sheets = json.loads(archive.read("content.json"))
        metadata = json.loads(archive.read("metadata.json"))
        manifest = json.loads(archive.read("manifest.json"))
        if not isinstance(manifest.get("file-entries"), dict):
            raise ValueError("Manifest needs file-entries")
        for member in ("content.json", "metadata.json"):
            if member not in manifest["file-entries"]:
                raise ValueError(f"Manifest omits {member}")
        for member in manifest["file-entries"]:
            if member not in archive.namelist():
                raise ValueError(f"Missing manifest target: {member}")
    if not isinstance(sheets, list) or len(sheets) != 1:
        raise ValueError("Expected one complete sheet")
    all_ids = set()
    stats = []
    def unique(value):
        if not isinstance(value, str) or not value or value in all_ids:
            raise ValueError(f"Invalid or duplicate ID: {value}")
        all_ids.add(value)
    for sheet in sheets:
        unique(sheet.get("id"))
        topics = set()
        notes_count = 0
        def visit(topic):
            nonlocal notes_count
            unique(topic.get("id"))
            topics.add(topic["id"])
            if topic.get("class") != "topic" or not isinstance(topic.get("title"), str) or not topic["title"].strip():
                raise ValueError("Invalid topic")
            if "notes" in topic:
                content = topic["notes"].get("plain", {}).get("content")
                if not isinstance(content, str):
                    raise ValueError("Invalid plain note")
                notes_count += 1
            children = topic.get("children", {}).get("attached", [])
            if not isinstance(children, list):
                raise ValueError("Invalid attached children")
            for child in children:
                visit(child)
        visit(sheet["rootTopic"])
        rels = sheet.get("relationships", [])
        for rel in rels:
            unique(rel.get("id"))
            if rel.get("end1Id") not in topics or rel.get("end2Id") not in topics:
                raise ValueError("Dangling relationship endpoint")
            if not isinstance(rel.get("title"), str) or not rel["title"].strip():
                raise ValueError("Missing relationship label")
        stats.append({"title": sheet.get("title"), "topics": len(topics),
                      "relationships": len(rels), "notes": notes_count})
    if metadata.get("activeSheetId") not in {s["id"] for s in sheets}:
        raise ValueError("Invalid active sheet")
    return {"status": "structurally_valid", "sheet_count": len(sheets),
            "sheets": stats, "application_open_verified": False,
            "visual_layout_verified": False, "medical_content_verified": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.file), ensure_ascii=False, indent=2))
