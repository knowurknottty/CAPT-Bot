# Third-Party Notices

## OpenWorker (andrewyng/openworker)

The following CAPT-Bot modules are adapted (ported, not verbatim-copied) from
OpenWorker's `coworker/` package, with the execution-authority, bypass-mode,
and durable-grant machinery deliberately left behind. Each module carries an
attribution header naming its source.

| CAPT-Bot module | OpenWorker source |
|---|---|
| `capt_bot/permission.py` | `coworker/permissions.py`, `coworker/risk.py` |
| `capt_bot/inbox_projection.py` | `coworker/inbox.py`, `coworker/inbox_routing.py` |
| `capt_bot/cognition_receipts.py` | `coworker/provenance.py`, `coworker/audit.py` (redaction engine only) |
| `capt_bot/persona_templates.py` | `coworker/personas/` |
| `capt_bot/skill_packaging.py` | `coworker/skills/` |
| `capt_bot/context_compaction.py` | `coworker/compaction.py` |
| `capt_bot/reviewer_rules.py` | `coworker/reviewer.py` |

Kirk's core work vs. cited sources: CAPT-Bot's R5 governance invariants,
aggregate lifecycle, HumanApproval authority, and the decision to keep every
adapted module advisory/projection-only are Kirk/Inversion Labs core. The
ported judgment-layer patterns (risk taxonomy, gate-stack ordering,
command-prefix safety, inbox visibility model, fixed-vocabulary provenance,
redaction policy, strict manifest parsing, staged upload, compaction
structure, reviewer one-way/fail-closed rules) are adapted from the source
below, labeled as such in each module header.

OpenWorker is distributed under the MIT License:

```
MIT License

Copyright (c) 2024 Andrew Ng

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
