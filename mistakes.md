# mistakes.md

Where the agent went wrong, and how I found out. One entry per mistake, written when it happens.
Marked axes: Verification (what I checked, how, against what) and Reflection (what went wrong, why, what it implies).

## M1: Tool-output truncation during Batch 3 narrative reading
- **When / session / model:** 22 November 2026 · Classification session · OpenAI Codex (`gpt-6.1-sol`)
- **Task and prompt:** Classify 200 ASRS reports in 8 deterministic batches of 25 rows (`acn_num_ACN` ascending) using full `Report 1_Narrative` text without truncation (`codebook.md`).
- **What the agent did:** During Batch 3, a large tool output containing long narratives (up to 12,000 characters per report) was cut off by the harness window.
- **How I found out:** Flagged in the session log (`results/classification_logs/batch_03_output.json`) when the agent detected incomplete text delivery before assigning labels.
- **What was right:** Re-reading the affected reports in smaller pages so that full narratives were preserved (`results/classification_logs/batch_03_output.json` and `data/derived/predictions_200.xlsx`).
- **Why it went wrong:** Context/tool-output size limits when inspecting 25 long multi-paragraph aviation narratives in a single step.
- **What I changed:** Verified full-text delivery per batch before checkpointing (`src/03_validate_predictions.py`).
- **What it implies for relying on the agent next time:** Even with large-context models, batch sizes for long documents should be kept small (10–25 rows) and tool outputs checked for silent truncation.

## M2: Missing expert ground-truth labels in 2 sampled reports
- **When / session / model:** 22 November 2026 · Evaluation session · OpenAI Codex (`gpt-6.1-sol`)
- **Task and prompt:** Run `src/04_evaluate.py` to evaluate `data/derived/predictions_200.xlsx` against `data/derived/ground_truth_200.xlsx` (`random_state=2910`).
- **What the agent did:** `src/04_evaluate.py` halted before scoring because 2 out of 200 sampled rows (`ACN 1202315` and `ACN 1233727`) had missing values in `Assessments.1_Primary Problem`.
- **How I found out:** Automatic schema/target check in `src/04_evaluate.py`, logged in `results/evaluation_status.json` and `results/evaluation_exclusions.csv`.
- **What was right:** Excluding the 2 unlabeled reports from scoring (`N = 198` evaluated) while keeping `predictions_200.xlsx` locked and logging the exact exclusions in `results/evaluation_exclusions.csv`.
- **Why it went wrong:** The raw ASRS dataset contained blank target cells that were not filtered out prior to drawing the `N = 200` test sample in `src/01_prepare_splits.py`.
- **What I changed:** Approved explicit post-sampling exclusion of `ACN 1202315` and `ACN 1233727` (`N = 198`), documented in `results/evaluation_exclusions.csv`.
- **What it implies for relying on the agent next time:** Always filter out missing target labels *before* drawing a fixed-size evaluation sample, and enforce hard stops rather than silent imputation when targets are missing.

## M3: Over-prediction of `Human Factors` on systemic `Procedure` and `Other` cases (57 / 198 classification errors)
- **When / session / model:** 22 November 2026 · Evaluation & Error Audit · OpenAI Codex (`gpt-6.1-sol`)
- **Task and prompt:** Classify `N = 198` ASRS incident reports into 5 primary root-cause categories using `codebook.md`.
- **What the agent did:** Achieved **71.21% overall accuracy (141/198)** (macro F1: `0.6569`, weighted F1: `0.6953`, vs. `35.35%` majority-class baseline), but made **57 errors**, over-predicting `Human Factors` (93 predicted vs. 70 true; precision `66.67%`). Specifically, **13 true `Procedure`** (e.g., `ACN 1042429`, `ACN 1803817`) and **13 true `Other`** (e.g., `ACN 1754416`, `ACN 1043846`) cases were misclassified as `Human Factors`. Ground operations (`Parked`: `40.00%` error rate; `Taxi`: `33.33%`) had substantially higher error rates than airborne phases (`Initial Climb`: `10.00%` error; `Landing`: `22.22%`).
- **How I found out:** Confusion matrix (`results/confusion_matrix.png`) and manual audit of `results/misclassified_cases.xlsx` via `src/06_inspect_errors.py` and `results/error_analysis.txt`.
- **What was right:** Expert ASRS primary problem categories (`Assessments.1_Primary Problem` mapped to 5 classes in `results/evaluation_summary.json`), which prioritized institutional/procedural triggers (`MEL`, `Procedure`, `Staffing`) over downstream human actions.
- **Why it went wrong:** (1) `codebook.md` Rule 2 instructed defaulting to `Human Factors` when personnel failed to comply with rules, causing the model to focus on crew/controller actions in multi-factor narratives; (2) mapping raw `Ambiguous` expert labels into `Other` penalized reasonable `Human Factors` predictions (e.g., `ACN 1043846`).
- **What I changed:** Documented the systematic `Human Factors` upward bias and verified that model-flagged `AMBIGUOUS` cases had much lower accuracy (`62.83%`) than unflagged cases (`82.35%`).
- **What it implies for relying on the agent next time:** Do not use uncalibrated LLM labels directly for downstream regressions without bias correction; route `AMBIGUOUS`-flagged predictions to human review and keep `Ambiguous` separate from `Other`.

### Manual Audit of 20 Misclassified Reports (`results/misclassified_cases.xlsx`)
To fulfill the manual verification step in `plan.md` (15–20 misclassified cases), I audited 20 error rows directly against `Report 1_Narrative`, `Report 1.2_Synopsis`, and `Assessments_Contributing Factors / Situations`:

| ACN | True Category (Raw ASRS) | Predicted | Manual Audit Diagnosis |
|---|---|---|---|
| `1002405` | `Weather` (`Weather`) | `Human Factors` | Severe weather/turbulence triggered dispatch conflict; model focused on dispatcher refusal rather than the meteorological trigger. |
| `1011022` | `Human Factors` (`Human Factors`) | `Procedure` | Mechanic missed brake torque inspection; model emphasized post-merger checklist/training ambiguity (`Procedure`) over individual omission. |
| `1019071` | `Human Factors` (`Human Factors`) | `Aircraft` | Engine shutdown from a failed fuel gasket installed the night before; model blamed part failure rather than potential installation error. |
| `1019692` | `Weather` (`Weather`) | `Human Factors` | Uncommanded descent during severe weather deviations; model prioritized pilot clearance violation over the weather trigger. |
| `1042429` | `Procedure` (`Procedure`) | `Human Factors` | Crew gave late notice of PRM non-participation; model treated late coordination as an individual crew lapse rather than a procedural issue. |
| `1043846` | `Other` (`Ambiguous`) | `Human Factors` | Missed DANDY 1,500 ft constraint due to EFB view/workload; reasonable `Human Factors` call penalized by mapping `Ambiguous` to `Other`. |
| `1044438` | `Other` (`Ambiguous`) | `Human Factors` | Aerobatic maneuvering near airway V81 without approach coordination; defensible `Human Factors` label vs. raw `Ambiguous` ground truth. |
| `1065803` | `Human Factors` (`Human Factors`) | `Aircraft` | Inoperative over-wing slides with no cockpit ECAM warning; model reasonably attributed the issue to hardware fault (`Aircraft`). |
| `1095976` | `Procedure` (`Procedure`) | `Other` | Sector coordination dispute over MIA/MOCA and poor radar/radio coverage; model prioritized ground infrastructure (`Other`) over ATC procedure. |
| `1121607` | `Other` (`Ambiguous`) | `Human Factors` | TCAS RA after ATC forgot a traffic callout; plausible `Human Factors` judgment penalized by mapping `Ambiguous` to `Other`. |
| `1124344` | `Other` (`Ambiguous`) | `Aircraft` | Display-select panel installed upside down; model classified hardware installation defect as `Aircraft` vs. raw `Ambiguous`. |
| `1170530` | `Other` (`Ambiguous`) | `Aircraft` | Light aircraft climbed rapidly and FMS sequenced departure turn early; model focused on avionics behavior vs. raw `Ambiguous`. |
| `1204994` | `Human Factors` (`Human Factors`) | `Aircraft` | Failed oxygen-mask mic blocked radio call before simulated emergency descent; model blamed hardware (`Aircraft`) while expert blamed premature descent. |
| `1210446` | `Other` (`Ambiguous`) | `Human Factors` | Tight night vectors inside FAF and centerline overshoot; reasonable `Human Factors` call penalized by mapping `Ambiguous` to `Other`. |
| `1224347` | `Procedure` (`Procedure`) | `Human Factors` | Feeder controller vectored aircraft past localizer without a point-out; model blamed individual controller rather than standing LOA flow rules. |
| `1224636` | `Procedure` (`Procedure`) | `Human Factors` | Tower issued hold-short instructions during 90-kt landing rollout; model blamed controller action rather than SOP/FAR communication timing. |
| `1252301` | `Procedure` (`Procedure`) | `Human Factors` | Departure trainee removed speed restriction without advising receiving sector; model focused on controller lapse over inter-sector handoff rules. |
| `1252397` | `Procedure` (`Procedure`) | `Aircraft` | Post-bird-strike unreliable airspeed and EEC fault on takeoff; model focused on avionics fault over maintenance release procedures. |
| `1252655` | `Procedure` (`Procedure`) | `Human Factors` | Conditional line-up and wait issued with traffic on 3-mile final; model blamed controller rather than local ATC departure procedure. |
| `1261563` | `Other` (`Airport`) | `Human Factors` | Catering truck entered active taxiway; model attributed vehicle incursion to driver error (`Human Factors`) vs. airport ground operations (`Other`). |

## M4: Sample count discrepancy in `plan.md` (19 vs. 20 codebook examples) and runtime model opacity
- **When / session / model:** 22 November 2026 · Data Split & Logging · OpenAI Codex (`gpt-6.1-sol`)
- **Task and prompt:** Exclude `data/derived/codebook_example.xlsx` rows from `test_200_input.xlsx` (`random_state=2910`) and log exact runtime model metadata.
- **What the agent did:** Found 20 rows in `codebook_example.xlsx` (whereas `plan.md` stated 19) and found that Python environment variables did not expose the `gpt-6.1-sol` identifier.
- **How I found out:** Automatic inspection in `src/01_prepare_splits.py` (`results/input_inspection.json`) and `results/classification_logs/run_metadata.json`.
- **What was right:** Excluded all 20 example rows without silently altering `plan.md`, and logged both user-declared model (`gpt-6.1-sol`) and verified runtime versions separately.
- **Why it went wrong:** Manual count typo when drafting `plan.md` and sandboxed runtime metadata restrictions.
- **What I changed:** Logged the discrepancy in `results/analysis_choices.md` while keeping `plan.md` frozen.
- **What it implies for relying on the agent next time:** Always verify file row counts programmatically and distinguish user-declared model names from runtime-verified metadata.

## M5: Run-to-run classification variance and context-contamination risk in fresh-session replication

- **When / session / model:** 1 December 2026 · Blind Replication session · OpenAI Codex, user-selected `GPT-6.2 Sol` (`gpt-6.2-sol`). The runtime exposed only the `GPT-6` family, as recorded in `results/replication_logs/run_metadata.json`.
- **What happened:** The initial replication attempt opened `mistakes.md`, which contained 20 manually audited examples with expert labels. The agent halted before classifying any reports because the session had been exposed to those examples.
- **What I changed:** I restarted in a strictly isolated fresh session that read only `AGENTS.md`, `codebook.md`, and `data/derived/test_200_input.xlsx` before locking the predictions. The batch inputs, outputs, and checkpoints are in `results/replication_logs/`. I authorized access to the expert labels and original predictions after the replication workbook was saved and verified.
- **What the comparison found:** On the same 198 scored reports, the replication achieved **73.74% accuracy (146/198)** and **0.6938 macro F1**, compared with **71.21% (141/198)** and **0.6569 macro F1** for the original run. Across all 200 reports, the runs agreed on **191/200 (95.50%)**, with **Cohen’s kappa of 0.9342**. The results come from `src/07_evaluate_replication.py` and are saved in `results/replication_summary.json` and `results/replication_comparison.txt`.
- **What it implies for relying on the agent next time:** Disagreements were more frequent among reports flagged `AMBIGUOUS` by either run, at **8/135 (5.93%)** versus **1/65 (1.54%)**. The two-sided Fisher exact test (`p = 0.2762`) provides limited evidence that the underlying disagreement rates differ. In future blind runs, keep audited examples and evaluation artifacts outside the classification session and review flagged disagreements after predictions are locked.

## Checks that found nothing
<!-- Verification is marked on the method, not on whether errors existed: list the checks that passed too. -->

| Date | Claim or number checked | How, against what | Result |
|---|---|---|---|
| 2026-11-22 | `N = 200` unique test IDs and zero overlap with 20 codebook examples | Python schema & set-intersection check (`src/02_inspect_inputs.py`) against `codebook_example.xlsx` | Passed (`results/input_inspection.json`) |
| 2026-11-22 | Complete prediction coverage (200 rows, valid labels, non-empty rationales) | Reopened `data/derived/predictions_200.xlsx` via `src/03_validate_predictions.py` | Passed (`results/prediction_validation.json`) |
| 2026-11-22 | Headline accuracy (`141/198 = 71.21%`) and confusion matrix totals | Standalone script `src/05_independent_verify.py` (no `sklearn`, no shared code) | Passed (`results/independent_verification.txt`) |
| 2026-11-22 | Zero target leakage in input/prediction workbooks & SHA-256 lock integrity | `src/05_independent_verify.py` checking column names, sheets, formulas, and file hashes | Passed (`results/independent_verification.txt`) |
| 2026-11-22 | GitHub visibility of `data/derived/*.xlsx` and `results/*` | Temporary Git repository check against `.gitignore` | Passed (`results/git_ignore_review.txt`) |
| 2026-11-30 | Manual audit of 20 misclassified reports (`results/misclassified_cases.xlsx`) | Hand-checked narratives, synopses, and contributing factors against `codebook.md` rules | Confirmed systematic `Human Factors` bias and `Ambiguous -> Other` mapping artifact (`mistakes.md` M3) |
| 2026-11-30 | Headline accuracy (`141/198 = 71.21%`) and 19-to-5 label mapping (`118` direct + `23` mapped matches) | Independently recomputed in Excel without agent code (`results/manual_excel_verification.xlsx`) | Passed (`141 / 198 = 71.21%`) |

## Choices the agent made without asking

| Choice | Where | Kept or changed, and why |
|---|---|---|
| Re-read Batch 3 reports in smaller pages after tool output truncation | `results/classification_logs/batch_03_output.json` | Kept — prevented truncated narratives from biasing classification. |
| Appended `AMBIGUOUS` flag to rationale text on multi-factor/uncertain cases | `data/derived/predictions_200.xlsx` | Kept — followed `codebook.md` Rule 5 and revealed a ~20 pp accuracy gap (`62.83%` vs. `82.35%`). |
| Created visual QA scripts (`results/.sheet_qa/render.mjs`, `render_errors.mjs`) to inspect Excel outputs | `results/workbook_visual_validation.json` | Kept — verified table formatting without altering locked data. |
| Halted `src/04_evaluate.py` when 2 ground-truth labels were missing instead of dropping them silently | `results/evaluation_status.json` | Kept — strictly obeyed `AGENTS.md` Rule 3 and awaited explicit user approval. |
