# Copyright (c) 2026 Eric Grynspan. All rights reserved.
"""Rules v2 audit: 7 extra deterministic checks, run offline on a saved enrichment export (no API calls).

Record checks catch bad source data; enrichment checks catch weak LLM output; the batch check catches duplicates.
They do not change routing: the published Gold/Review split stays as-is until the deltas are reviewed.

Usage: python -m quality.rules_audit path/to/GOLD_ENRICHMENT_RESULTS.json [--run-date YYYY-MM-DD]
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean

CATEGORIES = (
    "diagnosis_specificity", "clinical_urgency", "coding_accuracy",
    "medication_appropriateness", "drug_condition_alignment", "comorbidity_risk",
)
MIN_DATE = date(1900, 1, 1)
CONFIDENCE_GAP = 0.15
MIN_RATIONALE_WORDS = 5
CROSS_TYPE_SCORE = 0.85


def _as_date(v) -> date | None:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


# --- record checks (source data) -------------------------------------------

def code_format(record_type: str, code: str | None) -> bool:
    """SNOMED CT concept IDs are 6-18 digits; RxNorm codes are numeric."""
    c = (code or "").strip()
    if record_type == "condition":
        return not (c.isdigit() and 6 <= len(c) <= 18)
    return not c.isdigit()


def future_date(d, run_date: date) -> bool:
    d = _as_date(d)
    return d is not None and d > run_date


def implausible_date(d) -> bool:
    d = _as_date(d)
    return d is not None and d < MIN_DATE


# --- enrichment checks (LLM output) ----------------------------------------

def flat_scoring(e: dict) -> bool:
    """All six category scores equal: the model did not discriminate."""
    return len({round(e[c]["score"], 4) for c in CATEGORIES}) == 1


def confidence_mismatch(e: dict) -> bool:
    return abs(e["overall_confidence"] - mean(e[c]["score"] for c in CATEGORIES)) > CONFIDENCE_GAP


def rationale_quality(e: dict) -> bool:
    return any(len((e[c].get("rationale") or "").split()) < MIN_RATIONALE_WORDS for c in CATEGORIES)


def type_category_mismatch(e: dict) -> bool:
    """A condition scored high on medication appropriateness.

    One-way on purpose: on the saved export the model scores diagnosis_specificity for drugs as RxNorm
    code specificity (88/88 medications >= 0.85, with drug-specific rationales), so the reverse rule was noise.
    """
    return e["record_type"] == "condition" and e["medication_appropriateness"]["score"] >= CROSS_TYPE_SCORE


# --- batch check ------------------------------------------------------------

def duplicate_records(rows: list[dict]) -> set[tuple]:
    seen = Counter((r["patient_id"], r["record_type"], r["record_code"]) for r in rows)
    return {k for k, n in seen.items() if n > 1}


def audit_record(e: dict, run_date: date) -> list[str]:
    d = e.get("onset_date") or e.get("start_date")
    checks = {
        "code_format": code_format(e["record_type"], e.get("record_code")),
        "future_date": future_date(d, run_date),
        "implausible_date": implausible_date(d),
        "flat_scoring": flat_scoring(e),
        "confidence_mismatch": confidence_mismatch(e),
        "rationale_quality": rationale_quality(e),
        "type_category_mismatch": type_category_mismatch(e),
    }
    return [k for k, v in checks.items() if v]


def main(path: Path, run_date: date) -> None:
    rows = json.loads(path.read_text(encoding="utf-8"))["enrichment_results"]
    fired = Counter()
    flagged = 0
    for e in rows:
        hits = audit_record(e, run_date)
        fired.update(hits)
        flagged += bool(hits)
    dupes = duplicate_records(rows)
    print(f"records {len(rows)} | flagged by v2 checks {flagged} | duplicate keys {len(dupes)}")
    for name, n in fired.most_common():
        print(f"  {name}: {n}")


if __name__ == "__main__":
    args = sys.argv[1:]
    rd = date.fromisoformat(args[args.index("--run-date") + 1]) if "--run-date" in args else date.today()
    main(Path(args[0]), rd)
