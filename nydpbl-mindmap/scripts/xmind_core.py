"""Shared native XMind structure and layout helpers (Python stdlib only)."""
import copy
import math
import re
import unicodedata

MAP = "org.xmind.ui.map.unbalanced"
RIGHT = "org.xmind.ui.logic.right"
LEFT = "org.xmind.ui.logic.left"
THEMES = [
    {"病因", "病因与危险因素"}, {"发病机制"},
    {"症状", "临床表现", "症状与体征", "临床表现与体征"},
    {"诊断"}, {"鉴别诊断"}, {"治疗"}, {"预后", "预后与随访"},
]
COLORS = ["#35738B", "#7671A7", "#BF8C45", "#438779", "#A66C7E", "#597EA8", "#818F49"]
ORDINAL = re.compile(r"^\s*(?:[一二三四五六七八九十]+[、.．:：)）]|[（(](?:[一二三四五六七八九十]+|\d{1,2})[)）]|\d{1,2}[、.．:：)）](?!\d))\s*")
DISPLAY_LABEL = re.compile(r"(?:^|\n)\s*(?:第[一二三四五六七八九十\d]+次课|讨论问题|汇报纪要|人员分工|资料来源|参考资料)(?:[：:\s]|$)|(?:^|\n)\s*来源[：:]\s*(?:https?://|教材|板书|文献|《)")
CITATION = re.compile(r"\[\s*\d+(?:\s*[,，\-–]\s*\d+)*\s*\]")

def strip_ordinal(title):
    return ORDINAL.sub("", title, count=1)

def children(topic):
    return topic.get("children", {}).get("attached", [])

def topics(root):
    yield root
    for child in children(root):
        yield from topics(child)

def width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)

def subtree_stats(topic, depth=1):
    """Relative line units, not pixels. Height does not certify actual rendering."""
    own = max(1, sum(max(1, math.ceil(width(line) / 36)) for line in topic["title"].split("\n")))
    sub = [subtree_stats(c, depth + 1) for c in children(topic)]
    return {"nodes": 1 + sum(s["nodes"] for s in sub),
            "leaves": sum(s["leaves"] for s in sub) if sub else 1,
            "max_depth": max([depth] + [s["max_depth"] for s in sub]),
            "estimated_line_units": max(own, sum(s["estimated_line_units"] for s in sub))}

def layout_plan(root):
    branches = children(root)
    if len(branches) < 2:
        raise ValueError("Balanced layout requires at least two main branches")
    stats = [subtree_stats(b, 2) for b in branches]
    weights = [s["estimated_line_units"] for s in stats]
    # Contiguous split preserves the medical sequence while balancing subtree size.
    choices = []
    for k in range(1, len(branches)):
        r, l = sum(weights[:k]), sum(weights[k:])
        choices.append((max(r, l), abs(r-l), abs(k-len(branches)/2), k))
    split = min(choices)[3]
    result = {"right_number": split, "method": "ordered_subtree_line_estimate",
              "estimated_only": True, "branches": [], "right": {}, "left": {}}
    for index, (branch, stat) in enumerate(zip(branches, stats)):
        result["branches"].append({"id": branch["id"], "title": branch["title"],
                                   "side": "right" if index < split else "left", **stat})
    for side, indices in (("right", range(split)), ("left", range(split, len(branches)))):
        result[side] = {key: sum(stats[i][key] for i in indices)
                       for key in ("nodes", "leaves", "estimated_line_units")}
    return result

def apply_layout(root, split):
    branches = children(root)
    if not 0 < split < len(branches):
        raise ValueError("Both sides must contain branches")
    root["structureClass"] = MAP
    extensions = root.setdefault("extensions", [])
    entry = next((e for e in extensions if e.get("provider") == MAP), None)
    if entry is None:
        entry = {"provider": MAP, "content": []}
        extensions.append(entry)
    items = entry.setdefault("content", [])
    right = next((item for item in items if item.get("name") == "right-number"), None)
    if right is None:
        items.append({"name": "right-number", "content": str(split)})
    else:
        right["content"] = str(split)
    for index, branch in enumerate(branches):
        direction = RIGHT if index < split else LEFT
        for topic in topics(branch):
            topic["structureClass"] = direction

def layout_state(root):
    entry = next((e for e in root.get("extensions", []) if e.get("provider") == MAP), {})
    value = next((x.get("content") for x in entry.get("content", []) if x.get("name") == "right-number"), None)
    if value is None:
        return None
    try:
        split = int(value)
    except (TypeError, ValueError):
        raise ValueError("Invalid right-number")
    if not 0 < split < len(children(root)):
        raise ValueError("Invalid balanced split")
    if root.get("structureClass") != MAP:
        raise ValueError("Split provider requires the map structure")
    for index, branch in enumerate(children(root)):
        expected = RIGHT if index < split else LEFT
        if any(n.get("structureClass") != expected for n in topics(branch)):
            raise ValueError("Branch structure disagrees with right-number")
    return split

def display_warnings(root):
    warnings = []
    for index, branch in enumerate(children(root)):
        if strip_ordinal(branch["title"]) != branch["title"]:
            warnings.append({"id": branch["id"], "issue": "numbered_main_branch"})
    for node in topics(root):
        text = node["title"] + "\n" + node.get("notes", {}).get("plain", {}).get("content", "")
        if DISPLAY_LABEL.search(text):
            warnings.append({"id": node["id"], "issue": "class_or_source_label"})
        if CITATION.search(node["title"]):
            warnings.append({"id": node["id"], "issue": "review_numeric_brackets"})
    return warnings

def json_signature(sheet):
    def node(t):
        return (t["id"], t["title"], t.get("structureClass"), [node(c) for c in children(t)])
    return {"id": sheet["id"], "root": node(sheet["rootTopic"]),
            "relationships": sorted((r["id"], r["end1Id"], r["end2Id"], r.get("title", ""))
                                    for r in sheet.get("relationships", []))}

def xml_signature(sheet, tag):
    def node(t):
        return (t.get("id"), t.findtext(tag("title"), ""),
                t.get("structure-class"),
                [node(c) for c in t.findall(tag("children")+"/"+tag("topics")+"[@type='attached']/"+tag("topic"))])
    return {"id": sheet.get("id"), "root": node(sheet.find(tag("topic"))),
            "relationships": sorted((r.get("id"), r.get("end1"), r.get("end2"), r.findtext(tag("title"), ""))
                                    for r in sheet.findall(tag("relationships")+"/"+tag("relationship")))}

def protected_content(sheet, normalize_titles=False):
    """Snapshot everything except requested layout fields and optional main ordinals."""
    snapshot = copy.deepcopy(sheet)
    snapshot.pop("revisionId", None)
    root = snapshot["rootTopic"]
    if normalize_titles:
        for b in children(root):
            b["title"] = strip_ordinal(b["title"])
    root["extensions"] = [e for e in root.get("extensions", []) if e.get("provider") != MAP]
    for n in topics(root):
        n.pop("structureClass", None)
    return snapshot
