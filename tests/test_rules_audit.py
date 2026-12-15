# Copyright (c) 2026 Eric Grynspan. All rights reserved.
from datetime import date

import pytest

from ai_layer.models import ConditionRecord, MedicationRecord
from ai_layer.rules_engine import (
    _ACUTE_TERMS, _HIGH_RISK_CHRONIC, _HIGH_RISK_MEDS, _VAGUE_DESCRIPTIONS, RulesEngine,
)
from quality import rules_audit as ra

RUN = date(2026, 12, 15)
engine = RulesEngine()


def enrichment(record_type="condition", scores=(0.9, 0.8, 0.7, 0.2, 0.3, 0.6), overall=None,
               rationale="Specific SNOMED concept with a documented onset date.", code="44054006", onset=None):
    e = {"patient_id": "P1", "record_type": record_type, "record_code": code, "onset_date": onset}
    for c, s in zip(ra.CATEGORIES, scores):
        e[c] = {"score": s, "rationale": rationale}
    e["overall_confidence"] = sum(scores) / len(scores) if overall is None else overall
    return e


# --- existing rules engine: every term in each list fires -------------------

@pytest.mark.parametrize("term", sorted(_ACUTE_TERMS))
def test_every_acute_term_flags_without_onset(term):
    r = ConditionRecord(patient_id="P", condition_code="1234567", condition_description=f"acute {term} episode")
    assert engine.evaluate(r).clinical_urgency_flag is True


@pytest.mark.parametrize("term", sorted(_ACUTE_TERMS))
def test_every_acute_term_clean_with_onset(term):
    r = ConditionRecord(patient_id="P", condition_code="1234567", condition_description=term,
                        onset_date=date(2024, 1, 1))
    assert engine.evaluate(r).clinical_urgency_flag is False


@pytest.mark.parametrize("term", sorted(_HIGH_RISK_CHRONIC))
def test_every_chronic_term_flags_without_onset(term):
    r = ConditionRecord(patient_id="P", condition_code="1234567", condition_description=f"{term} disorder")
    assert engine.evaluate(r).comorbidity_risk_flag is True


@pytest.mark.parametrize("term", sorted(_VAGUE_DESCRIPTIONS))
def test_every_vague_description_flags_coding_accuracy(term):
    r = ConditionRecord(patient_id="P", condition_code="1234567", condition_description=term)
    res = engine.evaluate(r)
    assert res.coding_accuracy_flag is True and res.diagnosis_specificity_flag is True


@pytest.mark.parametrize("med", sorted(_HIGH_RISK_MEDS))
def test_every_high_alert_med_flags(med):
    r = MedicationRecord(patient_id="P", medication_code="855332", medication_description=f"{med} 5 MG oral tablet")
    assert engine.evaluate(r).medication_appropriateness_flag is True


@pytest.mark.parametrize("med", ["metformin 500 MG", "lisinopril 10 MG", "atorvastatin 20 MG"])
def test_routine_meds_do_not_flag(med):
    r = MedicationRecord(patient_id="P", medication_code="860975", medication_description=med)
    assert engine.evaluate(r).flags_triggered == []


# --- v2 record checks --------------------------------------------------------

@pytest.mark.parametrize("code,bad", [
    ("44054006", False), ("123456", False), ("123456789012345678", False),
    ("12345", True), ("1234567890123456789", True), ("E11.9", True), ("", True), (None, True), ("  ", True),
])
def test_code_format_condition(code, bad):
    assert ra.code_format("condition", code) is bad


@pytest.mark.parametrize("code,bad", [("860975", False), ("1", False), ("RX-1", True), ("", True), (None, True)])
def test_code_format_medication(code, bad):
    assert ra.code_format("medication", code) is bad


@pytest.mark.parametrize("d,bad", [
    (None, False), (date(2026, 12, 15), False), (date(2026, 12, 16), True),
    ("2030-01-01", True), ("2020-05-05T00:00:00", False),
])
def test_future_date(d, bad):
    assert ra.future_date(d, RUN) is bad


@pytest.mark.parametrize("d,bad", [
    (None, False), (date(1900, 1, 1), False), (date(1899, 12, 31), True), ("1850-06-01", True), ("1990-01-01", False),
])
def test_implausible_date(d, bad):
    assert ra.implausible_date(d) is bad


# --- v2 enrichment checks ----------------------------------------------------

@pytest.mark.parametrize("scores,bad", [
    ((0.5,) * 6, True), ((0.0,) * 6, True), ((1.0,) * 6, True),
    ((0.5, 0.5, 0.5, 0.5, 0.5, 0.51), False), ((0.9, 0.8, 0.7, 0.2, 0.3, 0.6), False),
])
def test_flat_scoring(scores, bad):
    assert ra.flat_scoring(enrichment(scores=scores)) is bad


@pytest.mark.parametrize("overall,bad", [
   (None, False), (0.55, False), (0.73, False), (0.74, True), (0.35, True), (1.0, True)])
def test_confidence_mismatch(overall, bad):
    # mean of default scores = 0.5833
    assert ra.confidence_mismatch(enrichment(overall=overall)) is bad


@pytest.mark.parametrize("text,bad", [
    ("Specific SNOMED concept with onset.", False), ("Too short here.", True), ("", True), (None, True),
    ("one two three four five", False), ("one two three four", True),
])
def test_rationale_quality(text, bad):
    assert ra.rationale_quality(enrichment(rationale=text)) is bad


def test_rationale_quality_flags_a_single_weak_category():
    e = enrichment()
    e["comorbidity_risk"]["rationale"] = "n/a"
    assert ra.rationale_quality(e) is True


@pytest.mark.parametrize("rtype,scores,bad", [
    ("condition", (0.9, 0.8, 0.7, 0.85, 0.3, 0.6), True),
    ("condition", (0.9, 0.8, 0.7, 0.84, 0.3, 0.6), False),
    ("medication", (0.95, 0.8, 0.7, 0.9, 0.9, 0.6), False),
    ("medication", (0.2, 0.8, 0.7, 0.9, 0.9, 0.6), False),
])
def test_type_category_mismatch(rtype, scores, bad):
    assert ra.type_category_mismatch(enrichment(record_type=rtype, scores=scores)) is bad


# --- batch + end to end ------------------------------------------------------

def test_duplicate_records_found():
    rows = [enrichment(), enrichment(), enrichment(code="22298006")]
    assert ra.duplicate_records(rows) == {("P1", "condition", "44054006")}


def test_duplicate_records_same_code_different_type_is_not_duplicate():
    assert ra.duplicate_records([enrichment(), enrichment(record_type="medication")]) == set()


def test_duplicate_records_empty_batch():
    assert ra.duplicate_records([]) == set()


def test_audit_record_clean():
    assert ra.audit_record(enrichment(onset="2020-01-01"), RUN) == []


def test_audit_record_reports_every_hit_in_order():
    e = enrichment(scores=(0.9,) * 6, overall=0.2, rationale="bad", code="E11", onset="2099-01-01")
    assert ra.audit_record(e, RUN) == [
        "code_format", "future_date", "flat_scoring", "confidence_mismatch", "rationale_quality",
        "type_category_mismatch",
    ]


def test_audit_record_medication_high_specificity_is_not_a_mismatch():
    e = enrichment(record_type="medication", scores=(0.95, 0.8, 0.7, 0.9, 0.9, 0.6), code="308136")
    assert ra.audit_record(e, RUN) == []


def test_audit_record_reads_medication_start_date():
    e = enrichment(record_type="medication", scores=(0.2, 0.8, 0.7, 0.9, 0.9, 0.6), code="860975")
    e["start_date"] = "1800-01-01"
    assert ra.audit_record(e, RUN) == ["implausible_date"]


def test_main_prints_summary(tmp_path, capsys):
    p = tmp_path / "export.json"
    import json
    p.write_text(json.dumps({"enrichment_results": [enrichment(), enrichment(code="bad")]}), encoding="utf-8")
    ra.main(p, RUN)
    out = capsys.readouterr().out
    assert "records 2 | flagged by v2 checks 1" in out and "code_format: 1" in out
