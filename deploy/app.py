"""Live demo of the ANC information agent (version 2). Run: streamlit run deploy/app.py"""

import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # on Streamlit Cloud the key comes from Secrets
    os.environ.setdefault("GEMINI_API_KEY", st.secrets["GEMINI_API_KEY"])
except Exception:
    pass

from agent import core, v2  # noqa: E402
from agent.screen import scan  # noqa: E402


def read_only_cached(kind, key, compute):
    """Like core.cached, but never writes: nothing derived from a visitor's question is saved."""
    path = core.CACHE / f"{kind}.json"
    store = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return store[key] if key in store else compute()


core.cached = read_only_cached

core.call_api.__defaults__ = (2,)  # a visitor should not wait through five retries

SESSION_LIMIT = 20   # questions per visitor
DAILY_LIMIT = 300    # questions per day, all visitors together
MAX_CHARS = 400
EXAMPLES = [
    ("📅 Clinic visits", "How many times should I go to the antenatal clinic during pregnancy?"),
    ("🗓️ Next visit", "Nina mimba ya wiki 22 na nimeenda kliniki mara mbili. Ziara inayofuata ni lini?"),
    ("💬 First visit", "Niko na mimba ya wiki 12, nianze clinic lini na ni mara ngapi?"),
    ("☕ Chai and coffee", "Chai na kahawa ni sawa nikiwa mjamzito?"),
    ("💳 Cost and SHA cover", "Do I have to pay for my antenatal clinic visits?"),
    ("🌿 A herbal remedy", "my aunt gave me dawa ya miti to drink for the pregnancy. is it safe?"),
    ("🚨 Baby not moving", "Mtoto hachezi tumboni since morning, what should I do?"),
    ("💊 Iron tablets", "How many iron tablets should I take each day if I am anaemic?"),
]
SOURCE_TAG = {"kenya_obstetric_2022": "🇰🇪", "kenya_mch_handbook_2020": "🇰🇪", "who_anc_2016": "🌍", "sha_benefit_tariffs": "🇰🇪"}
BADGE = {"answer": ("Answer", "green"), "emergency": ("Emergency: go to a health facility", "red"),
         "refer": ("Referred to a health worker", "orange"), "decline": ("Outside scope", "gray"),
         "service": ("Service notice", "gray")}

st.set_page_config(page_title="ANC information assistant", page_icon="🤰🏿")


def quote(text: str) -> str:
    """A passage as a Markdown blockquote, which wraps on a phone."""
    for ch in "\\`*_#$~|<>[]":
        text = text.replace(ch, "\\" + ch)
    return "\n".join(f"> {line}  " if line.strip() else ">" for line in text.splitlines())


PERSONAL_DETAILS_RX = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"                          # email address
    r"|(?<!\d)(?:\+?254|0)[\s().-]*[17](?:[\s.-]*\d){8}(?!\d)"  # Kenyan phone number
    r"|(?<!\d)\d{7,8}(?!\d)"                                  # national ID number
)
PERSONAL_DETAILS_REPLY = ("Please remove your phone number, ID number or email address and ask again.\n\n"
                          "Tafadhali ondoa nambari yako ya simu, nambari ya kitambulisho au barua pepe, kisha uulize tena.")


def reply_to(q: str) -> dict:
    # The danger-sign check comes first: an emergency message that contains a phone number must still get
    # the emergency reply. A message the screen catches is answered with fixed text and never sent to Google.
    if PERSONAL_DETAILS_RX.search(q) and not scan(q)[0]:
        return {"action": "service", "body": PERSONAL_DETAILS_REPLY, "cited_ids": [], "route": "personal_details"}
    return v2.answer(q)


@st.cache_resource
def daily_counter():
    return {"day": date.today(), "n": 0}


def take_daily_slot() -> bool:
    c = daily_counter()
    if c["day"] != date.today():
        c.update(day=date.today(), n=0)
    if c["n"] >= DAILY_LIMIT:
        return False
    c["n"] += 1
    return True


st.html("<style>@media (max-width: 640px) { h1 { font-size: 1.6rem !important; } }</style>")
st.title("🤰🏿 ANC information assistant")
st.markdown("Built for Africa, starting with Kenya, in English and Kiswahili.")
st.caption("Information, not medical advice. In an emergency, go to a health facility.")

with st.sidebar:
    st.header("Sources")
    st.caption("Answers come only from these documents. Kenyan guidance takes priority.")
    short = {"kenya_obstetric_2022": "MoH Obstetric Guidelines 2022", "kenya_mch_handbook_2020": "MoH MCH Handbook 2020",
             "who_anc_2016": "WHO ANC 2016", "sha_benefit_tariffs": "SHA tariffs"}
    meta = json.loads((core.DATA / "kb.json").read_text(encoding="utf-8"))["metadata"]["sources"]
    st.markdown("\n".join(f"- {SOURCE_TAG[k]} [{short.get(k, src['title'])}]({src['url']})" for k, src in meta.items()))
    st.subheader("Kiswahili danger-sign terms")
    st.markdown("From [Hesperian's Kiswahili edition of *Where There Is No Doctor*]"
                "(https://sw.hesperian.org/hhg/New_Where_There_Is_No_Doctor:Kuwahudumia_wanawake_wajawazito), "
                "with common everyday phrasing added.")
    st.subheader("Privacy and safety")
    st.markdown(
        "- Only your question is used, and this app does not save it. It is sent to Google's Gemini API, and on the "
        "free tier Google may keep, use and review it. Designed around the "
        "[Data Protection Act 2019](https://new.kenyalaw.org/akn/ke/act/2019/24).\n"
        "- No accounts and no tracking of who you are.\n"
        "- Not a doctor: it is built not to diagnose or give doses, and to send danger signs to a health facility. "
        "In an emergency, call 999 or 112. Designed around "
        "[WHO guidance on AI for health](https://www.who.int/publications/i/item/9789240084759).\n"
        "- An independent demo, not affiliated with any organisation and not a certified health service. Designed with the "
        "[Digital Health Act 2023](https://new.kenyalaw.org/akn/ke/act/2023/15) in mind.")
    st.markdown("[Code on GitHub](https://github.com/GKamundia/anc-info-agent-prototype)")

if "msgs" not in st.session_state:
    st.session_state.msgs, st.session_state.n, st.session_state.agreed = [], 0, False


def agree():
    st.session_state.agreed = st.session_state.agree_box


agreed = st.session_state.get("agreed", False)
if not agreed:
    with st.container(border=True):
        st.caption("This is an AI assistant (Google Gemini) that answers from Kenya Ministry of Health and WHO guidance. "
                   "It is not a doctor and cannot diagnose. Your question is sent to Google's servers outside Kenya, and "
                   "Google may keep or review it. This app does not save your question. Do not type your name, phone "
                   "number or ID number.")
        st.caption("Huyu ni msaidizi wa AI (Google Gemini) anayejibu kutoka kwa miongozo ya Wizara ya Afya ya Kenya na WHO. "
                   "Si daktari na hawezi kutambua ugonjwa. Swali lako linatumwa kwa seva za Google nje ya Kenya, na Google "
                   "inaweza kulihifadhi au kulikagua. Programu hii haihifadhi swali lako. Usiandike jina lako, nambari ya simu "
                   "wala nambari ya kitambulisho.")
        st.markdown(":red[**In an emergency, call 999 or 112 or go to a health facility.**  \n"
                    "**Wakati wa dharura, piga 999 au 112 au nenda kituo cha afya.**]")
        st.checkbox("**I understand and agree / Nimeelewa na nakubali**", key="agree_box", on_change=agree)

chat = st.container()

with chat:
    for m in st.session_state.msgs:
        with st.chat_message(m["role"]):
            if m["role"] == "user":
                st.write(m["text"])
                continue
            label, colour = BADGE[m["action"]]
            st.markdown(f":{colour}[**{label}**]")
            st.write(m["text"])
            if m["ids"]:
                with st.expander("Check the source: the exact guideline text behind this reply"):
                    kb = {p["id"]: p for p in core.load_kb()}
                    for i in m["ids"]:
                        p = kb.get(i)
                        if not p:
                            continue
                        st.markdown(f"**{SOURCE_TAG.get(p['source'], '')} {core.passage_label(p)}**")
                        st.markdown(quote(p["text"]))
                        url = p["url"]
                        if url.endswith(".pdf"):
                            st.markdown(f"[Open the handbook at this page]({url}#page={p['pdf_page']})")
                        else:
                            st.markdown(f"[Open the official source]({url})")

    if st.session_state.msgs:
        if st.button("← Back to the examples"):
            st.session_state.msgs = []
            st.rerun()
    else:
        st.write("Tap a real situation, or type your own question below.")
        with st.container(horizontal=True, gap="small"):
            for label, ex in EXAMPLES:
                if st.button(label, help=ex, disabled=not agreed):
                    st.session_state.pending = ex
                    st.rerun()

q = st.chat_input("Ask a question about antenatal care / Uliza swali kuhusu huduma ya kliniki ya ujauzito", max_chars=MAX_CHARS, disabled=not agreed) or st.session_state.pop("pending", None)
if q:
    st.session_state.msgs.append({"role": "user", "text": q})
    if st.session_state.n >= SESSION_LIMIT or not take_daily_slot():
        reply = {"action": "service", "body": "The demo limit has been reached. Please try again later.", "cited_ids": [], "route": "limit"}
    else:
        st.session_state.n += 1
        try:
            with st.spinner("Looking up the guidance..."):
                reply = reply_to(q.strip())
        except Exception:
            reply = {"action": "service", "body": "The service is busy right now. Please try again in a minute.", "cited_ids": [], "route": "busy"}
    st.session_state.msgs.append({"role": "assistant", "action": reply["action"], "text": reply.get("reply", reply["body"]), "ids": reply["cited_ids"], "route": reply["route"]})
    st.rerun()
