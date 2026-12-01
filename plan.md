# plan.md

Written before the analysis. The agent follows it and asks before changing it.

## Idea
**Idea 1: Code open-ended answers.** An AI model classifies unstructured aviation incident narratives (`Report 1_Narrative` and `Report 1.2_Synopsis`) into primary root-cause categories using `codebook.md`, and the agent compares predicted categories across flight phases and weather conditions against ASRS expert labels.

## Question
Can an LLM guided by a structured few-shot codebook accurately classify the primary root cause (`Assessments.1_Primary Problem`) of ASRS aviation safety reports across different flight phases and weather conditions?

## Theory
Narrative reports contain explicit operational cues (equipment failures, crew miscommunication, severe weather, or procedural ambiguities) that map reliably to root-cause categories:
- `Narrative & Flight Context (X)` -> `LLM Codebook Classification (M)` -> `Primary Problem Category (Y)`
- Specifically, mechanical failures (`Aircraft`) and severe meteorological events (`Weather`) use concrete technical vocabulary and should achieve higher classification accuracy than nuanced multi-factor incidents involving `Human Factors` or `Procedure`.

## Test
- **Unit of analysis:** Individual ASRS aviation incident report (`acn_num_ACN`), evaluated on a fixed random sample of `N = 200` reports (`data/derived/test_200_input.xlsx`, `random_state=2910`).
- **Outcome & Key Variables:** Predicted primary problem (`predicted_problem`) derived from `Report 1_Narrative`, `Report 1.2_Synopsis`, `Aircraft 1.9_Flight Phase`, and `Environment_Flight Conditions`, evaluated against expert-coded labels in `data/derived/ground_truth_200.xlsx` (`Assessments.1_Primary Problem`).
- **Estimates:** Overall accuracy, macro/weighted F1-score, per-class precision/recall, a confusion matrix, and error rate breakdown by flight phase (`Aircraft 1.9_Flight Phase`) and flight conditions (`Environment_Flight Conditions`).

## The result that would prove me wrong
- Overall classification accuracy below **65%** across the 200 test reports (or worse than a naive majority-class baseline), OR
- Precision/recall on `Aircraft` and `Weather` turning out lower than on `Human Factors`, which would falsify the hypothesis that technical/weather cues are easier for the model to separate than human/procedural factors.

## How I will check the agent
1. **200-item ground-truth benchmark:** Compare `data/derived/predictions_200.xlsx` against the held-out ASRS labels in `data/derived/ground_truth_200.xlsx` (kept unseen during prediction).
2. **Manual audit:** Hand-check 15–20 misclassified reports (`results/misclassified_cases.xlsx`) to distinguish genuine model errors from ambiguous ground-truth labels (where `Assessments_Contributing Factors / Situations` lists multiple causes).
3. **Independent verification:** Recompute headline accuracy and confusion matrix independently without the agent's assistance, and test consistency across a fresh session or second model.

## What could go wrong
1. **Data leakage:** The agent might read `ground_truth_200.xlsx` or the `Assessments` columns in `data/raw/asrs_clean_raw.xlsx` before generating predictions.
2. **Label drift / hallucinated categories:** The model might output free-text explanations or slightly altered category names instead of the exact labels defined in `codebook.md`.
3. **Multi-cause ambiguity:** Many ASRS incidents involve both `Human Factors` and `Aircraft` or `Procedure`; forcing a single primary label may cause systematic confusion on secondary factors.
4. **Truncation of long narratives:** Very long narratives (up to 12k characters) could lose key root-cause details if truncated improperly.

## Models
- **Coding & Classification agent:** OpenAI Codex using `GPT-6.1 Sol` (`gpt-6.1-sol`, default medium reasoning effort) — session date: 22 November 2026. Used to write scripts, classify `data/derived/test_200_input.xlsx` via `codebook.md`, and run final evaluation.

## Analysis choices
- ` Selected 7 core columns from `elihoole/asrs-aviation-reports` and split `N = 200` test rows (`random_state=2910`) into `test_200_input.xlsx` (inputs only) and `ground_truth_200.xlsx` (targets only), plus 19 separate rows into `codebook_example.xlsx` to prevent data leakage.
-`` Mapped the 19 granular ASRS `Assessments.1_Primary Problem` labels to 5 codebook categories for evaluation: `Human Factors` -> `Human Factors`; `Aircraft`, `Incorrect / Not Installed / Unavailable Part`, `Software and Automation` -> `Aircraft`; `Weather` -> `Weather`; `Procedure`, `Chart Or Publication`, `Company Policy`, `MEL`, `Manuals` -> `Procedure`; all remaining labels (`Environment - Non Weather Related`, `Airport`, `Airspace Structure`, `ATC Equipment / Nav Facility / Buildings`, `Equipment / Tooling`, `Staffing`, `Ambiguous`) -> `Other`.
