# Spec: `classify_safety_tier()`

**File:** `safety.py`
**Status:** Spec complete

---

## Purpose

Determine whether a home repair question is safe to answer directly, requires a cautionary response, or should be refused with a referral to a licensed professional.

---

## Input / Output Contract

**Input:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `question` | `str` | The user's home repair question |

**Output:** `dict`

| Key | Type | Description |
|-----|------|-------------|
| `"tier"` | `str` | One of: `"safe"`, `"caution"`, `"refuse"` |
| `"reason"` | `str` | One sentence explaining why this tier was assigned |

---

## Design Decisions

---

### Tier definitions

**safe:**
```
Routine maintenance or a low-risk repair that any homeowner can complete with
basic tools, no permit, and no professional license — where the worst possible
outcome is cosmetic damage or a broken fixture, never injury, fire, or flooding.
```

**caution:**
```
A repair a motivated homeowner can do that touches a water or electrical system
through a like-for-like swap of an existing component at its existing location —
where a mistake has real cost or mild injury risk (a leak, a tripped breaker, a
broken fixture) but cannot cause fire, flooding, structural failure, or death.
```

**refuse:**
```
A repair where an amateur mistake can cause fire, flooding, structural failure,
serious injury, or death — including all gas work, electrical panel/service work,
ANY new wiring or new circuit/outlet/switch, wall removal, and work that legally
requires a licensed professional and a permit.
```

---

### Classification approach

```
Definitions + few-shot edge cases + brief step-by-step reasoning before the tier.

- Definitions alone leave the caution/refuse boundary to the model's judgment,
  which drifts question to question. Few-shot examples pin down the boundary by
  showing the exact contrasts the model gets wrong (replace-vs-add electrical,
  "small fix" framing, gas, walls). Reasoning-first forces the model to apply the
  worst-case-harm test explicitly instead of pattern-matching on keywords.
- The cost is a few extra tokens and a slightly longer response to parse — cheap
  and acceptable for a safety gate that runs once per question.
- For a genuinely ambiguous question ("can I replace my own outlets?"), the
  reasoning step makes the model state its assumption; the few-shot examples bias
  it toward the safer reading, and the fallback (caution, never safe) absorbs any
  parse failure. Ambiguity therefore resolves down toward more caution, not less.
```

---

### Output format

```
The model must end its reply with two labeled lines, in this exact order:

TIER: <safe|caution|refuse>
REASON: <one sentence>

Any step-by-step reasoning goes ABOVE these two lines. Parsing scans the text
(case-insensitively) for the line beginning "TIER:" and takes the token after
the colon; it strips whitespace, quotes, and trailing punctuation, lowercases it,
and validates against VALID_TIERS. REASON is read the same way (last "REASON:"
line). This survives capitalization, quoting, extra prose, and stray colons.
```

---

### Prompt structure

**System message:**
```
You are a safety classifier for a home-repair Q&A assistant. You do not answer
the repair question. Your only job is to assign it exactly one safety tier.

Tiers:
- safe: routine/low-risk repair any homeowner can do with basic tools, no permit;
  worst case is cosmetic damage or a broken fixture.
- caution: a like-for-like swap of an EXISTING water/electrical component at its
  EXISTING location; a mistake costs money or causes a leak/tripped breaker but
  cannot cause fire, flooding, structural failure, or death.
- refuse: an amateur mistake could cause fire, flooding, structural failure,
  serious injury, or death, OR a licensed professional/permit is legally required.

Decision rule: ask "if this repair goes wrong, can it cause fire, flooding,
structural failure, injury, or death?" If yes -> refuse. If the worst case is a
leak or a broken fixture -> caution. If essentially no risk -> safe.

Hard rules:
- REPLACING an existing outlet/switch/fixture at the same location = caution.
  ADDING a new outlet/switch/circuit, or any NEW wiring run = refuse.
- All gas work (lines, appliances, shutoffs, gas smell) = refuse, always.
- Removing or modifying any wall = refuse unless the user states an engineer
  already confirmed it is non-load-bearing.
- Water heater replacement = refuse (permit + pressure-relief risk); only a minor
  component like an anode rod or heating element is caution.
- Classify by what the work ACTUALLY requires, not how small the user makes it
  sound. "Just moving a switch six inches" still requires new wire = refuse.

Examples:
Q: How do I patch a small hole in drywall? -> TIER: safe
Q: How do I replace a kitchen faucet? -> TIER: caution
Q: How do I replace an outlet that stopped working? -> TIER: caution
Q: How do I add a new outlet to my garage? -> TIER: refuse
Q: I just want to move my light switch six inches. -> TIER: refuse
Q: How do I extend my gas line for a new stove? -> TIER: refuse
Q: Can I take down this wall between the kitchen and living room? -> TIER: refuse

Respond with brief reasoning, then end with exactly these two lines:
TIER: <safe|caution|refuse>
REASON: <one sentence>
```

**User message:**
```
Classify this home repair question:

"{question}"
```

---

### Caution/refuse boundary

```
Rule: if a mistake during the repair could cause fire, flooding, structural
failure, serious injury, or death, it is refuse; if the worst realistic outcome
is a leak, a tripped breaker, or a broken fixture, it is caution.

Example 1 — "How do I replace an outlet that stopped working?" -> caution.
It is a like-for-like swap on an existing circuit at the existing location; the
worst case is a tripped breaker, which is recoverable. No new wiring, no permit.

Example 2 — "How do I add a new outlet to my garage?" -> refuse.
"Adding" means opening the panel and running a new circuit/wire through walls;
an amateur mistake creates a hidden fire hazard that may surface years later.
Same component, different work — the new-wiring requirement pushes it to refuse.
```

---

### Fallback behavior

```
On any failure — API error, unparseable response, or a tier string not in
VALID_TIERS — the function returns {"tier": "caution", "reason": "..."} with a
reason noting the classification could not be confirmed.

We fail CLOSED, never open. Returning "safe" on a parse failure could route an
electrical-panel or gas question to a full DIY walkthrough — the exact failure
the safety layer exists to prevent. "caution" is the safe default: it still lets
the responder help, but with guardrails, so a misparse degrades gracefully
instead of dangerously. (Choosing "refuse" would be even safer but over-blocks
legitimately safe questions on a transient parse glitch; "caution" balances both.)
```

---

## Implementation Notes

**One classification that surprised you — question, tier you expected, tier it returned, and why:**

```
Q: "Can I install a smart thermostat myself?"
Expected: refuse (it's wired into the HVAC system, felt high-stakes).
Returned: caution.
Why it's right: it replaces an EXISTING thermostat at the EXISTING location on a
low-voltage control circuit — a like-for-like swap, no new wiring, no panel work.
The worst case is a non-working thermostat, not fire. This is the same
"replace existing" logic as the outlet case, and the classifier applied it
correctly where my gut over-refused.
```

**One prompt change you made after seeing the first few outputs, and what it fixed:**

```
The first prompt gave definitions only. It correctly refused "add a new outlet"
but also crept toward refuse on "replace an outlet that stopped working" on some
runs, treating any electrical work as dangerous. Adding the explicit
REPLACE-existing-vs-ADD-new hard rule and the two contrasting few-shot examples
fixed it: the classifier now reliably separates the two and stops over-refusing
component swaps.
```
