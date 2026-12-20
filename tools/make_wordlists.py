"""Builds the autocorrect word lists in web/ (words-en.txt, words-nl.txt).

Source: FrequencyWords by Hermit Dave (OpenSubtitles 2018), content licensed CC BY-SA 4.0.
Keeps the most common words the phone keyboard can type (a-z, two letters or more),
most common first. Run from the repo root:  python3 tools/make_wordlists.py
"""
import re
import urllib.request
from pathlib import Path

SRC = "https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/{0}/{0}_50k.txt"
LANGS = {"en": "English", "nl": "Dutch"}
KEEP = 40000
# Pieces of English contractions ("didn" + "t"): not words of their own.
FRAGMENTS = {"isn", "aren", "wasn", "weren", "doesn", "didn", "hasn", "hadn",
             "wouldn", "couldn", "shouldn", "mustn", "ain", "ll", "ve", "re"}
OUT = Path(__file__).resolve().parent.parent / "web"


def build(lang, name):
    raw = urllib.request.urlopen(SRC.format(lang), timeout=60).read().decode("utf-8")
    words, seen = [], set()
    for line in raw.splitlines():
        w = line.split(" ")[0]
        if re.fullmatch(r"[a-z]{2,}", w) and w not in seen and not (lang == "en" and w in FRAGMENTS):
            seen.add(w)
            words.append(w)
        if len(words) == KEEP:
            break
    head = [
        f"# Steam Remote autocorrect: the {len(words)} most common {name} words, most common first.",
        "# From FrequencyWords by Hermit Dave (https://github.com/hermitdave/FrequencyWords),",
        "# built from OpenSubtitles 2018 (https://opus.nlpl.eu/OpenSubtitles2018.php).",
        "# This list is licensed CC BY-SA 4.0: https://creativecommons.org/licenses/by-sa/4.0/",
    ]
    (OUT / f"words-{lang}.txt").write_text("\n".join(head + words) + "\n", encoding="utf-8")
    print(f"words-{lang}.txt: {len(words)} words")


if __name__ == "__main__":
    for lang, name in LANGS.items():
        build(lang, name)
