-- Copyright (c) 2026 Eric Grynspan. All rights reserved.
{{ config(materialized='table') }}

-- GOLD.GOLD_RECORDS keeps every run. Only a record's latest routing counts, so a
-- second run cannot list it twice or leave it in both Gold and Review.
with latest as (
    select
        *,
        row_number() over (
            partition by patient_id, record_type, record_code
            order by routed_at desc, run_id desc
        ) as recency
    from {{ source('gold', 'gold_records') }}
)

select
    patient_id,
    record_type,
    record_code,
    record_description,
    overall_confidence,
    gold_status,
    review_reason,
    flags_triggered,
    judge_agrees,
    corrected_confidence,
    diagnosis_specificity_rationale,
    clinical_urgency_rationale,
    coding_accuracy_rationale,
    medication_appropriateness_rationale,
    drug_condition_alignment_rationale,
    comorbidity_risk_rationale,
    run_id,
    routed_at
from latest
where recency = 1
  and gold_status in ('enriched_review_conflict', 'enriched_review_low_confidence')
