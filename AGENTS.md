# AGENTS.md

Standing instructions for this project. Loaded in full at the start of every session: keep it short.

## Project
- Question, theory and test: `plan.md`. Data description: `data/README.md`. Classification rules: `codebook.md`.
- Layout: `data/raw/` (as given, never edited) · `data/derived/` · `src/` (scripts numbered in run order) · `results/` · `mistakes.md`.

## Rules (starter rules from the brief)
1. Never modify anything in `data/raw/`.
2. 2. Never inspect or read ground-truth target columns (`Assessments.1_Primary Problem`, `Assessments_Contributing Factors / Situations`) in `data/raw/` or `ground_truth_200.xlsx` during classification or replication. Access is permitted only during dataset preparation, codebook example selection, and final evaluation.
3. After every filter, merge or drop, print the number of rows and the reason.
4. Every number in a write-up comes from a file in `results/`; name the script that made it.
5. Follow `plan.md`. Ask before changing anything in it, and list every analysis choice you make.
6. Fix random seeds, and log the prompt, output and model name of every model call.
7. No causal claims unless the design supports them. Say "I am not sure" when you are not.

## Rules added after mistakes
8. Process long narrative texts in small batches (<= 25 rows) and verify full text delivery before checkpointing (M1).
9. Filter out missing target labels before drawing evaluation samples, and halt rather than silently impute if missing targets appear (M2).
10. Assign exactly one of the five allowed categories. Flag multi-factor or uncertain classifications by including AMBIGUOUS in the rationale, rather than automatically defaulting to Human Factors (M3).
11. Verify dataset row counts programmatically and log user-declared vs. runtime-verified model metadata separately (M4).
12. During blind classification or replication, access only approved input files and classification instructions. Do not read mistakes.md, previous predictions, evaluation results, or audited test examples before locking predictions. Restart the session if context contamination occurs (M5).
