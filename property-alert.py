#!/usr/bin/env python3
"""
Property Alert System
Monitors public notices and alerts you when they may impact your properties.
Run once to set up your location, then use the REPL to manage properties and analyze notices.
"""

import json
import os
import sys
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Optional

import anthropic

# ─── Paths ────────────────────────────────────────────────────────────────────

DATA_DIR        = Path(os.environ.get("PROPERTY_ALERT_DIR", Path.home() / ".property_alert"))
PROPERTIES_FILE = DATA_DIR / "properties.json"
SEARCHES_FILE   = DATA_DIR / "searches.json"
CONFIG_FILE     = DATA_DIR / "config.json"

MODEL      = "claude-opus-4-5"
MAX_TOKENS = 2048

# ─── Generic property types (user can free-type anything) ─────────────────────

PROPERTY_TYPES = [
    "Farmland / row crops",
    "Timberland / woodland",
    "Pasture / cattle land",
    "Mineral / mineral rights",
    "Residential",
    "Commercial",
    "Other (describe below)",
]

# ─── Terminal helpers ─────────────────────────────────────────────────────────

W = 72


def hr(char="─"):   print(char * W)
def header(text):   print(); hr("═"); print(f"  {text}"); hr("═")
def section(text):  print(); hr();   print(f"  {text}"); hr()


def wrap(text, indent=2):
    prefix = " " * indent
    for line in text.splitlines():
        if line.strip():
            print(textwrap.fill(line, width=W, initial_indent=prefix, subsequent_indent=prefix))
        else:
            print()


def color(text, code):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


def red(t):    return color(t, "31")
def yellow(t): return color(t, "33")
def green(t):  return color(t, "32")
def cyan(t):   return color(t, "36")
def bold(t):   return color(t, "1")
def dim(t):    return color(t, "2")


def impact_label(impact: str, confidence: int) -> str:
    stars = "★" * min(5, max(1, round(confidence / 20)))
    label = f"[{impact}] {stars} {confidence}%"
    if impact == "HIGH":    return red(bold(label))
    elif impact == "MEDIUM": return yellow(label)
    elif impact == "LOW":    return green(label)
    else:                    return dim(label)


def prompt(text, default=None) -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"  {cyan('>')} {text}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print(); return default or ""
    return val if val else (default or "")


def confirm(text, default=True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    val = prompt(f"{text} {hint}").lower()
    if not val: return default
    return val.startswith("y")


def multiline_input(prompt_text: str) -> str:
    """Multi-line input; blank line to finish."""
    print(f"  {cyan('>')} {prompt_text}")
    print(dim("    (Enter a blank line when done)"))
    lines = []
    while True:
        try:
            line = input("    ")
        except (EOFError, KeyboardInterrupt):
            break
        if line == "" and lines:
            break
        lines.append(line)
    return "\n".join(lines).strip()


def choose(options: list, prompt_text="Choose") -> Optional[int]:
    """Numbered menu. Returns 0-based index or None on empty input."""
    for i, opt in enumerate(options, 1):
        print(f"    {dim(str(i)+'.')} {opt}")
    while True:
        val = prompt(prompt_text)
        if not val: return None
        try:
            idx = int(val) - 1
            if 0 <= idx < len(options): return idx
        except ValueError:
            pass
        print(red("  Invalid choice, try again."))


# ─── Config (location context) ────────────────────────────────────────────────

DEFAULT_CONFIG = {
    "location_description": "",   # free-form: "Jefferson Davis Parish, Louisiana"
    "location_type": "",          # "parish", "county", "district", etc.
    "state_or_region": "",        # "Louisiana", "Texas", etc.
    "extra_context": "",          # anything else: typical notice sources, local agencies, etc.
    "created": "",
    "updated": "",
}


def load_config() -> dict:
    cfg = load_json(CONFIG_FILE, {})
    merged = {**DEFAULT_CONFIG, **cfg}
    return merged


def save_config(cfg: dict):
    cfg["updated"] = datetime.now().isoformat()
    save_json(CONFIG_FILE, cfg)


def config_is_set(cfg: dict) -> bool:
    return bool(cfg.get("location_description", "").strip())


def run_setup(cfg: dict) -> dict:
    """Interactive first-run (or re-run) setup for location context."""
    header("Setup — location context")
    print("  This tool is location-agnostic. Tell it where your properties are")
    print("  so the AI has the right geographic and regulatory context when")
    print("  analyzing public notices.\n")
    print("  You can be as specific or as broad as you like. Examples:")
    print(dim("    Jefferson Davis Parish, Louisiana"))
    print(dim("    Travis County, Texas"))
    print(dim("    Flathead County, Montana"))
    print(dim("    Sussex County, Delaware"))
    print()

    loc = prompt("Location (county/parish/district, state)", default=cfg.get("location_description", ""))
    if not loc:
        print(yellow("  Location is required to continue."))
        sys.exit(1)

    loc_type = prompt(
        "Is this a county, parish, borough, district, or something else?",
        default=cfg.get("location_type", "county"),
    )

    state = prompt(
        "State or region (used for regulatory context)",
        default=cfg.get("state_or_region", ""),
    )

    print()
    print("  Optionally describe typical notice sources in your area, local")
    print("  agencies, or other context the AI should know about.")
    print(dim("  Examples: 'Police jury issues zoning notices', 'LDNR for oil/gas permits',"))
    print(dim("  'check county recorder website', 'USACE Section 404 common here'"))
    print()
    extra = prompt("Extra context (optional)", default=cfg.get("extra_context", ""))

    cfg.update({
        "location_description": loc,
        "location_type": loc_type or "county",
        "state_or_region": state,
        "extra_context": extra,
    })
    if not cfg.get("created"):
        cfg["created"] = datetime.now().isoformat()

    save_config(cfg)
    print(green(f"\n  Setup saved. Location: {loc}"))
    return cfg


# ─── Persistence ──────────────────────────────────────────────────────────────

def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default):
    if path.exists():
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(yellow(f"  Warning: could not read {path.name}: {e}"))
    return default


def save_json(path: Path, data):
    ensure_data_dir()
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, default=str)
    tmp.replace(path)


def load_properties() -> list: return load_json(PROPERTIES_FILE, [])
def save_properties(props: list): save_json(PROPERTIES_FILE, props)
def load_searches() -> list:    return load_json(SEARCHES_FILE, [])
def save_searches(searches: list): save_json(SEARCHES_FILE, searches)


# ─── Data models ──────────────────────────────────────────────────────────────

def new_property(name, prop_type, description, acres="", parcel_id="", extra_notes="") -> dict:
    return {
        "id":          datetime.now().strftime("%Y%m%d%H%M%S%f"),
        "name":        name,
        "type":        prop_type,
        "description": description,   # freeform — formal or informal, any detail level
        "acres":       acres,
        "parcel_id":   parcel_id,
        "extra_notes": extra_notes,
        "created":     datetime.now().isoformat(),
        "updated":     datetime.now().isoformat(),
        "history":     [],  # {"date", "field", "old", "new"}
    }


def new_search(notice_text, source, notice_date, results, clarifications) -> dict:
    return {
        "id":             datetime.now().strftime("%Y%m%d%H%M%S%f"),
        "searched_at":    datetime.now().isoformat(),
        "notice_source":  source,
        "notice_date":    notice_date,
        "notice_text":    notice_text,
        "notice_summary": "",
        "clarifications": clarifications,  # {"property_id", "question", "answer"}
        "results":        results,
    }


# ─── AI helpers ───────────────────────────────────────────────────────────────

def get_client() -> anthropic.Anthropic:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print(red("\n  Error: ANTHROPIC_API_KEY environment variable not set."))
        print("  Set it with:  export ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)
    return anthropic.Anthropic(api_key=key)


def build_property_block(props: list) -> str:
    parts = []
    for i, p in enumerate(props):
        lines = [f'Property {i+1}: "{p["name"]}" ({p["type"]})']
        if p.get("description"):  lines.append(f'  Owner description: {p["description"]}')
        if p.get("acres"):        lines.append(f'  Approx. acres: {p["acres"]}')
        if p.get("parcel_id"):    lines.append(f'  Parcel/Tax ID: {p["parcel_id"]}')
        if p.get("extra_notes"):  lines.append(f'  Additional notes: {p["extra_notes"]}')
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def build_system_prompt(cfg: dict) -> str:
    loc  = cfg.get("location_description", "unspecified location")
    ltyp = cfg.get("location_type", "county")
    state = cfg.get("state_or_region", "")
    extra = cfg.get("extra_context", "")

    lines = [
        f"You are a property law and public notice expert specializing in {loc}"
        + (f", {state}" if state else "") + ".",
        f"You help a landowner in {loc} determine whether public notices affect their registered properties.",
        "",
        "GEOGRAPHIC AND REGULATORY CONTEXT:",
        f"  Location: {loc}",
    ]
    if ltyp:   lines.append(f"  Jurisdiction type: {ltyp}")
    if state:  lines.append(f"  State/region: {state}")
    if extra:  lines.append(f"  Additional context: {extra}")

    lines += [
        "",
        "MATCHING RULES:",
        "- Property descriptions may be informal — plain-English location descriptions,",
        "  road names, community names, landmarks, drainage features, compass bearings,",
        "  neighbor names, or rough distances from known points are all valid identifiers.",
        "  Do NOT require a formal legal description to flag a potential match.",
        "- If a property description is too vague to assess with confidence, set",
        "  needs_clarification=true and ask a specific, concise question.",
        "- Be conservative: prefer MEDIUM over HIGH unless a direct parcel/ID/address",
        "  match exists. Always cite specific text from both the notice and the property",
        "  description in your reasoning.",
        "",
        "Respond ONLY with valid JSON — no markdown fences, no preamble.",
    ]
    return "\n".join(lines)


ANALYSIS_PROMPT = """Analyze this public notice against the owner's registered properties.

REGISTERED PROPERTIES:
{prop_block}

PUBLIC NOTICE{source_tag}:
{notice_text}

Return a JSON object with two keys:
1. "notice_summary": 1-sentence plain-English description of what this notice is about
2. "results": array of objects, one per property, each with:
   - "property_index": 0-based int
   - "impact": "HIGH" | "MEDIUM" | "LOW" | "NONE"
     HIGH   = notice directly names this parcel, its ID, its legal coordinates, an adjacent
               named road/canal/feature that borders it, or is a direct legal action
               (condemnation, easement, tax sale, permit) on or immediately adjacent to this tract
     MEDIUM = notice geographically plausibly affects this property — same drainage basin,
               zoning district, nearby corridor, road project, or neighboring tract; also use
               MEDIUM when the owner's informal description overlaps the geographic area of the
               notice but cannot be confirmed with certainty
     LOW    = broad area notice (jurisdiction-wide, regional, large zone) that may include this
               property among many; secondary or regulatory effects possible
     NONE   = no geographic, regulatory, or subject-matter connection
   - "confidence": int 0-100
     80-100: direct parcel/ID/address/legal-coordinate match
     50-79:  strong geographic proximity or named-feature overlap
     20-49:  plausible but uncertain geographic overlap
     0-19:   speculative or very weak connection
   - "reasoning": 2-4 sentences citing specific notice text and property description details
   - "key_excerpt": the 1-3 most relevant sentences from the notice, or "N/A"
   - "needs_clarification": bool — true if more property detail would meaningfully change result
   - "clarification_question": specific concise question to ask the owner (empty string if false)"""


FOLLOWUP_PROMPT = """The owner provided additional information about one property. Re-analyze
ONLY that property against the same notice.

PROPERTY (updated):
{prop_block}

ADDITIONAL INFORMATION:
{answer}

ORIGINAL NOTICE{source_tag}:
{notice_text}

Return a JSON object with a single "result" key containing the updated result for this property
(same schema: property_index, impact, confidence, reasoning, key_excerpt,
needs_clarification, clarification_question)."""


def run_analysis(client, props, notice_text, source, cfg) -> dict:
    system = build_system_prompt(cfg)
    source_tag = f" ({source})" if source else ""
    msg = ANALYSIS_PROMPT.format(
        prop_block=build_property_block(props),
        source_tag=source_tag,
        notice_text=notice_text,
    )
    resp = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, system=system,
        messages=[{"role": "user", "content": msg}],
    )
    raw = resp.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(raw)


def run_followup(client, prop, prop_index, answer, notice_text, source, cfg) -> dict:
    system = build_system_prompt(cfg)
    source_tag = f" ({source})" if source else ""
    msg = FOLLOWUP_PROMPT.format(
        prop_block=build_property_block([prop]),
        answer=answer,
        source_tag=source_tag,
        notice_text=notice_text,
    )
    resp = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, system=system,
        messages=[{"role": "user", "content": msg}],
    )
    raw = resp.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    data = json.loads(raw)
    result = data.get("result", data)
    result["property_index"] = prop_index
    return result


# ─── Display ──────────────────────────────────────────────────────────────────

def print_property(p: dict, index: int = None):
    prefix = f"  {bold(str(index)+'.')} " if index is not None else "  "
    print(f"{prefix}{bold(p['name'])}  {dim('('+p['type']+')')}")
    if p.get("description"): wrap(p["description"], 6)
    details = []
    if p.get("acres"):     details.append(f"~{p['acres']} acres")
    if p.get("parcel_id"): details.append(f"ID: {p['parcel_id']}")
    if p.get("extra_notes"): details.append(f"Notes: {p['extra_notes'][:60]}{'…' if len(p.get('extra_notes',''))>60 else ''}")
    if details: print(f"      {dim(' | '.join(details))}")
    print(f"      {dim('Added: '+p['created'][:10]+'  Updated: '+p['updated'][:10])}")


def print_result(result: dict, prop_name: str):
    impact = result.get("impact", "NONE")
    conf   = result.get("confidence", 0)
    print(f"\n  {bold(prop_name)}")
    print(f"  {impact_label(impact, conf)}")
    if result.get("reasoning"):   wrap(result["reasoning"], 4)
    if result.get("key_excerpt") and result["key_excerpt"] != "N/A":
        print(f"\n    {dim('Key excerpt:')}")
        wrap(result["key_excerpt"], 6)


def print_search_summary(s: dict, index: int):
    date    = s.get("searched_at", "")[:10]
    source  = s.get("notice_source", "Unknown source")
    summary = s.get("notice_summary", "") or s.get("notice_text", "")[:80].replace("\n", " ")
    high = sum(1 for r in s.get("results", []) if r.get("impact") == "HIGH")
    med  = sum(1 for r in s.get("results", []) if r.get("impact") == "MEDIUM")
    print(f"  {bold(str(index)+'.')} {date}  {dim(source)}")
    wrap(summary[:120], 5)
    flags = []
    if high: flags.append(red(f"{high} HIGH"))
    if med:  flags.append(yellow(f"{med} MEDIUM"))
    if flags: print(f"     Alerts: {', '.join(flags)}")


# ─── REPL commands ────────────────────────────────────────────────────────────

def cmd_list(props: list):
    if not props:
        print(dim("  No properties registered yet. Use 'add' to add one."))
        return
    section(f"Registered properties ({len(props)})")
    for i, p in enumerate(props, 1):
        print_property(p, i)
        print()


def cmd_add(props: list) -> list:
    section("Add a property")
    print("  Describe the property however you know it — formal legal description,")
    print("  rough location, nearby roads, landmarks, or any combination.\n")

    name = prompt("Property name or label (e.g. 'North field', 'Home place', 'Back 40')")
    if not name:
        print(yellow("  Cancelled.")); return props

    print(f"\n  Property type:")
    idx = choose(PROPERTY_TYPES, "Choose type (Enter to skip)")
    prop_type = PROPERTY_TYPES[idx] if idx is not None else "Other"

    print()
    desc = multiline_input("Describe the property location (formal or informal):")
    if not desc:
        print(yellow("  A description is required.")); return props

    acres  = prompt("Approx. acres (optional)")
    parcel = prompt("Parcel / Tax ID (optional)")
    notes  = prompt("Any other notes (optional)")

    p = new_property(name, prop_type, desc, acres, parcel, notes)
    props.append(p)
    save_properties(props)
    print(green(f"\n  Saved: \"{name}\""))
    return props


def cmd_update(props: list) -> list:
    if not props:
        print(dim("  No properties to update.")); return props

    section("Update a property")
    cmd_list(props)
    idx = choose([p["name"] for p in props], "Choose property to update")
    if idx is None: return props

    p = props[idx]
    print(f"\n  Updating: {bold(p['name'])}\n")

    fields = [
        ("name",        "Name / label",        p.get("name", "")),
        ("type",        "Property type",        p.get("type", "")),
        ("description", "Location description", p.get("description", "")),
        ("acres",       "Approx. acres",        p.get("acres", "")),
        ("parcel_id",   "Parcel / Tax ID",      p.get("parcel_id", "")),
        ("extra_notes", "Additional notes",     p.get("extra_notes", "")),
    ]
    labels = [f"{f[1]}  {dim('('+f[2][:50]+')') if f[2] else ''}" for f in fields]
    fidx = choose(labels, "Choose field to update")
    if fidx is None: return props

    field_key, field_label, old_val = fields[fidx]

    if field_key == "type":
        print()
        tidx = choose(PROPERTY_TYPES, "Choose new type")
        new_val = PROPERTY_TYPES[tidx] if tidx is not None else old_val
    elif field_key == "description":
        print()
        new_val = multiline_input(f"New {field_label} (blank line to finish):")
        if not new_val: new_val = old_val
    else:
        new_val = prompt(f"New {field_label}", default=old_val)

    if new_val == old_val:
        print(dim("  No change.")); return props

    p.setdefault("history", []).append({
        "date": datetime.now().isoformat(),
        "field": field_key,
        "old": old_val,
        "new": new_val,
    })
    p[field_key] = new_val
    p["updated"]  = datetime.now().isoformat()
    props[idx] = p
    save_properties(props)
    print(green(f"  Updated \"{field_label}\" on {p['name']}."))
    return props


def cmd_remove(props: list) -> list:
    if not props:
        print(dim("  No properties to remove.")); return props

    section("Remove a property")
    cmd_list(props)
    idx = choose([p["name"] for p in props], "Choose property to remove")
    if idx is None: return props

    name = props[idx]["name"]
    if confirm(f"  Remove \"{name}\"? This cannot be undone.", default=False):
        props.pop(idx)
        save_properties(props)
        print(green(f"  Removed \"{name}\"."))
    else:
        print(dim("  Cancelled."))
    return props


def cmd_analyze(props: list, searches: list, client, cfg: dict) -> list:
    if not props:
        print(yellow("  No properties registered. Use 'add' first.")); return searches

    section("Analyze a public notice")
    print("  Paste the full text of the notice below, then enter a blank line.\n")

    notice_text = multiline_input("Notice text:")
    if not notice_text:
        print(yellow("  No notice text entered. Cancelled.")); return searches

    source = prompt("Notice source (e.g. County Recorder, State DEQ, USACE) — optional")
    notice_date = prompt("Date of notice (optional, e.g. March 2026)")

    print(f"\n  {dim('Analyzing against ' + str(len(props)) + ' propert' + ('y' if len(props)==1 else 'ies') + '...')}")

    try:
        data = run_analysis(client, props, notice_text, source, cfg)
    except (json.JSONDecodeError, KeyError, anthropic.APIError) as e:
        print(red(f"\n  Analysis failed: {e}")); return searches

    notice_summary = data.get("notice_summary", "")
    results        = data.get("results", [])
    clarifications = []

    section("Analysis results")
    if notice_summary:
        print(f"  {bold('Notice:')} {notice_summary}\n")

    for r in results:
        pidx = r.get("property_index", 0)
        if pidx >= len(props): continue
        prop = props[pidx]
        print_result(r, prop["name"])

        if r.get("needs_clarification") and r.get("clarification_question"):
            print(f"\n    {yellow('The AI needs more info:')} {r['clarification_question']}")
            if confirm("    Answer this question to improve the analysis?", default=True):
                answer = multiline_input("    Your answer:")
                if answer:
                    clarifications.append({
                        "property_id": prop["id"],
                        "question":    r["clarification_question"],
                        "answer":      answer,
                    })
                    print(f"    {dim('Re-analyzing with your additional info...')}")
                    try:
                        updated = run_followup(client, prop, pidx, answer, notice_text, source, cfg)
                        r.update(updated)
                        print(f"    {green('Updated result:')}")
                        print(f"    {impact_label(updated.get('impact','NONE'), updated.get('confidence',0))}")
                        if updated.get("reasoning"): wrap(updated["reasoning"], 6)

                        if confirm("\n    Save this info to the property record for future searches?", default=True):
                            existing  = prop.get("extra_notes", "")
                            addition  = f"[{datetime.now():%Y-%m-%d}] {answer}"
                            prop["extra_notes"] = (existing + "\n" + addition).strip()
                            prop["updated"]     = datetime.now().isoformat()
                            prop.setdefault("history", []).append({
                                "date":  datetime.now().isoformat(),
                                "field": "extra_notes",
                                "old":   existing,
                                "new":   prop["extra_notes"],
                            })
                            save_properties(props)
                            print(green("    Saved to property record."))
                    except (json.JSONDecodeError, anthropic.APIError) as e:
                        print(red(f"    Follow-up failed: {e}"))
        print()

    search = new_search(notice_text, source, notice_date, results, clarifications)
    search["notice_summary"] = notice_summary
    searches.append(search)
    save_searches(searches)
    print(green(f"  Search saved. {len(searches)} total search{'es' if len(searches)!=1 else ''} on record."))
    return searches


def cmd_history(searches: list):
    if not searches:
        print(dim("  No searches on record yet.")); return

    section(f"Search history ({len(searches)} searches)")
    for i, s in enumerate(reversed(searches), 1):
        print_search_summary(s, i)
        print()

    val = prompt("View full details for a search? Enter number (Enter to skip)")
    if not val: return
    try:
        idx = len(searches) - int(val)
        if not (0 <= idx < len(searches)): raise IndexError
        s = searches[idx]
        section(f"Search detail — {s['searched_at'][:10]}")
        print(f"  Source:  {s.get('notice_source','')}")
        print(f"  Date:    {s.get('notice_date','')}")
        print(f"  Summary: {s.get('notice_summary','')}")
        if s.get("clarifications"):
            print(f"\n  {bold('Clarifications:')}")
            for c in s["clarifications"]:
                print(f"    Q: {c['question']}")
                wrap(c["answer"], 6)
        print(f"\n  {bold('Results:')}")
        for r in s.get("results", []):
            pidx = r.get("property_index", 0)
            print_result(r, f"Property {pidx+1}")
        print(f"\n  {bold('Full notice text:')}")
        wrap(s.get("notice_text", ""), 4)
    except (ValueError, IndexError):
        print(yellow("  Invalid selection."))


def cmd_export(searches: list, props: list, cfg: dict):
    section("Export data")
    print("  1. Export properties to JSON")
    print("  2. Export search history to JSON")
    print("  3. Export search history to plain-text report")
    val = prompt("Choose (1-3)")
    loc = cfg.get("location_description", "")

    if val == "1":
        out = Path(prompt("Output file", default="properties_export.json"))
        save_json(out, props)
        print(green(f"  Exported {len(props)} properties to {out}"))
    elif val == "2":
        out = Path(prompt("Output file", default="searches_export.json"))
        save_json(out, searches)
        print(green(f"  Exported {len(searches)} searches to {out}"))
    elif val == "3":
        out = Path(prompt("Output file", default="searches_report.txt"))
        with open(out, "w") as f:
            f.write(f"Property Alert — Search History\n")
            if loc: f.write(f"Location: {loc}\n")
            f.write(f"Generated: {datetime.now():%Y-%m-%d %H:%M}\n")
            f.write("=" * 72 + "\n\n")
            for s in searches:
                f.write(f"Date searched: {s.get('searched_at','')[:10]}\n")
                f.write(f"Source: {s.get('notice_source','')}\n")
                f.write(f"Summary: {s.get('notice_summary','')}\n")
                f.write(f"Notice:\n{s.get('notice_text','')}\n\n")
                if s.get("clarifications"):
                    f.write("Clarifications:\n")
                    for c in s["clarifications"]:
                        f.write(f"  Q: {c['question']}\n  A: {c['answer']}\n")
                    f.write("\n")
                for r in s.get("results", []):
                    f.write(f"  Property {r.get('property_index',0)+1}: "
                            f"{r.get('impact','?')} ({r.get('confidence',0)}%)\n"
                            f"  {r.get('reasoning','')}\n\n")
                f.write("─" * 72 + "\n\n")
        print(green(f"  Report written to {out}"))
    else:
        print(yellow("  Cancelled."))


def cmd_setup(cfg: dict) -> dict:
    return run_setup(cfg)


def cmd_help(cfg: dict):
    loc = cfg.get("location_description", "not set")
    header("Property Alert System")
    cmds = [
        ("list",    "ls / l",         "List all registered properties"),
        ("add",     "a / new",        "Add a new property"),
        ("update",  "edit / u",       "Update a property (add info, fix description)"),
        ("remove",  "rm / del",       "Remove a property"),
        ("analyze", "scan / check",   "Analyze a public notice against your properties"),
        ("history", "hist",           "Browse past searches and their results"),
        ("export",  "dump",           "Export data to JSON or plain-text report"),
        ("setup",   "",               "Re-run location setup"),
        ("help",    "h / ?",          "Show this help"),
        ("quit",    "exit / q",       "Exit"),
    ]
    print()
    for cmd, aliases, desc in cmds:
        alias_str = dim(f"  ({aliases})") if aliases else ""
        print(f"  {cyan(bold(cmd)):<20}{alias_str:<25}{desc}")
    print()
    print(dim(f"  Location:       {loc}"))
    print(dim(f"  Data directory: {DATA_DIR}"))
    print(dim(f"  Properties:     {PROPERTIES_FILE}"))
    print(dim(f"  Search history: {SEARCHES_FILE}"))
    print()


# ─── REPL ─────────────────────────────────────────────────────────────────────

def repl():
    ensure_data_dir()
    client  = get_client()
    cfg     = load_config()
    props   = load_properties()
    searches = load_searches()

    # First-run setup if no location configured
    if not config_is_set(cfg):
        print()
        print("  Welcome to Property Alert. Before you start, set your location")
        print("  so the AI has the right geographic context.\n")
        cfg = run_setup(cfg)

    loc = cfg.get("location_description", "")
    header(f"Property Alert  —  {loc}")
    print(f"  {bold(str(len(props)))} propert{'y' if len(props)==1 else 'ies'} registered  |  "
          f"{bold(str(len(searches)))} search{'es' if len(searches)!=1 else ''} on record")
    print(f"  Type {cyan('help')} for available commands.\n")

    prompt_str = cyan(bold("alert")) + " " + dim(">") + " "

    while True:
        try:
            raw = input(f"\n{prompt_str}").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print(); raw = "quit"

        if not raw:
            continue
        elif raw in ("quit", "exit", "q"):
            print(dim("  Goodbye.\n")); break
        elif raw in ("help", "h", "?"):
            cmd_help(cfg)
        elif raw in ("setup",):
            cfg = cmd_setup(cfg)
        elif raw in ("list", "ls", "l"):
            cmd_list(props)
        elif raw in ("add", "a", "new"):
            props = cmd_add(props)
        elif raw in ("update", "edit", "u"):
            props = cmd_update(props)
        elif raw in ("remove", "delete", "rm", "del"):
            props = cmd_remove(props)
        elif raw in ("analyze", "analyse", "scan", "check"):
            searches = cmd_analyze(props, searches, client, cfg)
        elif raw in ("history", "hist", "searches"):
            cmd_history(searches)
        elif raw in ("export", "dump"):
            cmd_export(searches, props, cfg)
        else:
            print(yellow(f"  Unknown command: '{raw}'. Type 'help' to see available commands."))


if __name__ == "__main__":
    repl()