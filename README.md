# Trust but Verify: Clinical AI Governance Engine

[![CI](https://github.com/ericg1212/ai-healthcare-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/ericg1212/ai-healthcare-pipeline/actions/workflows/ci.yml) [![CodeQL](https://github.com/ericg1212/ai-healthcare-pipeline/actions/workflows/codeql.yml/badge.svg)](https://github.com/ericg1212/ai-healthcare-pipeline/actions/workflows/codeql.yml) ![LLM](https://img.shields.io/badge/LLM-enrichment%20%2B%20judge-5A67D8?style=flat-square) ![Records](https://img.shields.io/badge/Clinical%20Records-26K-8b5cf6?style=flat-square) ![tests](https://img.shields.io/badge/tests-131-0072B2?style=flat-square) ![Python](https://img.shields.io/badge/Python-3.13-3B4656?style=flat-square) ![FHIR](https://img.shields.io/badge/FHIR-R4-3B4656?style=flat-square) ![Snowflake](https://img.shields.io/badge/Snowflake-warehouse-3B4656?style=flat-square) ![dbt](https://img.shields.io/badge/dbt-staging-3B4656?style=flat-square) ![Dagster](https://img.shields.io/badge/Dagster-8%20assets-3B4656?style=flat-square)

### At a glance

| | |
|:--|:--|
| **Problem** | LLM-enriched clinical records can't be trusted without an audit trail. |
| **Result** | 166 judged records each route to Gold or Review with a reason (13 Gold, 153 Review). The audit traced a 100% judge-disagreement rate to one trigger rule and documents the root cause. |
| **Stack** | HL7 FHIR R4 (Synthea) · Snowflake · dbt · Dagster · LLM enrichment + LLM-as-Judge |
| **Verify** | 131 pytest tests · CI + CodeQL green · `make test` |

**By [Eric B. Grynspan](https://www.linkedin.com/in/ericgrynspan/)** &nbsp;·&nbsp; [ericg1212.github.io](https://ericg1212.github.io/)

![Trust but Verify results](docs/results_card.png)

---

**Part of a three-project series:** [Cleared](https://github.com/ericg1212/agentic-rcm-pipeline) stops denials before submission · [Denied](https://github.com/ericg1212/healthcare-claims-pipeline) finds which past denials are fixable · [Trust but Verify](https://github.com/ericg1212/ai-healthcare-pipeline) governs the AI that touches the records.

---

Clinical documentation gaps are the leading driver of prior authorization denials and downstream revenue loss — a problem that CMS-0057-F now mandates health systems address with real-time decision transparency. Yet most AI enrichment pipelines produce a risk score with no audit trail. This pipeline builds the governance layer that's missing: every LLM output is cross-validated by a deterministic rules engine, confidence scores flag uncertainty before it reaches production, and any conflict routes to a human review queue with an explainable reason. The result is a two-tier output — a **Gold layer** you can trust for automated action and a **Review layer** with a traceable reason for every flagged record.

**Trust but verify:** The LLM and the rules engine must agree for a record to pass to Gold. Conflict or low confidence → Review, automatically, with a reason.

---

## Architecture

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"basis","nodeSpacing":18,"rankSpacing":24,"padding":6,"diagramPadding":4},"themeVariables":{"fontFamily":"Segoe UI, Helvetica, Arial, sans-serif","fontSize":"13px","textColor":"#E8EEF6","primaryTextColor":"#E8EEF6","lineColor":"#8FA3BF","edgeLabelBackground":"#16263D","clusterBkg":"#0F1B2D","clusterBorder":"#33475F","titleColor":"#E8EEF6"}}}%%
flowchart TB
    classDef src fill:#16263D,stroke:#56B4E9,stroke-width:2px,color:#E8EEF6
    classDef proc fill:#16263D,stroke:#009E73,stroke-width:2px,color:#E8EEF6
    classDef ai fill:#16263D,stroke:#E69F00,stroke-width:2px,color:#E8EEF6
    classDef out fill:#16263D,stroke:#D55E00,stroke-width:2px,color:#E8EEF6
    classDef orch fill:#16263D,stroke:#8FA3BF,stroke-width:1.5px,stroke-dasharray:4 3,color:#E8EEF6
    SYN["Synthea FHIR R4<br/>226 patients"] --> P["Python parser"]
    SYN -.->|archive| S3[("S3<br/>raw JSON")]
    P --> RAW[("Snowflake RAW")] --> STG["dbt staging"]
    STG --> ENR["LLM enrichment<br/>6 categories"]
    ENR --> J["LLM-as-Judge<br/>blind audit"]
    STG --> RUL["Rules engine<br/>6 routing + 7 audit checks"]
    J & RUL --> RT{"Routing gate"}
    RT -->|both agree| GOLD[("Gold<br/>trusted")]
    RT -->|conflict / low confidence| REV[("Review<br/>with reason")]
    DAG["Dagster"] -.->|orchestrates| P & STG & RT

    class SYN,S3 src
    class P,RAW,STG,RUL proc
    class ENR,J ai
    class RT,GOLD,REV out
    class DAG orch
```

![Pipeline flow: ingestion, transformation, AI enrichment, Gold layer](docs/pipeline_flow.png)

<details><summary>Dagster asset graph (screenshot)</summary>

![Dagster Asset Graph](docs/dagster_asset_graph.png)

</details>

*8-asset Dagster pipeline — ingestion → staging → AI enrichment (parallel) → LLM-as-Judge → Gold/Review routing → dbt marts*

---

## Results

| Metric | Value |
|---|---|
| Records enriched | 174 (166 judged; 8 judge API errors; 26 enrichment errors) |
| Avg overall_confidence | 0.584 across conditions + medications |
| Judge disagreement, raw (v1 prompt) | **166 of 166 (100%, 95% CI 97.7-100%)** |
| **Gold clean, as reported** | **13 of 166 (7.8%, 95% CI 4.6-12.9%)**, after the post-hoc exemption below |
| Review: low confidence | 39 (23.5%): judge agreed after exemption, confidence < 0.55 |
| Review: conflict | 114 (68.7%): judge disagreement, not exempted |
| Confidence threshold | 0.55 (batch average 0.584). 93% of conflict records already clear it, so it does not drive the Gold rate |
| Post-hoc exemption | 52 conditions tagged finding / situation / person in SNOMED (37 / 14 / 1) were moved out of conflict by a retroactive step outside this repo. They include clinical findings (cough, prediabetes, BMI 30+) as well as social ones (employment, housing). The rule is now explicit in `ai_layer/judge_triggers.py` and reproducible with `python -m quality.trigger_audit` |
| Root cause of the 100% | v1 trigger 1 qualifies on "no onset date" (true for 174/174: onset is not an enrichment input) or a "3-character ICD-10 code" (true for 0/174), so it fires on any score >= 0.85 (152 of 166, 91.6%) |
| Judge categories cited (v1) | coding_accuracy 141, diagnosis_specificity 81, drug_condition_alignment 16, medication_appropriateness 12, clinical_urgency 3 |
| Rubric v2, offline | Qualifiers applied as written fire on 0 of 166 records, so the projected Gold rate is the confidence gate alone (119 of 166 = 71.7%, CI 64.4-78.0%). It is not a quality estimate and is unvalidated; v2 is not wired into the router |
| Prompt cache hit rate | ~90%+ on batches > 10 records |
| Pydantic validation failures | Raised at parse time, zero silent failures downstream |

> **How to read the 7.8%:** one run on 174 Synthea test records. It is a post-hoc figure, not a performance benchmark and not evidence about real EHR data. The v1 judge disagreed with every record, so that gate was not discriminating. What holds: every non-Gold record carries an explainable reason, and the routing is reproducible from the saved export. **Validation status:** pending, so the Gold rate is uncalibrated. Protocol: `python -m quality.judge_eval sample <export.json> <sheet.csv>` writes a blind, seeded 50-record sheet (25 medications, 12 non-disorder conditions, 13 disorder conditions; no judge verdict shown). After hand-labeling each row Y/N (all six scores clinically defensible?), `python -m quality.judge_eval score <export.json> <labeled.csv>` reports sensitivity, specificity, precision and Cohen's kappa with 95% Wilson intervals for the judge and for the Gold gate. A judge re-run with a corrected prompt follows the labeling.

---

## Why Dual Validation?

A single confidence score only tells you how certain the model is about its own output — it cannot catch domain rule violations a generalist model might miss. Two orthogonal validators, two different failure modes:

| Validator | Failure Mode It Catches |
|---|---|
| **LLM-as-Judge** | Statistical inconsistencies within the AI output — inflated scores, flat scoring, internal contradictions |
| **Rules Engine** | Domain violations — vague or placeholder diagnoses, acute or high-risk chronic conditions missing an onset date, high-alert medications, blank RxNorm codes |

Both must agree for Gold. One disagrees → Review, with a reason.

---

## AI Layer

Four components run on every record — all four are live.

**1. LLM Enrichment** ✓ Live

Each condition and medication record is scored across 6 clinical quality dimensions. The LLM is called via `tool_use` — structured output only, no free-text parsing. The system prompt (~2,000 tokens) is prompt-cached, so calls 2–N in a batch cost ~10% of the first call's input token price.

| Category | What It Measures |
|---|---|
| `diagnosis_specificity` | SNOMED CT / RxNorm concept specificity — leaf-level concepts score high, broad category codes score low |
| `clinical_urgency` | Implied acuity — acute/life-threatening vs. stable chronic vs. preventive |
| `coding_accuracy` | Description-to-code alignment — catches mismatches between free text and coded values |
| `medication_appropriateness` | Whether the medication is clinically reasonable given the record context |
| `drug_condition_alignment` | Recognized drug-condition pairing — metformin + T2D, lisinopril + hypertension, etc. |
| `comorbidity_risk` | Multi-condition risk signal — T2D + CKD, metabolic syndrome clusters |

Each category returns a score (0.0–1.0) and a one-sentence rationale citing the specific code or clinical pattern. `overall_confidence` is a weighted average: `diagnosis_specificity` and `coding_accuracy` at 1.5×, all others at 1×. A Pydantic `model_validator` enforces that `overall_confidence` cannot diverge more than 0.25 from the category average — invalid enrichments raise at parse time, not silently downstream.

**2. LLM-as-Judge** ✓ Live

A second LLM call audits the enrichment result. The judge receives scores only — rationale is hidden to prevent anchoring bias. Five disagreement triggers are defined:

1. **Inflated score** — category ≥ 0.85 on a Synthea record with a broad-category SNOMED concept or generic description
2. **Deflated score** — category ≤ 0.25 on a well-known chronic condition or textbook first-line medication
3. **Internal inconsistency** — `coding_accuracy ≥ 0.8` with `diagnosis_specificity ≤ 0.4`, or `medication_appropriateness ≥ 0.85` with `drug_condition_alignment ≤ 0.3`
4. **Overall drift** — `overall_confidence` diverges more than 0.20 from the simple category average
5. **Flat scoring** — all 6 scores within 0.05 of each other (enricher was not discriminating)

When the judge disagrees, it returns `corrected_confidence`, the specific `disagreement_categories`, and a one-sentence clinical reason. Both LLM calls use prompt caching on their respective system prompts.

**3. Structured Rules Engine** ✓ Live

Deterministic Python — 6 flag checks named after the scoring dimensions (diagnosis specificity, clinical urgency, coding accuracy, medication appropriateness, drug-condition alignment, comorbidity risk). Runs parallel to the LLM on every record. Any flag fired routes the record to Review as a conflict, and the `review_reason` names the flags.

**4. Gold / Review Routing** ✓ Live

LLM-as-Judge disagreement or rules engine conflict → Review queue with explainable reason. Full agreement → Gold layer. Three Gold record states: `enriched_clean` (trusted for downstream analytics), `enriched_review_conflict` (judge disagrees or rules fired), `enriched_review_low_confidence` (both agree but confidence < 0.55). Each Review record carries a `review_reason` string — a human-readable explanation of exactly why it was flagged.

---

## Design Decisions

| Decision | Why |
|---|---|
| **`tool_use` over free-text parsing** | Structured output enforced at the API level — malformed JSON is impossible, Pydantic validates at parse time |
| **Prompt caching** | Identical ~2,000-token system prompt across every record — calls 2–N cost ~10% of call 1 |
| **`model_validator` on `overall_confidence`** | HIGH overall confidence can't mask LOW category scores — ≤0.25 divergence enforced at parse time |
| **Rationale hidden from the Judge** | Anchoring bias — a judge that sees the reasoning rationalizes instead of auditing |
| **Deterministic rules alongside the LLM** | High-alert medication and comorbidity flags need a stable, auditable floor — LLMs drift run-to-run |
| **Confidence threshold below batch average** | 0.55 sits under the observed 0.584, so records at the mean clear the confidence gate; conflicts, not confidence, drive most Review routing (114 of 153). Raise the threshold to widen human review once capacity is known |
| **Terminology validation before enrichment** | Drifted SNOMED/RxNorm codes produce confident but wrong enrichments — the validator runs in the `run_enrichment` CLI before any LLM call (the Dagster assets do not call it) |
| **Claude over GPT-4 / Gemini** | `tool_use` is a first-class primitive, caching is native, and the context window fits full patient injection |

---

## Stack

[![Release](https://img.shields.io/github/v/release/ericg1212/ai-healthcare-pipeline?style=flat-square)](https://github.com/ericg1212/ai-healthcare-pipeline/releases) [![FHIR R4](https://img.shields.io/badge/HL7%20FHIR-R4-E8670A?style=flat-square)](https://hl7.org/fhir/R4/) [![AWS S3](https://img.shields.io/badge/AWS%20S3-232F3E?style=flat-square)](https://aws.amazon.com/s3/) [![Snowflake](https://img.shields.io/badge/Snowflake-29B5E8?style=flat-square&logo=snowflake&logoColor=white)](https://www.snowflake.com/) [![dbt](https://img.shields.io/badge/dbt-FF694B?style=flat-square)](https://www.getdbt.com/) [![Dagster](https://img.shields.io/badge/Dagster-4F43DD?style=flat-square)](https://dagster.io/) [![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

| Layer | Technology | Role |
|---|---|---|
| Test data | Python FHIR R4 (Synthea) | PHI-free patient population — 226 patients, 26K source rows |
| Raw archive | AWS S3 | Raw FHIR JSON uploaded before the load (archive, not the load source) |
| Warehouse | Snowflake | RAW (loaded with `write_pandas`, 4 tables) → staging → GOLD / REVIEW marts |
| Transformation | dbt | Staging views + `gold_records` / `review_records` marts |
| AI enrichment | LLM API (Anthropic) | 6-category enrichment + LLM-as-Judge blind audit, both prompt-cached |
| Orchestration | Dagster | 8 software-defined assets — ingestion → enrichment → routing → marts |
| CI | GitHub Actions | lint, pytest, CodeQL |
| Language | Python 3.13 | FHIR parser, AI layer, rules engine |

---

## Testing

```bash
make test   # pytest with coverage
```

131 tests, concentrated on the deterministic governance components: the Structured Rules Engine (12, plus parametrized coverage of every acute, chronic, vague-term and high-alert-medication list entry), the rules v2 audit (7 extra checks: code format, future and pre-1900 dates, flat scoring, confidence mismatch, weak rationales, cross-type scoring, plus a duplicate-record batch check), the terminology validator (10 — SNOMED/RxNorm code drift), the LLM-as-Judge layer (13 — trigger rules and judge evaluation) and 1 placeholder. The enricher and router are exercised by the demo run rather than by unit tests. CI runs lint + pytest on every push; CodeQL scans weekly.

**Rules v2 audit** (`python -m quality.rules_audit <export.json>`, offline, no API calls): on the saved 174-record export it flags 1 record, an ICD-10 code (`C32.3`) in a SNOMED field. That record had already been routed to Review, so the published 13 Gold / 153 Review split is unchanged. A reverse cross-type rule was dropped after the export showed the model scores drug "specificity" as RxNorm code specificity (88 of 88 medications), so it only produced noise.

---

## Project Structure

```
ai-healthcare-pipeline/
├── data_ingestion/      # Synthea wrapper · FHIR R4 parser · S3 archive upload + Snowflake write_pandas load
├── ai_layer/            # enricher, judge, rules engine, router · Pydantic schemas · CLI
├── dbt_pipeline/        # staging views + gold_records / review_records marts
├── dagster_pipelines/   # 8 software-defined assets: ingestion → enrichment → routing → marts
└── tests/               # pytest unit tests
```

---

## Quickstart

```bash
git clone https://github.com/ericg1212/ai-healthcare-pipeline.git
cd ai-healthcare-pipeline
cp .env.example .env          # populate with your credentials
pip install -r requirements.txt
make test
```

See `.env.example` for required environment variables.

---

## Note on Test Data

All patient records are generated by the Synthea patient generator. No real PHI is used, stored, or transmitted at any point in this pipeline.

---

## Author

**Eric B. Grynspan** — Data Engineer · Healthcare & Fintech

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Eric%20Grynspan-0A66C2?style=flat-square)](https://www.linkedin.com/in/ericgrynspan/)

---

**More from Eric B. Grynspan** · Healthcare: [Cleared](https://github.com/ericg1212/agentic-rcm-pipeline) · [Denied](https://github.com/ericg1212/healthcare-claims-pipeline) · **Trust but Verify** · Finance: [Sharpe Premium](https://github.com/ericg1212/sharpe-premium-pipeline) · [ericg1212.github.io](https://ericg1212.github.io/)
