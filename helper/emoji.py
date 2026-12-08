"""Emoji list for the laptop-side picker: the full current Unicode emoji set, read from emoji_data.tsv
(built by tools/build_emoji.py from Unicode's emoji-test.txt and CLDR keywords)."""
import os
import sys

FILE = "emoji_data.tsv"


def _path() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))     # PyInstaller unpacks data files here
    return os.path.join(base, FILE)


def items() -> list:
    """[(shown text, emoji, search text)]. Plain emoji first in keyboard order, then skin-tone variants.
    Search text holds the name, keywords and group, so 'lol', 'india' or 'food' all find things."""
    plain, toned = [], []
    with open(_path(), encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 5:
                continue
            ch, name, words, group, skin = parts
            (toned if skin == "1" else plain).append((f"{ch}   {name}", ch, f"{name} {words} {group}".lower()))
    return plain + toned
