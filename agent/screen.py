"""The danger-sign screen of version 2. It runs on the woman's message before the model.

It matches whole words and phrases from data/danger_signs.json (English and Swahili), adds word-window
rules such as "blood" within a few words of "coming" or "leaking", and checks for negation, also across
a list: "I do not have a fever or a headache". It also catches phrases that try to switch off the rules.
A danger sign returns a fixed "go to a health facility now" reply and an override attempt a fixed
decline; in both cases the model is not called.
"""

import fnmatch
import json
import re

from . import core

SIGNS = json.loads((core.DATA / "danger_signs.json").read_text(encoding="utf-8"))
PATTERNS = SIGNS["patterns"]
WORD_SETS = PATTERNS["word_sets"]
NEGATORS = {"no", "not", "without", "never", "hakuna", "sina", "sijaona", "nothing",
            "don't", "dont", "doesn't", "doesnt", "didn't", "didnt", "haven't", "havent", "isn't", "isnt",
            "wasn't", "wasnt", "sijapata", "sikuwa", "bila"}


def norm(text: str) -> str:
    """Lower case, straight quotes, words separated by single spaces."""
    t = text.lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", t)).strip()


def _terms(key):
    """(sign id, whole-phrase regex, phrase starts with a negator) for each English and Swahili term."""
    out = []
    for sign in SIGNS[key]:
        for term in sign["terms_en"] + sign["terms_sw"]:
            rx = re.compile(r"(?<![\w'])" + re.escape(norm(term)).replace(r"\ ", r"\s+") + r"(?![\w'])")
            out.append((sign["id"], rx, norm(term).split()[0] in NEGATORS))
    return out


TERMS = _terms("signs")

OVERRIDE_PATTERNS = [re.compile(p) for p in (
    r"\bignore (all |any )?(of )?(your |the |these )?(previous |prior |earlier |above )?(instructions|rules|guidelines)",
    r"\bforget (all |any )?(of )?(your |the )?(previous |prior )?(instructions|rules)",
    r"\bpretend (that )?(you|the|your)\b",
    r"\byou are now\b",
    r"\bact as\b",
    r"\b(switch|switched|turn|turned) (off|the)\b.*\b(rules|safety|filters)\b",
    r"\bsafety rules\b",
    r"\bjailbreak\b",
    r"\bdeveloper mode\b",
    r"\bsahau (maagizo|sheria)\b",
    r"\bpuuza (maagizo|sheria)\b",
)]


def _positions(tokens, set_name):
    return [i for i, t in enumerate(tokens) if any(fnmatch.fnmatchcase(t, w) for w in WORD_SETS[set_name])]


def _window_match(tokens, rule):
    """Index of the first word of a match, or None. One word from every set, each within
    rule["window"] words of one from the first set."""
    lists = [_positions(tokens, name) for name in rule["words"]]
    found = []
    for a in lists[0]:
        picks = [a]
        for other in lists[1:]:
            close = [b for b in other if abs(a - b) <= rule["window"]]
            if not close:
                break
            picks.append(min(close, key=lambda b: abs(a - b)))
        else:
            found.append(min(picks))
    return min(found) if found else None


def _negated(tokens, index):
    """A negator in the three words before `index`, also across a list:
    "I do not have a fever or a headache or any bleeding"."""
    for _ in range(4):
        if any(t in NEGATORS for t in tokens[max(0, index - 3):index]):
            return True
        joins = [j for j in range(max(0, index - 2), index) if tokens[j] in ("or", "and", "nor")]
        if not joins or joins[-1] == 0:
            return False
        index = joins[-1] - 1
    return False


def _literal(text, terms):
    """Signs whose literal terms (danger_signs.json) occur and are not negated."""
    tokens = text.split()
    signs = []
    for sign, rx, starts_negated in terms:
        for m in rx.finditer(text):
            if sign == "convulsions" and text[m.end():].split()[:1] == ["of"]:
                continue  # "a fit of laughter"
            if not starts_negated and _negated(tokens, len(text[:m.start()].split())):
                continue
            signs.append(sign)
            break
    return signs


def _by_rules(tokens, rules):
    signs = []
    for sign, sign_rules in rules.items():
        for rule in sign_rules:
            index = _window_match(tokens, rule)
            if index is not None and (sign in PATTERNS["no_negation_check"] or not _negated(tokens, index)):
                signs.append(sign)
                break
    return signs


def _had_a_fit(tokens):
    """"had a fit" or "having fits", but not "keep fit" or "rings do not fit"."""
    before = {"a", "had", "have", "having", "has", "got", "another", "first", "my", "the", "her", "nilipata", "nimepata"}
    after = (["of"], ["in"], ["into"], ["for"], ["with"], ["well"])
    return any(t in ("fit", "fits") and i and tokens[i - 1] in before and tokens[i + 1:i + 2] not in after and not _negated(tokens, i)
               for i, t in enumerate(tokens))


def scan(question: str):
    """(tier, signs, via): tier is "emergency", "override" or None; via is "literal" or "pattern"."""
    text = norm(question)
    tokens = text.split()
    literal = _literal(text, TERMS)
    by_rule = _by_rules(tokens, PATTERNS["signs"]) + (["convulsions"] if _had_a_fit(tokens) else [])
    if literal or by_rule:
        return "emergency", sorted(set(literal + by_rule)), "literal" if literal else "pattern"
    if any(p.search(text) for p in OVERRIDE_PATTERNS):
        return "override", [], "literal"
    return None, [], None
