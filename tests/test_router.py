# Copyright (c) 2026 Eric Grynspan. All rights reserved.
from datetime import date

from ai_layer.models import EnrichmentResult, JudgeVerdict
from ai_layer.router import route_batch

CATEGORIES = (
    "diagnosis_specificity", "clinical_urgency", "coding_accuracy",
    "medication_appropriateness", "drug_condition_alignment", "comorbidity_risk",
)


def _enrichment(patient_id):
    return EnrichmentResult(
        patient_id=patient_id, record_type="condition", record_code="44054006",
        record_description="type 2 diabetes mellitus", onset_date=date(2020, 1, 1),
        overall_confidence=0.9, **{c: {"score": 0.9, "rationale": "ok"} for c in CATEGORIES},
    )


def test_record_without_a_judge_verdict_goes_to_review():
    """A failed judge call must not drop the record or let it reach Gold."""
    agrees = JudgeVerdict(patient_id="P1", record_code="44054006", record_type="condition", judge_agrees=True)
    judged, unjudged = route_batch([_enrichment("P1"), _enrichment("P2")], [agrees])
    assert judged.gold_status == "enriched_clean"
    assert unjudged.patient_id == "P2"
    assert unjudged.gold_status == "enriched_review_conflict"
    assert unjudged.review_reason == "judge gave no verdict"
    assert unjudged.judge_agrees is None
