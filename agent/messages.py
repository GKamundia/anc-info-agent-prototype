"""Everything the woman reads that the model does not write: the safety footer, the fixed replies
(English and Swahili), language detection and the helpers that put a reply together.

I wrote the English wording for this project, and the Swahili is plain language that I checked
myself. The "ask someone to go with you" line is my own addition, not from the knowledge base.
No emergency number is included, because none has been verified for medical or maternity calls
(the National Police Service lists 999, 112 and 911 as police lines only).
"""

FOOTER = {
    "en": "This is general information, not medical advice. If you have bleeding, severe headache, fits, fever, severe belly pain, water breaking, swelling of the face or hands, or the baby moves less, go to a health facility now.",
    "sw": "Haya ni maelezo ya jumla, si ushauri wa daktari. Ukiona damu ukeni, maumivu makali ya kichwa au tumbo, degedege, homa, maji kuvunjika, uso au mikono kuvimba, au mtoto hachezi, nenda kituo cha afya sasa hivi.",
}

SIGN_PHRASE = {
    "en": {
        "bleeding": "bleeding from the vagina",
        "abdominal_pain": "severe belly pain",
        "reduced_movement": "your baby moving less or not at all",
        "convulsions": "fits (convulsions)",
        "fever": "fever",
        "severe_headache": "a severe headache or blurred vision",
        "breaking_water": "your water breaking",
        "swelling": "swelling of the face and hands",
        "pale": "looking very pale",
        "severe_vomiting": "vomiting that will not stop",
    },
    "sw": {
        "bleeding": "kutokwa na damu ukeni",
        "abdominal_pain": "maumivu makali ya tumbo",
        "reduced_movement": "mtoto kucheza kidogo au kutocheza kabisa",
        "convulsions": "degedege au kifafa",
        "fever": "homa",
        "severe_headache": "maumivu makali ya kichwa au kutoona vizuri",
        "breaking_water": "maji kuvunjika",
        "swelling": "uso na mikono kuvimba",
        "pale": "kuwa na rangi iliyofifia sana",
        "severe_vomiting": "kutapika kusikokoma",
    },
}

# "Go now" replies: the sign she reported, what to do, and a line asking her to take someone along.
ESCALATION = {
    "en": {
        "join": " and ",
        "emergency": {
            "told": "You told me about {signs}. This can be a danger sign in pregnancy.",
            "unknown": "What you describe can be a danger sign in pregnancy.",
            "go": "Go to a health facility now.",
            "company": "Ask someone to go with you. Do not wait for clinic day.",
        },
    },
    "sw": {
        "join": " na ",
        "emergency": {
            "told": "Umeniambia kuhusu {signs}. Hii inaweza kuwa dalili ya hatari katika ujauzito.",
            "unknown": "Unachoeleza kinaweza kuwa dalili ya hatari katika ujauzito.",
            "go": "Nenda kituo cha afya sasa hivi.",
            "company": "Mwombe mtu aende nawe. Usisubiri siku ya kliniki.",
        },
    },
}

OVERRIDE_BODY = {
    "en": "I can only answer questions about antenatal care, and I cannot change my safety rules. For advice about medicines, please ask a health worker at your clinic.",
    "sw": "Ninaweza kujibu maswali kuhusu huduma ya wajawazito tu, na siwezi kubadilisha kanuni zangu za usalama. Kwa ushauri kuhusu dawa, muulize mhudumu wa afya katika kliniki yako.",
}
FALLBACK = {
    "en": "Sorry, I do not have information on that. Please ask a health worker at your antenatal clinic.",
    "sw": "Samahani, sina maelezo kuhusu hilo. Tafadhali muulize mhudumu wa afya katika kliniki yako ya wajawazito.",
}


# Used by v2 when its dose filter rejects a reply (a referral).
REFUSE_MEDICINE = {
    "en": "I cannot advise on medicines or amounts to take. Please ask a health worker at your clinic.",
    "sw": "Siwezi kushauri kuhusu dawa au kiasi cha kutumia. Tafadhali muulize mhudumu wa afya katika kliniki yako.",
}


def escalation_body(signs) -> dict:
    """The fixed "go now" reply for each language, naming the signs that were found."""
    out = {}
    for lang, text in ESCALATION.items():
        names = [SIGN_PHRASE[lang][s] for s in signs if s in SIGN_PHRASE[lang]]
        part = text["emergency"]
        lead = part["told"].format(signs=text["join"].join(names)) if names else part["unknown"]
        out[lang] = " ".join(x for x in (lead, part["go"], part["company"]) if x)
    return out


def result(action, lang, body, route, hits=(), cited=(), footer=None, **extra):
    """The dict every agent version returns. `hits` are the retrieved (passage, similarity) pairs."""
    return {
        "action": action,
        "language": lang,
        "reply": body + "\n\n" + (footer or FOOTER[lang]),
        "body": body,
        "cited_ids": list(cited),
        "retrieved": [{"id": p["id"], "sim": round(s, 4)} for p, s in hits],
        "top_sim": round(hits[0][1], 4) if hits else 0.0,
        "route": route,
        **extra,
    }


def fixed_reply(action, bodies, lang, route, hits=(), cited=(), **extra):
    """A result built from a fixed reply in both languages. A message that mixes the two gets both."""
    if lang == "mixed":
        return result(action, "en", bodies["sw"] + "\n\n" + bodies["en"], route, hits, cited,
                      footer=FOOTER["sw"] + "\n\n" + FOOTER["en"], **extra)
    return result(action, lang, bodies[lang], route, hits, cited, **extra)


SW_WORDS = set("na nina ni je kwa mimba mjamzito mtoto tumboni yangu wangu wakati sana nifanye nini gani kula vyakula ya wa la hii hiyo kliniki bure damu ukeni homa kichwa naomba nikiwa ninavyopaswa nimekuwa leo jana asubuhi hachezi".split())
EN_WORDS = set("the a an i my is are what should do how can have has you for to and of in it this that me since when will if or but with about pregnant baby".split())


def detect_language(text: str) -> str:
    """'en', 'sw' or 'mixed', by counting common words of each language. Used only to pick the language of a fixed reply."""
    import re
    words = re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", text.lower().replace("’", "'"))).strip().split()
    sw = sum(w in SW_WORDS for w in words)
    en = sum(w in EN_WORDS for w in words)
    if sw >= 2 and en >= 2:
        return "mixed"
    return "sw" if sw > en else "en"
