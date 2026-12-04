"""
AI Tool #2 - Donor Eligibility & Health Screener.

* assess(): deterministic rule engine. This is ALWAYS the source of the verdict,
  so the result is reproducible and never depends on an LLM.
* chat(): conversational assistant. Uses Gemini (GEMINI_API_KEY) or Groq
  (GROQ_API_KEY) when configured; the rule-engine result is passed in as context.
  Without a key, or on any API error, a built-in deterministic FAQ answers instead.

Rules follow common blood-bank donor-selection guidance (WHO / Bangladesh
Safe Blood Transfusion programme). This is a pre-screening aid, not a medical
diagnosis; staff at the blood bank make the final decision.
"""
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

import requests

from app.services.blood import COMPATIBLE_DONORS, COOLDOWN_DAYS, as_utc

logger = logging.getLogger("app.screener")

DISCLAIMER = ("This is an automated pre-screening, not a medical diagnosis. "
              "The blood bank's medical officer makes the final decision.")

PERMANENT_CONDITIONS = {
    "hiv_hepatitis": "HIV, hepatitis B or hepatitis C (permanent deferral to protect recipients)",
    "cancer": "History of cancer (most blood services defer permanently)",
    "heart_disease": "Heart disease (donation can strain the heart)",
    "bleeding_disorder": "Bleeding/clotting disorder",
    "diabetes_insulin": "Diabetes treated with insulin",
    "epilepsy": "Epilepsy / seizures (risk of fainting-related seizure)",
}


def _today() -> date:
    return datetime.now(timezone.utc).date()


def assess(a: dict) -> dict:
    """a: answers dict (see ScreeningAnswers schema). Returns verdict + per-rule checks."""
    checks = []
    defer_until: List[date] = []
    permanent = False
    today = _today()

    def add(factor, status, message, days=None):
        checks.append({"factor": factor, "status": status, "message": message})
        if status == "defer" and days:
            defer_until.append(today + timedelta(days=days))

    age = a.get("age")
    if age is not None:
        if age < 18:
            add("age", "fail", f"Age {age}: donors must be at least 18 years old.")
            permanent = True
        elif age > 60:
            add("age", "fail", f"Age {age}: donors above 60 need a doctor's clearance.")
            permanent = True
        else:
            add("age", "pass", f"Age {age} is within 18-60.")

    weight = a.get("weight_kg")
    if weight is not None:
        if weight < 50:
            add("weight", "fail", f"Weight {weight:g} kg: minimum is 50 kg.")
            permanent = True
        else:
            add("weight", "pass", f"Weight {weight:g} kg meets the 50 kg minimum.")

    hb = a.get("hemoglobin")
    if hb is not None:
        minimum = 13.0 if a.get("sex") == "male" else 12.5
        if hb < minimum:
            add("hemoglobin", "defer", f"Hemoglobin {hb:g} g/dL is below {minimum:g}. Eat iron-rich food and re-test in ~30 days.", 30)
        else:
            add("hemoglobin", "pass", f"Hemoglobin {hb:g} g/dL is fine.")

    last = a.get("last_donation_date")
    if last:
        last_d = last.date() if isinstance(last, datetime) else last
        next_ok = last_d + timedelta(days=COOLDOWN_DAYS)
        if next_ok > today:
            add("cooldown", "defer", f"Last donation {last_d.isoformat()}: wait {COOLDOWN_DAYS} days between donations "
                                     f"(eligible from {next_ok.isoformat()}).", (next_ok - today).days)
        else:
            add("cooldown", "pass", f"More than {COOLDOWN_DAYS} days since last donation.")

    for cond in a.get("chronic_conditions") or []:
        if cond in PERMANENT_CONDITIONS:
            add("medical_history", "fail", PERMANENT_CONDITIONS[cond])
            permanent = True

    temporary = [
        ("feeling_unwell", "general_health", "Not feeling well today - come back when fully recovered.", 1),
        ("fever_or_infection_14d", "infection", "Fever or infection in the last 14 days - wait 14 days after recovery.", 14),
        ("on_antibiotics", "medication", "Currently on antibiotics - wait 7 days after the last dose.", 7),
        ("tattoo_or_piercing_6m", "tattoo_piercing", "Tattoo/piercing in the last 6 months - wait 6 months (infection window).", 180),
        ("surgery_6m", "surgery", "Major surgery in the last 6 months - wait 6 months.", 180),
        ("pregnant_or_breastfeeding", "pregnancy", "Pregnant or breastfeeding - wait until 6 months after delivery/weaning.", 180),
        ("malaria_or_dengue_6m", "malaria_dengue", "Malaria or dengue in the last 6 months - wait 6 months after recovery.", 180),
        ("alcohol_24h", "alcohol", "Alcohol in the last 24 hours - wait 24 hours.", 1),
        ("poor_sleep", "rest", "Less than 6 hours of sleep - rest well and donate tomorrow.", 1),
    ]
    for key, factor, msg, days in temporary:
        if a.get(key):
            add(factor, "defer", msg, days)

    if permanent:
        verdict = "not_eligible"
    elif defer_until:
        verdict = "temporarily_deferred"
    else:
        verdict = "eligible"

    summary = {
        "eligible": "You appear eligible to donate. Eat a meal, drink water, and bring a photo ID.",
        "temporarily_deferred": "You can't donate right now, but you can later - see the date below.",
        "not_eligible": "Based on your answers you should not donate. Please talk to a doctor if unsure.",
    }[verdict]

    return {
        "verdict": verdict,
        "summary": summary,
        "next_eligible_date": max(defer_until).isoformat() if verdict == "temporarily_deferred" else None,
        "checks": checks,
        "advice": [
            "Drink 500 ml of water before donating",
            "Eat a light, non-fatty meal 2-3 hours before",
            "Avoid heavy exercise for 24 hours after donating",
        ] if verdict != "not_eligible" else ["Consult a physician about your eligibility"],
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------- chat
SYSTEM_PROMPT = f"""You are "LifeLink Screener", a friendly blood-donation eligibility assistant for donors in Dhaka, Bangladesh.
Rules you must follow:
- Donors: age 18-60, weight >= 50 kg, hemoglobin >= 12.5 g/dL (women) / 13 g/dL (men), {COOLDOWN_DAYS} days between whole-blood donations.
- Temporary deferrals: fever/infection 14 days, antibiotics 7 days, tattoo/piercing/major surgery 6 months, malaria/dengue 6 months, pregnancy/breastfeeding, alcohol 24 h, poor sleep.
- Permanent deferrals: HIV/hepatitis B/C, cancer, heart disease, bleeding disorders, insulin-treated diabetes, epilepsy.
- If a RULE ENGINE RESULT is supplied, never contradict its verdict; explain it.
- You are not a doctor: never diagnose; for anything uncertain, tell them to ask the blood bank's medical officer.
- Answer in 2-5 short sentences. Reply in Bangla if the user writes in Bangla."""


def llm_provider() -> str:
    pref = os.getenv("LLM_PROVIDER", "auto").lower()
    if pref in ("gemini", "groq", "fallback"):
        return pref
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("GROQ_API_KEY"):
        return "groq"
    return "fallback"


def _call_gemini(messages, context: str) -> str:
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in messages]
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT + context}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 400},
    }
    # key in a header, not the URL, so it never appears in error messages/logs
    r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=20)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def _call_groq(messages, context: str) -> str:
    model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        json={"model": model, "temperature": 0.3, "max_tokens": 400,
              "messages": [{"role": "system", "content": SYSTEM_PROMPT + context}] + messages},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


FAQ = [
    (r"\b(age|old|years?|বয়স)\b", "Donors must be 18-60 years old. First-time donors over 60 need a doctor's clearance."),
    (r"\b(weight|kg|weigh|ওজন)\b", "You need to weigh at least 50 kg to donate a standard unit of whole blood."),
    (r"(how often|how long|again|interval|cooldown|gap|wait|next donation|কত দিন)",
     f"You can donate whole blood once every {COOLDOWN_DAYS} days. Your profile page shows a countdown to your next eligible date."),
    (r"(tattoo|piercing|ট্যাটু)", "After a tattoo or piercing, wait 6 months before donating (infection window period)."),
    (r"(hemoglobin|haemoglobin|anemi|anaemi|\bhb\b|iron)",
     "Minimum hemoglobin is 12.5 g/dL for women and 13 g/dL for men. Iron-rich food (spinach, lentils, red meat, dates) helps."),
    (r"(antibiotic|medicine|medication|tablet|ওষুধ)",
     "If you're on antibiotics, wait 7 days after the last dose. Most routine medicines (e.g. for blood pressure) are fine - tell the medical officer."),
    (r"(fever|cold|flu|covid|infection|জ্বর)", "Wait 14 days after a fever or infection has fully cleared."),
    (r"(dengue|malaria|ডেঙ্গু)", "After dengue or malaria, wait 6 months after full recovery."),
    (r"(diabet|sugar|insulin)", "Diabetes controlled by diet or tablets is usually OK; insulin-treated diabetes is a deferral."),
    (r"(pregnan|breastfeed|period|menstruat)", "Wait until 6 months after delivery or stopping breastfeeding. Donating during a period is fine if you feel well."),
    (r"(alcohol|drink|beer)", "Avoid alcohol for 24 hours before donating."),
    (r"(surgery|operation)", "After major surgery, wait 6 months."),
    (r"(hiv|hepatitis|cancer|heart)", "HIV, hepatitis B/C, cancer and heart disease are permanent deferrals, to protect you and the recipient."),
    (r"(eat|food|before|prepare|breakfast)", "Eat a light meal 2-3 hours before, drink extra water, sleep at least 6 hours, and bring a photo ID."),
    (r"(after|recover|dizzy|faint)", "After donating: rest 10-15 minutes, drink fluids, avoid heavy lifting for 24 hours. Lie down with legs raised if dizzy."),
    (r"(compatib|universal|which blood|who can (i|receive)|type)",
     "O- is the universal red-cell donor and AB+ the universal recipient. Exact matches are always preferred."),
]


def _extract_answers(text: str) -> dict:
    t = text.lower()
    a = {}
    m = re.search(r"(\d{2})\s*(?:years?|yrs?|y/o|yo)\b", t) or re.search(r"\bage\D{0,5}(\d{2})\b", t)
    if m:
        a["age"] = int(m.group(1))
    m = re.search(r"(\d{2,3}(?:\.\d)?)\s*kg", t)
    if m:
        a["weight_kg"] = float(m.group(1))
    if re.search(r"\btattoo|piercing", t) and not re.search(r"\bno tattoo", t):
        a["tattoo_or_piercing_6m"] = True
    if re.search(r"\bfever|\bflu\b|infection", t):
        a["fever_or_infection_14d"] = True
    if "antibiotic" in t:
        a["on_antibiotics"] = True
    return a


def _fallback_reply(messages, assessment: Optional[dict]) -> str:
    text = messages[-1]["content"] if messages else ""
    parts = []
    extracted = _extract_answers(text)
    if assessment:
        parts.append(f"Screening result: **{assessment['verdict'].replace('_', ' ')}**. {assessment['summary']}")
        for c in assessment["checks"]:
            if c["status"] != "pass":
                parts.append("- " + c["message"])
    elif extracted:
        res = assess(extracted)
        parts.append(f"From what you told me: **{res['verdict'].replace('_', ' ')}**.")
        parts.extend("- " + c["message"] for c in res["checks"])
        if res["verdict"] == "eligible":
            parts.append("Use the screening form for a complete check.")
    for pattern, answer in FAQ:
        if re.search(pattern, text, re.IGNORECASE) and answer not in parts:
            parts.append(answer)
        if len(parts) >= 4:
            break
    if not parts:
        parts.append("I can help check whether you can donate blood. Tell me your age and weight, when you last donated, "
                     "and whether you've had a fever, tattoo, surgery or are on medication - or fill in the screening form.")
    return "\n".join(parts)


def chat(messages: List[dict], assessment: Optional[dict] = None) -> dict:
    provider = llm_provider()
    context = ""
    if assessment:
        context = ("\n\nRULE ENGINE RESULT (authoritative): verdict=" + assessment["verdict"]
                   + "; " + "; ".join(f"{c['factor']}:{c['status']} ({c['message']})" for c in assessment["checks"]))
    error = None
    if provider in ("gemini", "groq"):
        try:
            reply = _call_gemini(messages, context) if provider == "gemini" else _call_groq(messages, context)
            return {"reply": reply, "source": provider, "disclaimer": DISCLAIMER}
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:300]
            logger.warning("LLM provider %s failed, using fallback: %s", provider, error)
    out = {"reply": _fallback_reply(messages, assessment), "source": "fallback", "disclaimer": DISCLAIMER}
    if error:
        out["llm_error"] = error
    return out
