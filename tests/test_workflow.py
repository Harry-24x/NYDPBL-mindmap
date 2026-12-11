"""Regression tests use synthetic topics only; no patient data or source documents."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "nydpbl-mindmap" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from build_xmind import build, validate_input
from check_xmind import inspect
from revise_xmind import revise
from xmind_core import (MAP, RIGHT, LEFT, children, topics, layout_plan, apply_layout,
                        strip_ordinal, protected_content)

def draft(weights=(2, 3, 4, 5, 2, 12, 3)):
    names = ["病因与危险因素", "发病机制", "临床表现与体征", "诊断", "鉴别诊断", "治疗", "预后与随访"]
    branches = []
    for i, (name, count) in enumerate(zip(names, weights)):
        branches.append({"id": f"b{i}", "title": name, "children": [
            {"id": f"n{i}_{j}", "title": f"虚构概念 {i}-{j}"} for j in range(count)]})
    branches[0]["children"][0]["evidence"] = [{"material": "internal-secret-source.txt"}]
    return {"title": "虚构 PBL 结构演示", "branches": branches,
            "relationships": [{"from": "n0_0", "to": "n5_0", "title": "示意联系"}]}

def xml_bytes(sheet):
    ns = "urn:xmind:xmap:xmlns:content:2.0"
    ET.register_namespace("", ns)
    tag = lambda name: "{"+ns+"}"+name
    root = ET.Element(tag("xmap-content"), {"version": "2.0"})
    s = ET.SubElement(root, tag("sheet"), {"id": sheet["id"]})
    def add(parent, node):
        attrs = {"id": node["id"]}
        if node.get("structureClass"):
            attrs["structure-class"] = node["structureClass"]
        t = ET.SubElement(parent, tag("topic"), attrs)
        ET.SubElement(t, tag("title")).text = node["title"]
        if node.get("notes"):
            ET.SubElement(ET.SubElement(t, tag("notes")), tag("plain")).text = node["notes"]["plain"]["content"]
        if children(node):
            attached = ET.SubElement(ET.SubElement(t, tag("children")), tag("topics"), {"type": "attached"})
            for child in children(node):
                add(attached, child)
        if node.get("extensions"):
            extensions = ET.SubElement(t, tag("extensions"))
            for entry in node["extensions"]:
                e = ET.SubElement(extensions, tag("extension"), {"provider": entry["provider"]})
                content = ET.SubElement(e, tag("content"))
                for item in entry.get("content", []):
                    ET.SubElement(content, tag(item["name"])).text = item["content"]
    add(s, sheet["rootTopic"])
    rels = ET.SubElement(s, tag("relationships"))
    for rel in sheet["relationships"]:
        e = ET.SubElement(rels, tag("relationship"), {"id": rel["id"], "end1": rel["end1Id"], "end2": rel["end2Id"]})
        ET.SubElement(e, tag("title")).text = rel["title"]
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

def package(target, sheets, xml=True, extra=True):
    members = {
        "content.json": json.dumps(sheets, ensure_ascii=False).encode("utf8"),
        "metadata.json": json.dumps({"activeSheetId": sheets[0]["id"]}).encode()}
    if xml:
        members["content.xml"] = xml_bytes(sheets[0])
    if extra:
        members["Thumbnails/thumbnail.png"] = b"stale test preview"
        members["attachments/keep.bin"] = b"\x00preserve-this-resource"
    members["manifest.json"] = json.dumps({"file-entries": {name: {} for name in members}}).encode()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in members.items():
            z.writestr(name, content)

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def test_single_canvas_and_complete_native_content(self):
        d = draft()
        validate_input(d)
        sheets = build(d)
        self.assertEqual(len(sheets), 1)
        self.assertEqual(len(list(topics(sheets[0]["rootTopic"]))),
                         1 + sum(1+len(b["children"]) for b in d["branches"]))
        self.assertEqual(len(sheets[0]["relationships"]), 1)
        self.assertNotIn("internal-secret-source", json.dumps(sheets))
        p = self.dir/"native.xmind"
        package(p, sheets)
        self.assertTrue(inspect(p, strict=True)["json_xml_parity_checked"])
    def test_weighted_ordered_split_not_branch_count(self):
        d = draft((4, 4, 4, 4, 4, 80, 4))
        root = build(d)[0]["rootTopic"]
        plan = layout_plan(root)
        self.assertEqual(plan["right_number"], 5)
        self.assertEqual([x["title"] for x in plan["branches"]], [b["title"] for b in d["branches"]])
        self.assertTrue(plan["estimated_only"])
        self.assertTrue(all(n["structureClass"] == LEFT for n in topics(children(root)[5])))
    def test_title_length_influences_estimate(self):
        d = draft()
        r = build(d)[0]["rootTopic"]
        before = layout_plan(r)["branches"][0]["estimated_line_units"]
        children(children(r)[0])[0]["title"] = "很长的虚构概念" * 50
        after = layout_plan(r)["branches"][0]["estimated_line_units"]
        self.assertGreater(after, before)
    def test_minimal_revision_and_xml_sync(self):
        sheets = build(draft())
        root = sheets[0]["rootTopic"]
        for b in children(root):
            b["title"] = "一、" + b["title"]
            for n in topics(b):
                n.pop("class", None)  # Existing XMind commonly omits it.
        sheets[0]["customField"] = {"preserve": [1, 2, 3]}
        original = self.dir/"original.xmind"
        output = self.dir/"revised.xmind"
        package(original, sheets)
        before = original.read_bytes()
        report = revise(original, output, balance=True, strip_numbers=True)
        self.assertEqual(original.read_bytes(), before)
        self.assertTrue(report["json_xml_parity_checked"])
        self.assertTrue(report["protected_content_preserved"])
        with zipfile.ZipFile(output) as z:
            revised = json.loads(z.read("content.json"))[0]
            self.assertEqual(protected_content(sheets[0], True), protected_content(revised, True))
            self.assertEqual(z.read("attachments/keep.bin"), b"\x00preserve-this-resource")
            self.assertNotIn("Thumbnails/thumbnail.png", z.namelist())
            self.assertNotIn("Thumbnails/thumbnail.png", json.loads(z.read("manifest.json"))["file-entries"])
        inspect(output, strict=True)
    def test_medical_source_word_and_numbers_survive(self):
        d = draft()
        d["branches"][0]["children"][0]["title"] = "来源：具有多向分化潜能的细胞"
        d["branches"][0]["children"][1]["title"] = "5.5 cm（虚构数值）"
        validate_input(d)
        p = self.dir/"semantic.xmind"
        package(p, build(d))
        self.assertEqual(inspect(p, strict=True)["display_warnings"], [])
        self.assertEqual(strip_ordinal("1.5 cm"), "1.5 cm")
        self.assertEqual(strip_ordinal("一、诊断"), "诊断")
        self.assertEqual(strip_ordinal("2. 诊断"), "诊断")
    def test_rejects_rendered_provenance_and_class_labels(self):
        for title in ("第3次课：整理", "讨论问题：原因", "资料来源：教材", "来源：https://example.org"):
            d = draft()
            d["branches"][0]["children"][0]["title"] = title
            with self.assertRaises(ValueError):
                validate_input(d)
    def test_rejects_duplicate_or_dangling_links(self):
        d = draft()
        d["relationships"][0]["to"] = "missing"
        with self.assertRaises(ValueError):
            validate_input(d)
        d = draft()
        d["branches"][1]["id"] = "b0"
        with self.assertRaises(ValueError):
            validate_input(d)
    def test_aliases_and_custom_structure(self):
        d = draft()
        d["branches"][0]["title"] = "一、病因"
        validate_input(d)
        self.assertEqual(children(build(d)[0]["rootTopic"])[0]["title"], "病因")
        d["branches"] = d["branches"][:3]
        d["relationships"] = []
        with self.assertRaises(ValueError):
            validate_input(d)
        validate_input(d, custom=True)
        self.assertEqual(len(build(d)), 1)
    def test_rejects_xml_divergence(self):
        s = build(draft())
        p = self.dir/"mismatch.xmind"
        package(p, s)
        with zipfile.ZipFile(p) as z:
            members = {n: z.read(n) for n in z.namelist()}
        members["content.xml"] = members["content.xml"].replace("虚构 PBL 结构演示".encode(), b"wrong")
        with zipfile.ZipFile(p, "w") as z:
            for n, content in members.items():
                z.writestr(n, content)
        with self.assertRaisesRegex(ValueError, "JSON/XML"):
            inspect(p)
    def test_rejects_multiple_sheets_and_bad_layout(self):
        sheets = build(draft())
        p = self.dir/"multi.xmind"
        package(p, sheets+sheets, xml=False)
        with self.assertRaisesRegex(ValueError, "one complete sheet"):
            inspect(p)
        sheets = build(draft())
        children(sheets[0]["rootTopic"])[0]["structureClass"] = LEFT
        package(p, sheets, xml=False)
        with self.assertRaises(ValueError):
            inspect(p)
    def test_cli_default_only_xmind_and_overwrite_guard(self):
        source = self.dir/"input.json"
        source.write_text(json.dumps(draft(), ensure_ascii=False), encoding="utf8")
        stem = self.dir/"final"
        command = [sys.executable, str(SCRIPTS/"build_xmind.py"), str(source), "--out", str(stem)]
        result = subprocess.run(command, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual({p.name for p in self.dir.iterdir()}, {"input.json", "final.xmind"})
        before = (self.dir/"final.xmind").read_bytes()
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual((self.dir/"final.xmind").read_bytes(), before)
    def test_source_cannot_be_overwritten(self):
        p = self.dir/"source.xmind"
        package(p, build(draft()))
        before = p.read_bytes()
        with self.assertRaises(ValueError):
            revise(p, p, balance=True, overwrite=True)
        self.assertEqual(p.read_bytes(), before)

if __name__ == "__main__":
    unittest.main()
