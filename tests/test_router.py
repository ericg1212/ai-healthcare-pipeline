# Copyright (c) 2026 Eric Grynspan. All rights reserved.
import re
import sqlite3
from datetime import date
from pathlib import Path

from ai_layer.models import EnrichmentResult, JudgeVerdict
from ai_layer.router import route_batch

CATEGORIES = (
    "diagnosis_specificity", "clinical_urgency", "coding_accuracy",
    "medication_appropriateness", "drug_condition_alignment", "comorbidity_risk",
)


MARTS = Path(__file__).parents[1] / "dbt_pipeline" / "models" / "marts"


def _enrichment(patient_id, record_type="condition"):
    return EnrichmentResult(
        patient_id=patient_id, record_type=record_type, record_code="44054006",
        record_description="type 2 diabetes mellitus", onset_date=date(2020, 1, 1),
        overall_confidence=0.9, **{c: {"score": 0.9, "rationale": "ok"} for c in CATEGORIES},
    )


def _verdict(record_type="condition"):
    return JudgeVerdict(patient_id="P1", record_code="44054006", record_type=record_type, judge_agrees=True)


def _mart_rows(con, model):
    """Run a mart's own SQL on sqlite, with the dbt tags swapped for the table name."""
    sql = (MARTS / f"{model}.sql").read_text(encoding="utf-8-sig")
    sql = re.sub(r"\{\{ config.*?\}\}", "", sql)
    sql = re.sub(r"\{\{ source\(.*?\) \}\}", "gold_layer", sql)
    return [tuple(r)[:2] for r in con.execute(sql)]


def test_every_record_lands_in_one_tier_once_and_no_verdict_means_review():
    """A failed judge call must not drop the record or let it reach Gold, and reruns must not repeat records."""
    judged, unjudged = route_batch([_enrichment("P1"), _enrichment("P2")], [_verdict()])
    assert judged.gold_status == "enriched_clean"
    assert unjudged.patient_id == "P2"
    assert unjudged.gold_status == "enriched_review_conflict"
    assert unjudged.review_reason == "judge gave no verdict"
    assert unjudged.judge_agrees is None

    # A verdict for a medication never covers a condition that shares its code
    (other_type,) = route_batch([_enrichment("P1")], [_verdict("medication")])
    assert other_type.review_reason == "judge gave no verdict"

    # Run 1 sends P1 to Gold; run 2 sends it to Review. The marts show the latest only.
    con = sqlite3.connect(":memory:")
    final_select = (MARTS / "review_records.sql").read_text(encoding="utf-8-sig").split("\nselect\n")[1]
    con.execute(f"create table gold_layer ({', '.join(re.findall(r'^    (\w+),?$', final_select, re.M))})")
    for run, record in (("run-1", judged), ("run-1", unjudged), ("run-2", other_type), ("run-2", unjudged)):
        con.execute("insert into gold_layer (patient_id, record_type, record_code, gold_status, run_id, routed_at) "
                    "values (?, ?, ?, ?, ?, ?)", (record.patient_id, record.record_type, record.record_code,
                                                  record.gold_status, run, run))
    assert _mart_rows(con, "gold_records") == []
    assert sorted(_mart_rows(con, "review_records")) == [("P1", "condition"), ("P2", "condition")]
