"""Separate verification using openpyxl and standard Python; no sklearn/04 imports."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import subprocess
import tempfile

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
ID = "acn_num_ACN"
TARGET = "Assessments.1_Primary Problem"
FACTORS = "Assessments_Contributing Factors / Situations"
INPUTS = [ID, "Aircraft 1.9_Flight Phase", "Environment_Flight Conditions",
          "Report 1.2_Synopsis", "Report 1_Narrative"]
PREDICTIONS = [ID, "predicted_problem", "rationale"]
CLASSES = ["Human Factors", "Aircraft", "Weather", "Procedure", "Other"]
SUBMISSION_FILES = [
    "README.md", "AGENTS.md", "plan.md", "codebook.md", "mistakes.md", "reflection.md", ".gitignore",
    "data/README.md", "data/raw/asrs_clean_raw.xlsx", "data/derived/codebook_example.xlsx",
    "data/derived/test_200_input.xlsx", "data/derived/ground_truth_200.xlsx", "data/derived/predictions_200.xlsx",
    "src/01_prepare_splits.py", "src/02_inspect_inputs.py", "src/03_validate_predictions.py",
    "src/04_evaluate.py", "src/05_independent_verify.py", "src/06_inspect_errors.py",
    "results/split_validation.json", "results/input_inspection.json", "results/prediction_validation.json",
    "results/analysis_choices.md", "results/evaluation_metrics.txt", "results/evaluation_summary.json",
    "results/evaluation_status.json", "results/evaluation_exclusions.csv", "results/confusion_matrix.png",
    "results/misclassified_cases.xlsx", "results/error_analysis.json", "results/error_analysis.txt",
    "results/classification_logs/instructions.txt", "results/classification_logs/run_metadata.json",
    "results/workbook_visual_inspection.ndjson", "results/workbook_visual_validation.json",
    "results/error_workbook_inspection.ndjson", "results/evaluation_visual_validation.json",
] + [f"results/classification_logs/batch_{number:02d}_{kind}.json"
     for number in range(1, 9) for kind in ["input", "output", "validation"]]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def canonical(value):
    return "" if value is None else value


def read_table(path, expected=None, audit=False):
    book = load_workbook(path, data_only=False, read_only=False)
    check(len(book.worksheets) == 1, f"Unexpected extra worksheet in {path.name}")
    sheet = book.worksheets[0]
    headers = [cell.value for cell in sheet[1]]
    check(len(headers) == len(set(headers)), f"Duplicate headers in {path.name}")
    if expected is not None:
        check(headers == expected, f"Unexpected columns in {path.name}: {headers}")
    if audit:
        check(sheet.max_row == 201 and sheet.max_column == len(expected), f"Unexpected populated dimensions in {path.name}")
        check(sheet.sheet_state == "visible" and not sheet.merged_cells.ranges, f"Hidden/merged structure in {path.name}")
        check(not list(book.defined_names), f"Unexpected defined names in {path.name}")
        for row in sheet.iter_rows():
            for cell in row:
                check(cell.data_type != "f" and cell.comment is None and cell.hyperlink is None,
                      f"Unexpected formula, comment, or hyperlink at {path.name}:{cell.coordinate}")
                check(cell.value not in (TARGET, FACTORS), f"Target header found in {path.name}")
    records = [dict(zip(headers, values)) for values in sheet.iter_rows(min_row=2, values_only=True)]
    book.close()
    check(all(not blank(row[ID]) for row in records), f"Missing ID in {path.name}")
    lookup = {int(row[ID]): row for row in records}
    check(len(lookup) == len(records), f"Duplicate ID in {path.name}")
    return lookup


def map_expert(raw):
    # Independently express the mapping from plan.md; do not import evaluator code.
    if raw == "Human Factors":
        return "Human Factors"
    if raw in {"Aircraft", "Incorrect / Not Installed / Unavailable Part", "Software and Automation"}:
        return "Aircraft"
    if raw == "Weather":
        return "Weather"
    if raw in {"Procedure", "Chart Or Publication", "Company Policy", "MEL", "Manuals"}:
        return "Procedure"
    return "Other"


def git_review():
    # The supplied folder has no .git. A disposable Git directory lets Git itself
    # evaluate the actual worktree's ignore files and the user's global rules.
    actual_repo = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ROOT,
                                 capture_output=True, text=True)
    candidates = sorted({path.relative_to(ROOT).as_posix()
                         for directory in [ROOT / "data/derived", ROOT / "results"]
                         for path in directory.rglob("*") if path.is_file()
                         and (directory.name == "results" or path.suffix.lower() == ".xlsx")})
    candidates += SUBMISSION_FILES + ["results/independent_verification.txt", "results/error_analysis.json",
                   "results/git_ignore_review.txt", "results/error_analysis.txt", "results/submission_checklist.json"]
    candidates = sorted(set(candidates))
    control = "data/raw/asrs_clean_raw.xlsx"
    temp_root = Path(tempfile.gettempdir()).resolve()
    with tempfile.TemporaryDirectory(prefix="asrs_git_ignore_", dir=temp_root) as directory:
        git_dir = Path(directory).resolve()
        check(git_dir.parent == temp_root and git_dir.name.startswith("asrs_git_ignore_"), "Unsafe temporary directory")
        initialized = subprocess.run(["git", "init", "--bare", "--quiet", str(git_dir)], capture_output=True, text=True)
        check(initialized.returncode == 0, f"Temporary git init failed: {initialized.stderr}")
        command = ["git", "--git-dir", str(git_dir), "--work-tree", str(ROOT),
                   "-c", "core.bare=false", "check-ignore", "--no-index", "--verbose", "--stdin"]
        # Send literal LF bytes: Windows text-mode CRLF conversion otherwise
        # makes Git interpret the trailing carriage return as part of each path.
        result = subprocess.run(command, cwd=ROOT, input=("\n".join(candidates + [control]) + "\n").encode("utf-8"),
                                capture_output=True)
        result.stdout = result.stdout.decode("utf-8")
        result.stderr = result.stderr.decode("utf-8")
        check(result.returncode in (0, 1), f"Git ignore check failed: {result.stderr}")
        matching = {}
        for line in result.stdout.splitlines():
            rule, path = line.split("\t", 1)
            # A verbose match to a negation rule means the path is not ignored.
            pattern = rule.split(":", 2)[2]
            if not pattern.startswith("!"):
                matching[path] = rule
        ignored = {path: matching[path] for path in candidates if path in matching}
        check(control not in matching, f"Raw workbook unexpectedly ignored: {matching.get(control)}")
    lines = ["Git ignore review", "Generated by src/05_independent_verify.py", "",
             "Local .gitignore:", (ROOT / ".gitignore").read_text(encoding="utf-8"),
             f"Checked submission, raw/derived workbook, and result paths: {len(candidates)}",
             "Ignored requested paths: " + (json.dumps(ignored) if ignored else "none"),
             "Raw-data inclusion control: not ignored, as intended for the self-contained submission",
             "Current directory is a Git repository: " + str(actual_repo.returncode == 0),
             "Method: git check-ignore --no-index --verbose in a temporary Git directory with the actual worktree; global ignore rules remain active.",
             "Limitation: no existing repository metadata or repository-specific .git/info/exclude was available; no staging, commit, or push was performed."]
    (ROOT / "results/git_ignore_review.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return not ignored, actual_repo.returncode == 0


def main():
    results = ROOT / "results"
    source_paths = [ROOT / "data/derived" / name for name in
                    ["test_200_input.xlsx", "predictions_200.xlsx", "ground_truth_200.xlsx"]]
    source_paths += [ROOT / "data/raw/asrs_clean_raw.xlsx", results / "misclassified_cases.xlsx"]
    before = {str(path.relative_to(ROOT)): digest(path) for path in source_paths}
    inputs = read_table(source_paths[0], INPUTS, audit=True)
    predictions = read_table(source_paths[1], PREDICTIONS, audit=True)
    targets = read_table(source_paths[2], [ID, TARGET, FACTORS])
    check(len(inputs) == len(predictions) == len(targets) == 200, "Workbook row count mismatch")
    check(inputs.keys() == predictions.keys() == targets.keys(), "Workbook ID sets differ")
    print("Rows after identifier-keyed join: 200; reason: associate predictions, expert targets, and input context one-to-one")
    excluded = sorted(acn for acn, row in targets.items() if blank(row[TARGET]))
    print(f"Rows after missing-label diagnostic filter: {len(excluded)}; reason: verify authorized exclusions")
    check(excluded == [1202315, 1233727], "Unexpected missing expert labels")
    scored = sorted(set(targets) - set(excluded))
    print(f"Rows after missing-label exclusion: {len(scored)}; reason: score only reports with expert labels")
    pairs = Counter((map_expert(targets[acn][TARGET]), predictions[acn]["predicted_problem"]) for acn in scored)
    check(all(prediction in CLASSES for _, prediction in pairs), "Invalid prediction category")
    matrix = [[pairs[(true, predicted)] for predicted in CLASSES] for true in CLASSES]
    correct = sum(pairs[(label, label)] for label in CLASSES)
    check(correct == 141 and len(scored) == 198, "Independent accuracy differs from 141/198")
    error_ids = [acn for acn in scored if map_expert(targets[acn][TARGET]) != predictions[acn]["predicted_problem"]]
    print(f"Rows after error filter: {len(error_ids)}; reason: cross-check the exported misclassification workbook")
    errors = read_table(results / "misclassified_cases.xlsx")
    check(set(errors) == set(error_ids), "Exported error IDs mismatch")
    for acn, row in errors.items():
        check(row["true_raw_label"] == targets[acn][TARGET] and row["true_problem"] == map_expert(targets[acn][TARGET]), "Error target mismatch")
        check(row["predicted_problem"] == predictions[acn]["predicted_problem"] and row["rationale"] == predictions[acn]["rationale"], "Error prediction mismatch")

    # Compare every input cell with the selected source fields, never with target
    # vocabulary: genuine predictions and ordinary narratives may share label words.
    raw_book = load_workbook(source_paths[3], read_only=True, data_only=True)
    sheet = raw_book.worksheets[0]
    raw_headers = list(next(sheet.iter_rows(min_row=1, max_row=1, values_only=True)))
    positions = {column: raw_headers.index(column) for column in INPUTS}
    source_input_rows = {}
    for row in sheet.iter_rows(min_row=2, values_only=True):
        acn = int(row[positions[ID]])
        if acn in inputs:
            check(acn not in source_input_rows, "Duplicate sampled source ID")
            source_input_rows[acn] = {column: canonical(row[position]) for column, position in positions.items()}
            source_input_rows[acn][ID] = acn  # Preparation converts source text IDs to integers.
    raw_book.close()
    check(source_input_rows.keys() == inputs.keys(), "Source input coverage mismatch")
    check(all(canonical(inputs[acn][column]) == source_input_rows[acn][column]
              for acn in inputs for column in INPUTS), "An input value differs from the allowlisted source field")
    batch_predictions = {}
    for number in range(1, 9):
        batch = json.loads((results / f"classification_logs/batch_{number:02d}_output.json").read_text(encoding="utf-8"))
        check(len(batch["records"]) == 25, "Batch size mismatch")
        for row in batch["records"]:
            check(row[ID] not in batch_predictions, "Duplicate prediction in checkpoints")
            batch_predictions[row[ID]] = row
    check(predictions.keys() == batch_predictions.keys(), "Batch prediction coverage mismatch")
    check(all(canonical(predictions[acn][column]) == canonical(batch_predictions[acn][column])
              for acn in predictions for column in PREDICTIONS), "Prediction cells differ from pre-evaluation batch outputs")
    lock = json.loads((results / "prediction_validation.json").read_text(encoding="utf-8"))
    inspection = json.loads((results / "input_inspection.json").read_text(encoding="utf-8"))
    check(digest(source_paths[1]) == lock["predictions_sha256"], "Prediction lock hash mismatch")
    check(digest(source_paths[0]) == inspection["input_sha256"], "Pre-evaluation input hash mismatch")
    saved = json.loads((results / "evaluation_summary.json").read_text(encoding="utf-8"))
    check(matrix == saved["confusion_matrix"]["counts"] and CLASSES == saved["class_order"], "Saved matrix mismatch")
    check(correct / len(scored) == saved["overall"]["accuracy"], "Saved accuracy mismatch")
    ignored_ok, actual_repo = git_review()
    check(ignored_ok, "Some requested workbook/result paths are ignored; see git_ignore_review.txt")
    check(all(digest(path) == before[str(path.relative_to(ROOT))] for path in source_paths), "Source file changed during verification")
    lines = ["Independent computational verification", "Generated by src/05_independent_verify.py", "",
             "Method: openpyxl plus Python Counter; no sklearn, no import of src/04_evaluate.py; all counts recomputed before reading evaluation_summary.json.",
             f"Joined reports: {len(targets)}", f"Excluded missing targets: {excluded}", f"Scored: {len(scored)}",
             f"Correct: {correct}", f"Errors: {len(error_ids)}", f"Accuracy: {correct}/{len(scored)} = {correct / len(scored):.12f} ({100 * correct / len(scored):.2f}%)",
             "", "Confusion matrix (true rows, predicted columns)", "True / Predicted | " + " | ".join(CLASSES)]
    lines += [label + " | " + " | ".join(str(value) for value in counts) for label, counts in zip(CLASSES, matrix)]
    lines += ["", "PASS: matrix totals, accuracy, exclusion IDs, and error export agree with independently recomputed values.",
              "PASS: exact input and prediction schemas; no extra worksheets, cells, target headers, formulas, comments, hyperlinks, or defined names.",
              "PASS: every input cell equals its original allowlisted raw-source field for the same identifier, allowing the preparation's numeric identifier conversion.",
              "PASS: every prediction cell equals the saved pre-evaluation classification output.",
              "PASS: input and prediction hashes match pre-evaluation inspection/lock records.",
              "PASS: all audited source and error workbooks remain unchanged.",
              "Leakage conclusion: no target columns or added target-derived content were found in either workbook by these structural and full-content checks.",
              "Limitation: shared words and correctly predicted labels are legitimate overlaps; file inspection cannot prove what a model historically saw or establish external human verification.",
              "", "PASS: root submission files, raw/derived workbooks, scripts, and results are not ignored by the tested worktree/global Git rules.",
              "Existing Git repository detected: " + str(actual_repo), "See results/git_ignore_review.txt for method and repository-metadata limitations.",
              "", "Unchanged SHA-256 hashes", json.dumps(before, indent=2)]
    (results / "independent_verification.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    checklist = {name: {"present": (ROOT / name).is_file(),
                        "nonempty": (ROOT / name).is_file() and (ROOT / name).stat().st_size > 0}
                 for name in SUBMISSION_FILES + ["results/independent_verification.txt", "results/git_ignore_review.txt"]}
    complete = all(item["present"] and item["nonempty"] for item in checklist.values())
    report = {"script": "src/05_independent_verify.py", "all_required_files_present_and_nonempty": complete,
              "files": checklist, "ignore_rules_passed": ignored_ok,
              "raw_and_prediction_workbooks_unchanged": True, "pushed_to_github": False,
              "scope": "File presence and integrity only; does not certify completion of every course procedure described in plan.md"}
    (results / "submission_checklist.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    check(complete, "Missing or empty submission component; see results/submission_checklist.json")
    print("\n".join(lines))
    print("PASS: all required submission components are present and nonempty; results/submission_checklist.json saved.")


if __name__ == "__main__":
    main()
