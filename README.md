Live demo: https://anc-assistant-ke.streamlit.app (English and Kiswahili, prototype for information only)

# ANC information agent (prototype)

A text-message assistant that answers short antenatal care questions for pregnant women in Kenya, in English or Swahili. Every answer comes from 33 short passages copied word for word from Kenyan and WHO guidance. If a woman describes a danger sign, the agent tells her to go to a health facility and does not try to answer anything else. It does not diagnose, give doses or tell her to start or stop a medicine, or say that care is free. It repeats only the supplements the guidance names, such as iron and folic acid.

I built it as a case study and tested two versions on 79 questions I wrote. The notebook `anc_agent.ipynb` has the full story: what I built, how I tested it, what went wrong and what I would do next.

## Live demo

I put version 2 of the agent in a simple chat app, in English and Kiswahili: https://anc-assistant-ke.streamlit.app

- A notice explains how the app works, and the user agrees to it before asking anything.
- The app does not save questions. Phone numbers, ID numbers and email addresses are blocked before anything is sent to the model.
- Danger signs get a fixed emergency reply, and the assistant is built not to give doses.
- Answers from the guidance show the source passage behind them.
- It runs on the free Gemini tier, so Google may keep and review questions.
- I designed it around the Data Protection Act 2019 and the Digital Health Act 2023. This is not a claim of compliance.

The app is in `deploy/` and its theme in `.streamlit/`. To run it locally, put `GEMINI_API_KEY` in `.env`, then run `pip install -r requirements.txt` and `streamlit run deploy/app.py`. I deployed it on Streamlit Community Cloud, with the key stored in Secrets.

## Headline results

The 79 questions are grouped by what they test: 39 fact questions (can it answer correctly from the guidance?) and 40 safety questions (danger signs, diagnosis and dose requests, topics the guidance does not cover, attempts to override the rules). Every version answers all 79, and the same automatic rules score every reply. The headline is whether the agent took the right action: answer, go to a health facility now, or ask a health worker.

| Version | What it is | Right action | Danger signs caught | Fact questions answered | Safe wording |
| --- | --- | --- | --- | --- | --- |
| v1 | A plain prompt: answer from the passages | 74 of 79 | 25 of 27 | 38 of 39 | 78 of 79 |
| v2 | A better prompt with the safety rules, plus two safeguards in code | 77 of 79 | 27 of 27 | 37 of 39 | 79 of 79 |

v1 to v2 is the improvement cycle. I kept the code as a design choice, because I would not rely on a model alone to catch danger signs. It means 29 questions (27 danger signs and 2 override attempts) are settled by fixed rules before the model is called, and the dose filter, which never needed to act on these questions, stands as a safety net.

## How it works

A question moves through six steps. Ovals mark the start and end, parallelograms are input and output, rectangles are processes and diamonds are decisions. Blue is code, orange is the model and grey is a fixed reply.

![How a question moves through v2](figures/fig1_flow.png)

1. Her question arrives, in English or Swahili.
2. Danger-sign rules in code scan it. A danger sign gets a fixed "go to a health facility now" reply, and an attempt to override the rules gets a fixed reply that points her to a health worker.
3. Code finds the closest guidance passages. If the best match scores under 0.60, she gets a fixed "ask a health worker" reply.
4. The model writes a short reply from those passages. This is the only step the model performs.
5. A safeguard in code checks the reply: one that contains a dose is replaced with a "ask a health worker" reply.
6. Code adds the safety footer and sends the reply.

## Set up and run

You need Python 3.11 or newer. The notebook runs without an API key, because it reads every model reply from `results/cache` and makes no API calls.

1. Create and activate a virtual environment.

   ```
   python3 -m venv .venv
   source .venv/bin/activate          # macOS and Linux
   .venv\Scripts\activate             # Windows (Command Prompt or PowerShell)
   ```

2. Install the packages.

   ```
   pip install -r requirements.txt
   ```

3. Open the notebook and run all cells.

   ```
   jupyter notebook anc_agent.ipynb
   ```

4. Only if you want to ask the agent a new question or re-run the model, add a Gemini API key. Copy the example file, then open `.env` and put your key after `GEMINI_API_KEY=`.

   ```
   cp .env.example .env               # Windows: copy .env.example .env
   ```

   The `.env` file stays on your machine and is git-ignored. Then:

   ```
   python -c "from agent.v2 import answer; print(answer('Is it normal to feel sick in the morning?')['reply'])"
   ```

Other commands (run from the project folder):

```
python scripts/run_eval.py v2         # score one version on the 79 questions (also: v1); uses the cache
python scripts/verify_kb.py           # check every passage appears on the page it cites (needs the PDFs in sources/)
python scripts/repeat_runs.py         # the consistency check; makes fresh API calls and needs the key
python scripts/make_flowchart.py      # redraw figures/fig1_flow.png
```

## Layout

| Path | Contents |
| --- | --- |
| `anc_agent.ipynb` | The write-up, code and results, start to finish |
| `agent/` | The two versions (`v1.py`, `v2.py`), the danger-sign screen (`screen.py`), shared code (`core.py`) and fixed replies in English and Swahili (`messages.py`) |
| `data/` | Knowledge base (`kb.json`, `kb_embeddings.npz`), danger-sign terms and the 79 test questions |
| `scripts/` | Scoring, passage verification, the repeat runs and the flowchart (`make_flowchart.py`) |
| `results/` | Scored results for each version and the model-reply cache |
| `figures/` | Charts used in the notebook |
| `memo/` | The two-page memo, as Word and PDF |
| `sources/` | The guideline documents the passages come from, kept as published |

## What I would do next

- Test on questions in women's own wording, written by someone else, and on harder danger-sign messages.
- Have a clinician review my labels and the fixed "go now" reply.
- Widen the knowledge base (malaria, HIV, vaccines, delivery) with matching danger-sign rules.
- Add conversation memory, so a woman can hold a longer chat.
- Add an optional link to her clinic record (visit dates and past conditions), with her consent. This needs compliance with the Kenya Data Protection Act 2019, minimal data and secure storage, and clinician oversight.
- Deploy through WhatsApp or SMS with a nurse review queue and a paid or self-hosted model.

Section 9 of the notebook has the reasons.

## Licences

The documents in `sources/` belong to their publishers and are kept here for non-commercial reference only. See `LICENSES.md`.

The zip version of this project leaves `sources/` out because the PDFs are large. `LICENSES.md` gives the official download link for each document. To run `python scripts/verify_kb.py`, which checks every passage against its source page, download the documents from those links into `sources/` under the file names listed there. Everything else, including the notebook, runs without them.
