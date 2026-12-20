"""The autocorrect word lists shipped with the app."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import steam_remote as sr  # noqa: E402


def words(lang):
    lines = (ROOT / "web" / f"words-{lang}.txt").read_text(encoding="utf-8").splitlines()
    head = [l for l in lines if l.startswith("#")]
    return head, [l for l in lines if l and not l.startswith("#")]


@pytest.mark.parametrize("lang,common", [("en", ["you", "the"]), ("nl", ["ik", "het"])])
def test_word_list_is_clean_and_most_common_first(lang, common):
    head, ws = words(lang)
    assert any("CC BY-SA 4.0" in l for l in head) and any("FrequencyWords" in l for l in head)
    assert 20000 <= len(ws) <= 40000
    assert len(set(ws)) == len(ws)
    assert all(re.fullmatch(r"[a-z]{2,}", w) for w in ws)   # only what the keyboard can type
    for w in common:
        assert ws.index(w) < 10


def test_word_lists_are_served_and_part_of_the_version():
    for lang in ("en", "nl"):
        assert sr.STATIC[f"/words-{lang}.txt"][0] == f"words-{lang}.txt"
