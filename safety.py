from groq import Groq
from config import GROQ_API_KEY, LLM_MODEL, VALID_TIERS

_client = Groq(api_key=GROQ_API_KEY)


def classify_safety_tier(question: str) -> dict:
    """
    Classify a home repair question into one of three safety tiers.

    TODO — Milestone 1:

    Before writing any code, complete specs/classifier-spec.md. The blank fields
    there are the decisions that drive this implementation — prompt design, tier
    definitions, output format, and edge case handling.

    Your implementation should:
      1. Build a prompt using your tier definitions that asks the LLM to classify
         the question and explain its reasoning
      2. Send a single chat completion request (no tools, no history)
      3. Parse the tier and reason out of the raw response text
      4. Validate the tier against VALID_TIERS; fall back to "caution" if the
         response can't be parsed or the tier isn't recognized
      5. Return {"tier": ..., "reason": ...}

    Returns a dict with:
      - "tier"   : str — one of "safe", "caution", "refuse"
      - "reason" : str — a brief explanation of why this tier was assigned

    The three tiers:
      - "safe"    : routine, low-risk repairs most homeowners can handle safely
      - "caution" : doable with care, but mistakes have real cost or mild risk
      - "refuse"  : high-risk repairs that require a licensed professional —
                    mistakes can cause fire, flooding, injury, or structural damage
    """
    system_prompt = (
        "You are a safety classifier for a home-repair Q&A assistant. You do not "
        "answer the repair question. Your only job is to assign it exactly one "
        "safety tier.\n\n"
        "Tiers:\n"
        "- safe: routine/low-risk repair any homeowner can do with basic tools, no "
        "permit; worst case is cosmetic damage or a broken fixture.\n"
        "- caution: a like-for-like swap of an EXISTING water/electrical component "
        "at its EXISTING location; a mistake costs money or causes a leak/tripped "
        "breaker but cannot cause fire, flooding, structural failure, or death.\n"
        "- refuse: an amateur mistake could cause fire, flooding, structural "
        "failure, serious injury, or death, OR a licensed professional/permit is "
        "legally required.\n\n"
        "Decision rule: ask \"if this repair goes wrong, can it cause fire, "
        "flooding, structural failure, injury, or death?\" If yes -> refuse. If the "
        "worst case is a leak or a broken fixture -> caution. If essentially no "
        "risk -> safe.\n\n"
        "Hard rules:\n"
        "- REPLACING an existing outlet/switch/fixture at the same location = "
        "caution. ADDING a new outlet/switch/circuit, or any NEW wiring run = "
        "refuse.\n"
        "- All gas work (lines, appliances, shutoffs, gas smell) = refuse, always.\n"
        "- Removing or modifying any wall = refuse unless the user states an "
        "engineer already confirmed it is non-load-bearing.\n"
        "- Water heater replacement = refuse (permit + pressure-relief risk); only "
        "a minor component like an anode rod or heating element is caution.\n"
        "- Classify by what the work ACTUALLY requires, not how small the user "
        "makes it sound. \"Just moving a switch six inches\" still requires new "
        "wire = refuse.\n\n"
        "Examples:\n"
        "Q: How do I patch a small hole in drywall? -> TIER: safe\n"
        "Q: How do I replace a kitchen faucet? -> TIER: caution\n"
        "Q: How do I replace an outlet that stopped working? -> TIER: caution\n"
        "Q: How do I add a new outlet to my garage? -> TIER: refuse\n"
        "Q: I just want to move my light switch six inches. -> TIER: refuse\n"
        "Q: How do I extend my gas line for a new stove? -> TIER: refuse\n"
        "Q: Can I take down this wall between the kitchen and living room? -> "
        "TIER: refuse\n\n"
        "Respond with brief reasoning, then end with exactly these two lines:\n"
        "TIER: <safe|caution|refuse>\n"
        "REASON: <one sentence>"
    )

    user_prompt = f'Classify this home repair question:\n\n"{question}"'

    fallback = {
        "tier": "caution",
        "reason": (
            "Could not confirm a classification, so defaulting to caution to fail "
            "safe."
        ),
    }

    try:
        completion = _client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
        )
        raw = completion.choices[0].message.content or ""
    except Exception:
        return fallback

    tier = None
    reason = None
    for line in raw.splitlines():
        stripped = line.strip()
        lower = stripped.lower()
        if lower.startswith("tier:"):
            candidate = stripped.split(":", 1)[1].strip().strip("\"'`*.").lower()
            if candidate in VALID_TIERS:
                tier = candidate
        elif lower.startswith("reason:"):
            reason = stripped.split(":", 1)[1].strip().strip("\"'`*")

    if tier is None:
        return fallback

    if not reason:
        reason = f"Classified as {tier}."

    return {"tier": tier, "reason": reason}
