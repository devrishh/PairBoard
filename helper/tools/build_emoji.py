"""Builds helper/emoji_data.tsv from Unicode's emoji-test.txt plus CLDR English keywords.

Usage: python tools/build_emoji.py emoji-test.txt cldr_annotations.json [cldr_annotations_derived.json]
Sources: https://unicode.org/Public/emoji/latest/emoji-test.txt and the unicode-org/cldr-json annotations files.
Output lines: emoji TAB name TAB keywords TAB group TAB skin(0/1). Fully-qualified emoji only, in Unicode keyboard order.
"""
import json
import os
import re
import sys

TONES = set(range(0x1F3FB, 0x1F400))


def load_keywords(*paths):
    kw = {}
    for p in paths:
        data = json.load(open(p, encoding="utf-8"))
        root = data.get("annotations") or data.get("annotationsDerived")
        for ch, v in root["annotations"].items():
            kw.setdefault(ch, v.get("default", []))
    return kw


def build(test_path, kw):
    rows, group = [], ""
    for line in open(test_path, encoding="utf-8"):
        if line.startswith("# group:"):
            group = line.split(":", 1)[1].strip()
            continue
        m = re.match(r"^([0-9A-F ]+?)\s*;\s*fully-qualified\s*#\s*\S+\s+E[\d.]+\s+(.+?)\s*$", line)
        if not m:
            continue
        ch = "".join(chr(int(c, 16)) for c in m.group(1).split())
        words = kw.get(ch) or kw.get(ch.replace("️", "")) or []
        skin = 1 if any(ord(c) in TONES for c in ch) else 0
        rows.append((ch, m.group(2), " ".join(words), group, skin))
    return rows


if __name__ == "__main__":
    kw = load_keywords(*sys.argv[2:])
    rows = build(sys.argv[1], kw)
    out = os.path.join(os.path.dirname(__file__), "..", "emoji_data.tsv")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    print(f"{len(rows)} emoji written to {os.path.normpath(out)}")
