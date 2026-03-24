# Property Alert

A command-line tool that monitors public notices and uses AI to tell you whether
they impact your registered properties — with a confidence score and plain-English
reasoning for every alert.

Works anywhere in the United States (or beyond). The tool is fully location-agnostic:
you set your county, parish, borough, or district once during setup, and the AI uses
that geographic and regulatory context for every analysis. Originally built for
Jefferson Davis Parish, Louisiana, but works equally well for Travis County TX,
Flathead County MT, or any other jurisdiction.

---

## Requirements

- Python 3.8 or newer
- An Anthropic API key ([get one here](https://console.anthropic.com))
- The `anthropic` Python package

---

## Installation

**1. Install the dependency**

```bash
pip install anthropic
```

**2. Set your API key**

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

To make this permanent, add the line above to your `~/.bashrc`, `~/.zshrc`, or
equivalent shell profile file.

**3. Make the script executable (optional)**

```bash
chmod +x property-alert.py
```

---

## Running the program

```bash
python property-alert.py
```

Or if you made it executable:

```bash
./property-alert.py
```

The first time you run it, you will be prompted for your location before anything
else happens. This takes about 30 seconds.

---

## First-run setup

On first launch the program runs a short setup wizard that asks:

| Field | What to enter |
|---|---|
| **Location** | Your county/parish/district and state — e.g. `Jefferson Davis Parish, Louisiana` or `Travis County, Texas` |
| **Jurisdiction type** | `parish`, `county`, `borough`, `district`, etc. |
| **State or region** | Used for regulatory context (state agencies, permit types, etc.) |
| **Extra context** | Optional — typical notice sources in your area, local agencies, common permit types, anything the AI should know |

You can re-run setup any time with the `setup` command.

**Example extra context** (for a Louisiana parish):
```
Police jury issues zoning and road notices. LDNR handles oil and gas permits via
SONRIS. USACE Section 404 permits are common near wetlands. Tax sales go through
the Clerk of Court.
```

---

## REPL commands

Once running, you interact through a simple command prompt (`alert >`):

| Command | Aliases | What it does |
|---|---|---|
| `list` | `ls`, `l` | List all registered properties |
| `add` | `a`, `new` | Add a new property |
| `update` | `edit`, `u` | Update a property (add info, correct description, add notes) |
| `remove` | `rm`, `del` | Remove a property |
| `analyze` | `scan`, `check` | Analyze a public notice against your properties |
| `history` | `hist` | Browse past searches and view full results |
| `export` | `dump` | Export properties or search history to files |
| `setup` | — | Re-run the location setup wizard |
| `help` | `h`, `?` | Show the help screen |
| `quit` | `exit`, `q` | Exit the program |

---

## Adding properties

Use the `add` command. You will be asked for:

- **Name / label** — whatever you call the property
- **Type** — farmland, timberland, residential, mineral rights, etc.
- **Location description** — see below
- **Approx. acres** — optional
- **Parcel / Tax ID** — optional, but improves matching precision
- **Additional notes** — anything else

### Freeform location descriptions

The description field accepts any level of formality. The AI is explicitly
instructed to treat informal descriptions as meaningful geographic identifiers.
All of these are valid:

```
NW¼ of Section 14, T9S R4W, Jefferson Davis Parish, Louisiana
```
```
~320 acres on the south side of Hwy 90 between Welsh and Jennings,
east of the BNSF railroad tracks
```
```
The old Broussard home place off LA-99 near Fenton, about 2 miles
north of I-10, fronts on a drainage canal on the east side
```
```
Mineral rights under the LeJeune tract near Lake Arthur
```
```
Back 40 behind the house, northwest corner of county road 4400 and
Farm Road 12, adjacent to the Smith property
```

You can also combine formal and informal:
```
Parcel 04-12-34567, approx. 160 acres, fronts LA-26 south of Elton
near the Mermentau River — NW corner of the section
```

The more detail you provide, the more precise the AI matching will be. You
can always add more information later using the `update` command.

---

## Analyzing a public notice

Use the `analyze` command. You will be prompted to:

1. **Paste the notice text** — paste in full, then enter a blank line to finish.
   The more complete the text, the better the analysis.
2. **Notice source** — optional, free text (e.g. `County Recorder`, `State DEQ`,
   `USACE`, `Police Jury agenda`)
3. **Date of notice** — optional (e.g. `March 2026`)

The AI then analyzes the notice against every registered property and returns
a result for each one.

### Types of notices you can analyze

- Zoning changes and variances
- Pipeline, utility, or road right-of-way filings
- Permit applications (environmental, oil & gas, wetlands)
- Tax sale notices
- Condemnation or eminent domain proceedings
- Flood map amendments (FEMA LOMA/LOMR)
- Drainage district actions
- Subdivision plats affecting adjacent tracts
- Any other public notice that might affect land

---

## Alert levels and confidence scores

Each result has an **impact level** and a **confidence score** (0–100%).

| Impact | Meaning |
|---|---|
| **HIGH** | Notice directly names this parcel, its tax/parcel ID, its legal coordinates, or an adjacent named feature (road, canal, tract) that borders it. Includes direct legal actions: condemnation, easement filing, tax sale, permit on or immediately adjacent to this tract. |
| **MEDIUM** | Notice geographically plausibly affects this property. Examples: same drainage basin, same zoning district, nearby pipeline corridor, road project on a bordering road, or an action on an adjacent or neighboring tract. Also used when an informal description overlaps the notice area but cannot be confirmed with certainty. |
| **LOW** | Broad-area notice (jurisdiction-wide, regional flood zone, large district) that may include this property among many. Secondary or regulatory effects possible. |
| **NONE** | No geographic, regulatory, or subject-matter connection found. |

**Confidence score:**

| Score | What it means |
|---|---|
| 80–100% | Direct match on parcel ID, address, legal description, or STR coordinates |
| 50–79% | Strong geographic proximity or named-feature overlap |
| 20–49% | Plausible but uncertain geographic overlap |
| 0–19% | Speculative or very weak connection |

---

## AI clarification loop

After analyzing a notice, if the AI cannot determine with good confidence whether
a property is affected — because the property description is too vague relative to
the notice's geographic specificity — it will ask you a targeted question:

```
  The AI needs more info: Can you confirm whether this property fronts on
  LA-26 or is set back from the highway? The notice specifically affects
  parcels with highway frontage.
```

You can answer inline. The AI will immediately re-run the analysis for that
property with your additional information and show you the updated result.

You are then offered the option to **save your answer back to the property record**.
If you do, that information is permanently added to the property's notes and will
be used in all future analyses automatically — so you only have to clarify once.

---

## Updating properties

Use the `update` command to edit any field on a registered property:

- Fix or expand a location description
- Add a parcel ID you looked up after the fact
- Append additional notes (field access, drainage features, neighboring tracts, etc.)
- Correct the acreage
- Change the property type

Every change is logged in the property's `history` array with the old value, new
value, and timestamp. This gives you a full audit trail of how your records evolved.

---

## Search history

The `history` command shows all past notice analyses in reverse chronological order.
Each entry shows the date, source, a summary of the notice, and any HIGH or MEDIUM
alerts that were generated. You can drill into any search to see the full notice text,
all results, and any clarification Q&A that took place.

---

## Exporting data

The `export` command offers three options:

1. **Properties to JSON** — exports your full property registry
2. **Search history to JSON** — exports all searches with full notice text and results
3. **Search history to plain-text report** — a readable summary suitable for filing
   or sharing with an attorney or land agent

---

## Data files

By default, all data is stored in `~/.property_alert/`:

```
~/.property_alert/
  config.json       # location setup
  properties.json   # your property registry
  searches.json     # full search history
```

To use a different directory (e.g. a Dropbox or shared folder):

```bash
export PROPERTY_ALERT_DIR=/path/to/your/data/folder
```

All three files are plain, human-readable JSON. You can open them in any text
editor, back them up normally, or import them into other tools.

### properties.json schema

```json
[
  {
    "id": "20240315143022123456",
    "name": "North rice field",
    "type": "Rice / crawfish ground",
    "description": "~480 acres south of Hwy 90 between Welsh and Jennings...",
    "acres": "480",
    "parcel_id": "04-12-34567",
    "extra_notes": "[2024-03-20] fronts on the Bayou Nezpique drainage canal",
    "created": "2024-03-15T14:30:22",
    "updated": "2024-03-20T09:11:44",
    "history": [
      {
        "date": "2024-03-20T09:11:44",
        "field": "extra_notes",
        "old": "",
        "new": "[2024-03-20] fronts on the Bayou Nezpique drainage canal"
      }
    ]
  }
]
```

### searches.json schema

```json
[
  {
    "id": "20240401100512654321",
    "searched_at": "2024-04-01T10:05:12",
    "notice_source": "Louisiana DNR / SONRIS",
    "notice_date": "March 2024",
    "notice_text": "...full notice text...",
    "notice_summary": "Oil and gas pipeline right-of-way application along LA-26 corridor",
    "clarifications": [
      {
        "property_id": "20240315143022123456",
        "question": "Does this property have any frontage on LA-26?",
        "answer": "Yes, about 800 feet of frontage on the east side of LA-26"
      }
    ],
    "results": [
      {
        "property_index": 0,
        "impact": "HIGH",
        "confidence": 87,
        "reasoning": "The notice describes a pipeline ROW application along LA-26...",
        "key_excerpt": "...applicant seeks a 50-foot ROW along the east side of LA-26...",
        "needs_clarification": false,
        "clarification_question": ""
      }
    ]
  }
]
```

---

## Tips for best results

- **Parcel IDs matter most.** If a notice names a specific parcel ID or tax ID and
  you have that ID in your property record, the AI will make a HIGH-confidence match
  immediately.
- **Add neighboring property names.** If your land borders the Smith tract or the
  Broussard estate, note that — many notices describe land relative to neighboring
  owners.
- **Name the roads and waterways.** Highway numbers, canal names, and drainage ditch
  names that bound or cross your property are the most common geographic identifiers
  in public notices.
- **Use `update` after every clarification.** When the AI asks you a question and
  you answer it, always choose to save the answer back to the property record. This
  builds up a rich description over time without requiring you to write it all at once.
- **Paste the full notice.** Even boilerplate legal language can contain geographic
  references. The more text the AI has, the more specific its analysis can be.

---

## Troubleshooting

**`ANTHROPIC_API_KEY` not set**
```
Error: ANTHROPIC_API_KEY environment variable not set.
Set it with: export ANTHROPIC_API_KEY=sk-ant-...
```
Set the environment variable as shown. If you keep seeing this after setting it,
make sure you set it in the same terminal session where you run the script, or add
it to your shell profile.

**Analysis failed: json.JSONDecodeError**
The AI occasionally returns malformed JSON under high load. Just run `analyze` again.

**I want to edit a property directly in the JSON**
That's fine — `properties.json` is plain JSON. Edit it in any text editor.
The `history` array is optional; you can add or omit entries manually.
Just make sure the file remains valid JSON before restarting the program.
