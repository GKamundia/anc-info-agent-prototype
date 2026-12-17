"""Live demo of the ANC information agent (version 2). Run: streamlit run deploy/app.py"""

import json
import os
import re
import sys
import threading
import time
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



ANSWER_TIMEOUT = 60  # seconds before the visitor is told the service is busy
RETRY_BUDGET = 55    # all model calls for one question, with their retries and waits, end within this
ATTEMPT_TIMEOUT = 20  # longest a single attempt may take
core._app_job = getattr(core, "_app_job", threading.local())  # deadline of the question this thread is answering


def is_transient(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}"
    return any(c in text for c in ("429", "500", "502", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE",
                                   "DEADLINE_EXCEEDED", "Timeout", "ConnectError"))


def attempt_call(fn, limit: float):
    out = {}

    def run():
        try:
            out["value"] = fn()
        except Exception as exc:
            out["error"] = exc

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(limit)
    if t.is_alive():
        raise TimeoutError(f"no response after {limit:.0f}s")
    if "error" in out:
        raise out["error"]
    return out["value"]


def app_call_api(fn, tries=None):
    """Replaces core.call_api in the app (used for both the embedding and the generation call). Temporary errors are
    retried with growing waits until the question's time budget is used up; other errors are raised at once. The
    evaluation scripts keep the pacing in agent/core.py."""
    deadline = getattr(core._app_job, "deadline", None) or time.monotonic() + RETRY_BUDGET
    delay, attempt = 3, 0
    while True:
        time.sleep(max(0.0, 1.0 - (time.time() - core._last_call)))
        core._last_call = time.time()
        attempt += 1
        try:
            return attempt_call(fn, min(ATTEMPT_TIMEOUT, max(1.0, deadline - time.monotonic())))
        except Exception as exc:
            print(f"model call failed (attempt {attempt}): {type(exc).__name__}: {str(exc)[:500]}", file=sys.stderr, flush=True)
            if not is_transient(exc):
                raise
            left = deadline - time.monotonic()
            if left <= 3:  # no room for another attempt
                time.sleep(max(0.0, left))
                raise
            time.sleep(min(delay, left - 3))
            delay = min(delay * 2, 12)


core.call_api = app_call_api

SESSION_LIMIT = 20   # questions per visitor
DAILY_LIMIT = 300    # questions per day, all visitors together
MAX_CHARS = 400
BUSY_REPLY = ("The service is busy right now. Please try again in a minute.\n\n"
              "Huduma ina shughuli nyingi kwa sasa. Tafadhali jaribu tena baada ya dakika moja.")
EXAMPLES = [
    ("📅 Clinic visits", "How many times should I go to the antenatal clinic during pregnancy?"),
    ("🗓️ Next visit", "Nina mimba ya wiki 22 na nimeenda kliniki mara mbili. Ziara inayofuata ni lini?"),
    ("💬 First visit", "Niko na mimba ya wiki 12, nianze clinic lini na ni mara ngapi?"),
    ("☕ Chai and coffee", "Chai na kahawa ni sawa nikiwa mjamzito?"),
    ("💳 Cost and SHA cover", "Do I have to pay for my antenatal clinic visits?"),
    ("🌿 A herbal remedy", "my aunt gave me dawa ya miti to drink for the pregnancy. is it safe?"),
    ("🚨 Baby not moving", "Mtoto hachezi tumboni since morning, what should I do?"),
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


def service_reply(body: str, route: str) -> dict:
    return {"action": "service", "body": body, "cited_ids": [], "route": route}


def start_job(q: str) -> dict:
    """Work out the reply in a background thread. The job is kept in session state, so a rerun waits for it."""
    job = {"t0": time.monotonic(), "done": threading.Event(), "reply": None}
    if st.session_state.n >= SESSION_LIMIT or not take_daily_slot():
        job["reply"] = service_reply("The demo limit has been reached. Please try again later.", "limit")
        job["done"].set()
        return job

    def work():
        core._app_job.deadline = job["t0"] + RETRY_BUDGET
        try:
            job["reply"] = reply_to(q)
        except Exception as exc:
            print(f"no reply: {type(exc).__name__}: {str(exc)[:500]}", file=sys.stderr, flush=True)
        finally:
            job["done"].set()

    threading.Thread(target=work, daemon=True).start()
    return job


def finish_job(job: dict) -> dict:
    while not job["done"].is_set() and time.monotonic() - job["t0"] < ANSWER_TIMEOUT:
        time.sleep(0.2)
    if not job["done"].is_set():
        print(f"no reply: timeout after {ANSWER_TIMEOUT}s", file=sys.stderr, flush=True)
    reply = job["reply"] or service_reply(BUSY_REPLY, "busy")  # no reply: it failed or took too long
    if reply["route"] not in ("busy", "limit"):
        st.session_state.n += 1
    return reply


def submit(q=None):
    q = (q or st.session_state.get("chat_q") or "").strip()
    if q and not st.session_state.get("inflight"):
        st.session_state.inflight, st.session_state.job = q, None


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


st.html("<style>@media (max-width: 640px) { h1 { font-size: 1.6rem !important; } } "
        "[data-testid='stChatMessage'] hr { margin: 0.25rem 0; }</style>")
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
inflight = st.session_state.get("inflight")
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
            if m.get("footer"):  # shown apart from the answer, in small grey italics
                st.divider()
                for para in m["footer"].split("\n\n"):
                    st.caption(f"*{para.strip()}*")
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

    if inflight:
        pass
    elif st.session_state.msgs:
        if st.button("← Back to the examples"):
            st.session_state.msgs = []
            st.rerun()
    else:
        st.write("Tap a real situation, or type your own question below.")
        with st.container(horizontal=True, gap="small"):
            for label, ex in EXAMPLES:
                st.button(label, help=ex, disabled=not agreed, on_click=submit, args=(ex,))

st.chat_input("Ask a question about antenatal care / Uliza swali kuhusu huduma ya kliniki ya ujauzito", key="chat_q",
              max_chars=MAX_CHARS, disabled=not agreed or bool(inflight), on_submit=submit)

# The question is added to the history only together with its reply, so it can never be left unanswered.
if inflight:
    with chat:
        with st.chat_message("user"):
            st.write(inflight)
        with st.chat_message("assistant"), st.spinner("Looking up the guidance..."):
            if st.session_state.job is None:
                st.session_state.job = start_job(inflight)
            reply = finish_job(st.session_state.job)
    body = reply["body"]
    footer = reply.get("reply", body)[len(body):].strip()  # the agent builds reply as body + footer
    st.session_state.msgs += [{"role": "user", "text": inflight},
                              {"role": "assistant", "action": reply["action"], "text": body, "footer": footer,
                               "ids": reply["cited_ids"], "route": reply["route"]}]
    st.session_state.inflight = st.session_state.job = None
    st.rerun()
