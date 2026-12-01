"""Evaluate locked predictions against held-out labels; never relabel records."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import argparse
import hashlib
import json
import math
import platform
import random

import numpy as np
import pandas as pd
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[1]
ID = "acn_num_ACN"
PHASE = "Aircraft 1.9_Flight Phase"
CONDITIONS = "Environment_Flight Conditions"
RAW_TARGET = "Assessments.1_Primary Problem"
FACTORS = "Assessments_Contributing Factors / Situations"
LABELS = ["Human Factors", "Aircraft", "Weather", "Procedure", "Other"]
MAPPING = {
    "Human Factors": "Human Factors",
    "Aircraft": "Aircraft",
    "Incorrect / Not Installed / Unavailable Part": "Aircraft",
    "Software and Automation": "Aircraft",
    "Weather": "Weather",
    "Procedure": "Procedure",
    "Chart Or Publication": "Procedure",
    "Company Policy": "Procedure",
    "MEL": "Procedure",
    "Manuals": "Procedure",
    "Environment - Non Weather Related": "Other",
    "Airport": "Other",
    "Airspace Structure": "Other",
    "ATC Equipment / Nav Facility / Buildings": "Other",
    "Equipment / Tooling": "Other",
    "Staffing": "Other",
    "Ambiguous": "Other",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_metrics(truth, predicted):
    require(len(truth) == len(predicted) and len(truth) > 0, "Invalid metric inputs")
    require(set(truth) <= set(LABELS) and set(predicted) <= set(LABELS), "Invalid metric labels")
    positions = {label: index for index, label in enumerate(LABELS)}
    matrix = np.zeros((len(LABELS), len(LABELS)), dtype=int)
    for actual, prediction in zip(truth, predicted):
        matrix[positions[actual], positions[prediction]] += 1
    per_class = {}
    for index, label in enumerate(LABELS):
        tp = int(matrix[index, index])
        support = int(matrix[index, :].sum())
        predicted_n = int(matrix[:, index].sum())
        fp, fn = predicted_n - tp, support - tp
        precision = tp / predicted_n if predicted_n else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
        harmonic = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        require(math.isclose(f1, harmonic), "F1 consistency failure")
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1,
                            "support": support, "predicted_count": predicted_n,
                            "true_positives": tp, "false_positives": fp,
                            "false_negatives": fn, "errors_by_true_class": fn}
    n = len(truth)
    correct = int(np.trace(matrix))
    overall = {"n": n, "correct": correct, "errors": n - correct,
               "accuracy": correct / n, "error_rate": (n - correct) / n,
               "macro_f1": sum(row["f1"] for row in per_class.values()) / len(LABELS),
               "weighted_f1": sum(row["f1"] * row["support"] for row in per_class.values()) / n}
    return overall, per_class, matrix


def self_test():
    overall, classes, matrix = compute_metrics(["Aircraft", "Weather"], ["Aircraft", "Weather"])
    require(overall["accuracy"] == 1 and overall["macro_f1"] == 0.4, "Perfect-present-class test failed")
    require(classes["Procedure"]["f1"] == 0 and matrix.sum() == 2, "Absent-class convention failed")
    overall, classes, _ = compute_metrics(["Human Factors", "Human Factors", "Aircraft"],
                                         ["Human Factors", "Aircraft", "Aircraft"])
    require(math.isclose(overall["accuracy"], 2 / 3), "Mixed accuracy test failed")
    require(classes["Human Factors"]["precision"] == 1 and classes["Human Factors"]["recall"] == 0.5,
            "Precision/recall test failed")
    require(math.isclose(overall["weighted_f1"], 2 / 3), "Weighted-F1 test failed")
    overall, classes, _ = compute_metrics(["Weather"], ["Aircraft"])
    require(overall["accuracy"] == overall["macro_f1"] == 0, "All-wrong test failed")
    require(classes["Weather"]["precision"] == 0, "Zero-predictions test failed")
    require(all(MAPPING[x] == "Aircraft" for x in ["Aircraft", "Software and Automation",
            "Incorrect / Not Installed / Unavailable Part"]), "Mapping test failed")
    print("Metric self-tests passed (mixed, absent-class, perfect, all-wrong, zero-denominator).")


def read_validated(path, columns):
    frame = pd.read_excel(path, engine="openpyxl", keep_default_na=False)
    require(set(frame.columns) == set(columns), f"Unexpected schema in {path.name}")
    require(len(frame) == 200, f"Expected 200 records in {path.name}")
    numeric = pd.to_numeric(frame[ID], errors="raise")
    require(numeric.notna().all() and (numeric % 1 == 0).all(), f"Invalid IDs in {path.name}")
    frame[ID] = numeric.astype("int64")
    require(frame[ID].is_unique, f"Duplicate IDs in {path.name}")
    print(f"Loaded {path.name}: {len(frame)} rows; identifiers validated.")
    return frame


def group_result(frame):
    n = len(frame)
    correct = int(frame["correct"].sum())
    return {"n": n, "correct": correct, "errors": n - correct,
            "accuracy": correct / n if n else None, "error_rate": (n - correct) / n if n else None}


def breakdown(frame, column):
    # Grouping-only blank replacement preserves original source fields for export.
    keys = frame[column].map(lambda value: "Missing" if not str(value).strip() else str(value))
    groups = {str(key): group_result(group) for key, group in frame.groupby(keys, sort=True, dropna=False)}
    require(sum(group["n"] for group in groups.values()) == len(frame), "Group count mismatch")
    return groups


def heatmap(matrix, output):
    """Count heatmap using bundled Pillow; no unavailable plotting dependencies."""
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    require(font_path.exists(), "Arial font unavailable for heatmap")
    fonts = {size: ImageFont.truetype(str(font_path), size) for size in [20, 22, 25, 30, 34]}
    image = Image.new("RGB", (1300, 1110), "white")
    draw = ImageDraw.Draw(image)
    draw.text((650, 42), "ASRS primary problem: confusion matrix", font=fonts[34], fill="#172033", anchor="mm")
    draw.text((650, 86), f"Counts | {int(matrix.sum())} reports | True labels in rows, predictions in columns",
              font=fonts[20], fill="#475569", anchor="mm")
    left, top, cell = 290, 170, 150
    maximum = max(1, int(matrix.max()))
    light, dark = np.array([239, 246, 255]), np.array([30, 64, 175])
    display = ["Human\nFactors", "Aircraft", "Weather", "Procedure", "Other"]
    for row in range(5):
        draw.multiline_text((left - 22, top + cell * (row + 0.5)), display[row],
                            font=fonts[25], fill="#172033", anchor="rm", align="right")
        for col in range(5):
            value = int(matrix[row, col])
            fraction = value / maximum
            color = tuple(np.rint(light * (1 - fraction) + dark * fraction).astype(int))
            x, y = left + cell * col, top + cell * row
            draw.rectangle((x, y, x + cell, y + cell), fill=color, outline="white", width=2)
            draw.text((x + cell / 2, y + cell / 2), str(value), font=fonts[30],
                      fill="white" if fraction > 0.55 else "#172033", anchor="mm")
    for col, label in enumerate(display):
        draw.multiline_text((left + cell * (col + 0.5), top + 5 * cell + 28), label,
                            font=fonts[25], fill="#172033", anchor="ma", align="center")
    draw.text((left + 2.5 * cell, 1040), "Predicted category", font=fonts[25], fill="#172033", anchor="mm")
    label_layer = Image.new("RGBA", (400, 60), (255, 255, 255, 0))
    ImageDraw.Draw(label_layer).text((200, 30), "True category", font=fonts[25], fill="#172033", anchor="mm")
    rotated = label_layer.rotate(90, expand=True)
    image.paste(rotated, (15, top + int(2.5 * cell) - rotated.height // 2), rotated)
    bar_x, bar_width = 1110, 32
    for offset in range(5 * cell):
        fraction = 1 - offset / (5 * cell - 1)
        color = tuple(np.rint(light * (1 - fraction) + dark * fraction).astype(int))
        draw.line((bar_x, top + offset, bar_x + bar_width, top + offset), fill=color)
    draw.text((bar_x + 15, top - 30), "Count", font=fonts[20], fill="#172033", anchor="mm")
    for fraction in [0, 0.5, 1]:
        y = top + int(5 * cell * (1 - fraction))
        draw.text((bar_x + 45, y), f"{maximum * fraction:g}", font=fonts[20], fill="#172033", anchor="lm")
    image.save(output, dpi=(300, 300))


def export_errors(frame, path):
    columns = [ID, "true_raw_label", "true_problem", "predicted_problem", "rationale",
               "contributing_factors", "Report 1.2_Synopsis", "Report 1_Narrative",
               PHASE, CONDITIONS, "is_ambiguous"]
    frame[columns].to_excel(path, index=False, engine="openpyxl", sheet_name="Misclassified")
    book = openpyxl.load_workbook(path)
    sheet = book.active
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    widths = [18, 35, 23, 23, 75, 55, 85, 110, 28, 24, 18]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[openpyxl.utils.get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 36
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="334155")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in sheet.iter_rows(min_row=2):
        sheet.row_dimensions[row[0].row].height = min(409, max(60, 15 * max(
            math.ceil(len(str(cell.value or "")) / max(1, widths[cell.column - 1] - 5)) for cell in row)))
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # Preserve source text literally, including leading '='.
            cell.font = Font(name="Arial", size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[0].number_format = "0"
    book.save(path)
    book.close()
    reopened = pd.read_excel(path, engine="openpyxl", keep_default_na=False)
    pd.testing.assert_frame_equal(frame[columns].reset_index(drop=True), reopened, check_dtype=False)


def percent(value):
    return "unavailable" if value is None else f"{100 * value:.2f}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    self_test()
    if args.self_test:
        return
    random.seed(2910)
    np.random.seed(2910)
    results = ROOT / "results"
    paths = {name: ROOT / "data/derived" / f"{name}.xlsx" for name in
             ["predictions_200", "ground_truth_200", "test_200_input"]}
    hashes = {name: sha256(path) for name, path in paths.items()}
    locked = json.loads((results / "prediction_validation.json").read_text(encoding="utf-8"))
    require(hashes["predictions_200"] == locked["predictions_sha256"], "Locked prediction hash mismatch; evaluation stopped")
    inspection = json.loads((results / "input_inspection.json").read_text(encoding="utf-8"))
    require(hashes["test_200_input"] == inspection["input_sha256"], "Input hash mismatch")
    predictions = read_validated(paths["predictions_200"], [ID, "predicted_problem", "rationale"])
    targets = read_validated(paths["ground_truth_200"], [ID, RAW_TARGET, FACTORS])
    inputs = read_validated(paths["test_200_input"], [ID, PHASE, CONDITIONS, "Report 1.2_Synopsis", "Report 1_Narrative"])
    require(set(predictions[ID]) == set(targets[ID]) == set(inputs[ID]), "Identifier sets do not match")
    require(predictions["predicted_problem"].isin(LABELS).all(), "Invalid prediction label")
    require(predictions["rationale"].map(lambda value: isinstance(value, str) and bool(value.strip())).all(), "Missing rationale")
    merged = predictions.merge(targets, on=ID, how="outer", validate="one_to_one", indicator="target_merge")
    print(f"Rows after predictions/ground-truth merge: {len(merged)}; reason: match each locked prediction to its expert target")
    require(merged["target_merge"].eq("both").all(), "Unmatched target rows")
    merged = merged.merge(inputs, on=ID, how="outer", validate="one_to_one", indicator="input_merge")
    print(f"Rows after input merge: {len(merged)}; reason: attach context and report text for breakdowns and error audit")
    require(merged["input_merge"].eq("both").all() and len(merged) == 200, "Unmatched input rows")
    merged = merged.sort_values(ID, kind="stable").reset_index(drop=True)
    merged_count = len(merged)
    valid_targets = merged[RAW_TARGET].map(lambda value: isinstance(value, str) and bool(value.strip()))
    approved_missing_ids = {1202315, 1233727}
    missing_ids = set(merged.loc[~valid_targets, ID])
    print(f"Rows after missing-target diagnostic filter: {len(missing_ids)}; reason: identify records not eligible for scoring")
    if missing_ids and (missing_ids != approved_missing_ids or not merged.loc[~valid_targets, RAW_TARGET].map(
            lambda value: isinstance(value, str) and not value.strip()).all()):
        invalid = merged.loc[~valid_targets, [ID, RAW_TARGET]]
        print(f"Rows after invalid-target diagnostic filter: {len(invalid)}; reason: identify missing or invalid expert labels before scoring")
        failure = {"script": "src/04_evaluate.py", "status": "stopped_missing_targets",
                   "evaluated": False, "merged_rows": len(merged), "invalid_target_count": len(invalid),
                   "invalid_target_ids": invalid[ID].astype(int).tolist(),
                   "reason": "Approved plan requires stopping on missing targets; no labels imputed or records excluded from scoring",
                   "prediction_lock_hash_matches": True, "source_sha256": hashes,
                   "source_hashes_unchanged": all(sha256(path) == hashes[name] for name, path in paths.items())}
        (results / "evaluation_status.json").write_text(json.dumps(failure, indent=2) + "\n", encoding="utf-8")
        require(False, "Missing or invalid raw target label; no evaluation performed. See results/evaluation_status.json")
    exclusions = merged.loc[~valid_targets, [ID, "predicted_problem", "rationale", RAW_TARGET]].copy()
    print(f"Rows after exclusion-log selection: {len(exclusions)}; reason: retain an audit of user-authorized missing-label exclusions")
    exclusions["exclusion_reason"] = "Missing expert primary-problem label; excluded from scoring by explicit user authorization"
    exclusions.to_csv(results / "evaluation_exclusions.csv", index=False, encoding="utf-8")
    exclusion_report = {"count": len(exclusions), "ids": exclusions[ID].astype(int).tolist(),
                        "reason": "Missing expert primary-problem labels", "authorized_by": "User explicitly approved scoring the remaining 198 reports",
                        "predictions_unchanged": True, "log": "results/evaluation_exclusions.csv"}
    merged = merged.loc[valid_targets].copy()
    print(f"Rows after missing-label exclusion: {len(merged)}; reason: score only reports with expert labels; predictions remain unchanged")
    require(len(merged) == 198 and len(exclusions) == 2, "Scoring population differs from the user-approved 198 reports")
    unknown = {str(label): int(count) for label, count in Counter(merged[RAW_TARGET]).items() if label not in MAPPING}
    print("Unexpected/unmapped raw labels:", json.dumps(unknown, ensure_ascii=False) if unknown else "none")
    merged["true_raw_label"] = merged[RAW_TARGET]
    merged["true_problem"] = merged[RAW_TARGET].map(lambda value: MAPPING.get(value, "Other"))
    merged["contributing_factors"] = merged[FACTORS]
    merged["is_ambiguous"] = merged["rationale"].str.contains(r"\bAMBIGUOUS\b", regex=True, na=False)
    merged["correct"] = merged["true_problem"].eq(merged["predicted_problem"])
    truth, predicted = merged["true_problem"].tolist(), merged["predicted_problem"].tolist()
    overall, per_class, matrix = compute_metrics(truth, predicted)
    cross = pd.crosstab(merged["true_problem"], merged["predicted_problem"]).reindex(index=LABELS, columns=LABELS, fill_value=0)
    require(np.array_equal(matrix, cross.to_numpy()), "Independent crosstab mismatch")
    require(overall["correct"] == int(merged["correct"].sum()), "Independent correct-count mismatch")
    require(int(matrix.sum()) == overall["n"] == sum(row["support"] for row in per_class.values()), "Support mismatch")
    ambiguity = {}
    for flag, name in [(True, "AMBIGUOUS"), (False, "non-AMBIGUOUS")]:
        subset = merged.loc[merged["is_ambiguous"].eq(flag)]
        print(f"Rows after ambiguity selection ({name}): {len(subset)}; reason: evaluate the prediction rationale marker")
        ambiguity[name] = group_result(subset)
    require(sum(row["n"] for row in ambiguity.values()) == overall["n"], "Ambiguity counts mismatch")
    by_phase, by_conditions = breakdown(merged, PHASE), breakdown(merged, CONDITIONS)
    errors = merged.loc[~merged["correct"]].copy()
    print(f"Rows after misclassification filter: {len(errors)}; reason: export all prediction/expert-label disagreements")
    require(len(errors) == overall["errors"], "Error count mismatch")
    for groups in [by_phase, by_conditions, ambiguity]:
        require(sum(row["correct"] for row in groups.values()) == overall["correct"], "Grouped correct-count mismatch")
        require(sum(row["errors"] for row in groups.values()) == overall["errors"], "Grouped error-count mismatch")
    majority = max(LABELS, key=lambda label: per_class[label]["support"])
    baseline = {"label": majority, "correct": per_class[majority]["support"], "n": overall["n"],
                "accuracy": per_class[majority]["support"] / overall["n"],
                "definition": "Always predict the most frequent mapped expert label in this test sample; descriptive benchmark, not trained on a separate set"}
    verification = {"prediction_lock_hash_matches": True, "one_to_one_merges": True,
                    "same_identifier_sets": True, "crosstab_matches_confusion_counts": True,
                    "direct_correct_count_matches": True, "class_and_subgroup_totals_reconcile": True,
                    "error_workbook_round_trip_equal": True, "source_hashes_unchanged": True,
                    "metric_self_tests_passed": True,
                    "limitation": "Internal arithmetic cross-checks do not replace the human independent recomputation specified in plan.md"}
    summary = {"script": "src/04_evaluate.py", "run_utc": datetime.now(timezone.utc).isoformat(),
               "random_state": 2910, "class_order": LABELS, "mapping": MAPPING,
               "unmapped_raw_labels": unknown, "raw_label_counts": dict(Counter(truth_label for truth_label in merged[RAW_TARGET])),
               "merge_counts": {"predictions": len(predictions), "ground_truth": len(targets), "inputs": len(inputs),
                                "after_target_merge": merged_count, "after_input_merge": merged_count,
                                "excluded_missing_targets": len(exclusions), "scored_rows": len(merged), "unmatched": 0},
               "exclusions": exclusion_report,
               "overall": overall, "per_class": per_class, "majority_class_baseline": baseline,
               "ambiguity_groups": ambiguity, "by_flight_phase": by_phase, "by_flight_conditions": by_conditions,
               "confusion_matrix": {"rows": "true_problem", "columns": "predicted_problem", "labels": LABELS, "counts": matrix.tolist()},
               "conventions": {"undefined_class_metrics": 0, "empty_group_accuracy": None,
                               "macro_f1": "Unweighted mean across all five fixed classes",
                               "weighted_f1": "Class F1 weighted by mapped true-label support",
                               "grouping": "Exact original strings; blanks grouped as Missing; multi-phase strings not exploded",
                               "ambiguous": "Literal uppercase standalone AMBIGUOUS in rationale; independent of raw expert Ambiguous label",
                               "unknown_labels": "Print and record unexpected nonempty labels, mapping them to Other; exclude only the two specifically authorized missing-label reports",
                               "rounding": "JSON retains full floating-point precision; text uses two decimal percentage points",
                               "inference": "Descriptive agreement with expert labels, not causal inference or a claim of ground-truth infallibility"},
               "source_sha256": hashes, "verification": verification,
               "software_versions": {"python": platform.python_version(), "pandas": pd.__version__,
                                     "numpy": np.__version__, "openpyxl": openpyxl.__version__, "Pillow": pillow_version},
               "metric_implementation": "Direct standard confusion-count formulas with pandas crosstab cross-check; no scikit-learn dependency",
               "model_calls": 0}
    provenance = results / "classification_logs/run_metadata.json"
    if provenance.exists():
        summary["classification_provenance"] = json.loads(provenance.read_text(encoding="utf-8"))
    results.mkdir(exist_ok=True)
    export_errors(errors, results / "misclassified_cases.xlsx")
    heatmap(matrix, results / "confusion_matrix.png")
    require(all(sha256(path) == hashes[name] for name, path in paths.items()), "A source workbook changed during evaluation")
    lines = ["ASRS final evaluation", "Generated by src/04_evaluate.py", f"Run UTC: {summary['run_utc']}",
             "", "Input and merge counts", json.dumps(summary["merge_counts"], indent=2),
             "", "User-authorized scoring exclusions", json.dumps(exclusion_report, indent=2),
             "", "Unexpected/unmapped raw labels (fallback Other): " + json.dumps(unknown, ensure_ascii=False),
             "", "Overall performance", f"Correct: {overall['correct']}/{overall['n']}", f"Errors: {overall['errors']}",
             f"Accuracy: {percent(overall['accuracy'])}", f"Error rate: {percent(overall['error_rate'])}",
             f"Macro F1: {overall['macro_f1']:.6f} ({percent(overall['macro_f1'])})",
             f"Weighted F1: {overall['weighted_f1']:.6f} ({percent(overall['weighted_f1'])})",
             f"Majority-class baseline ({majority}): {percent(baseline['accuracy'])}",
             "", "Per-class performance", "Class | Precision | Recall | F1 | Support | Errors (false negatives)"]
    for label, row in per_class.items():
        lines.append(f"{label} | {percent(row['precision'])} | {percent(row['recall'])} | {percent(row['f1'])} | {row['support']} | {row['false_negatives']}")
    for name, groups in [("Rationale ambiguity", ambiguity), ("Flight phase", by_phase), ("Flight conditions", by_conditions)]:
        lines += ["", name, "Group | N | Correct | Errors | Accuracy | Error rate"]
        for name, row in groups.items():
            lines.append(f"{name} | {row['n']} | {row['correct']} | {row['errors']} | {percent(row['accuracy'])} | {percent(row['error_rate'])}")
    lines += ["", "Confusion matrix: rows=true, columns=predicted; " + ", ".join(LABELS),
              cross.to_string(), "", "Mapping", json.dumps(MAPPING, indent=2), "", "Conventions", json.dumps(summary["conventions"], indent=2),
              "", "Validation", json.dumps(verification, indent=2), "", "Source SHA-256", json.dumps(hashes, indent=2)]
    (results / "evaluation_metrics.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (results / "evaluation_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    status = {"script": "src/04_evaluate.py", "status": "complete", "evaluated": True,
              "merged_rows": merged_count, "scored_rows": len(merged), "exclusions": exclusion_report,
              "prediction_lock_hash_matches": True, "source_hashes_unchanged": True,
              "summary": "results/evaluation_summary.json"}
    (results / "evaluation_status.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    choices_path = results / "analysis_choices.md"
    heading = "## Final evaluation (src/04_evaluate.py)"
    previous = choices_path.read_text(encoding="utf-8") if choices_path.exists() else "# Analysis choices\n"
    if heading not in previous:
        choices = [heading, "", "Approved by user; implemented by agent:",
                   "- Evaluate locked predictions only after verifying their saved SHA-256; no model calls or relabeling.",
                   "- One-to-one outer merges require identical identifier sets; no imputing targets. Exclude only ACNs 1202315 and 1233727 from scoring due to blank expert labels, as subsequently authorized by the user; retain their predictions and log the exclusions in results/evaluation_exclusions.csv.",
                   "- Preserve raw target strings and apply the exact plan mapping; print unexpected nonempty labels and map them to Other.",
                   "- Macro F1 uses the fixed codebook class list; undefined class metrics are zero and empty-group accuracy is unavailable.",
                   "- Detect rationale ambiguity using the standalone uppercase AMBIGUOUS marker, independently of expert Ambiguous labels.",
                   "- Context breakdowns retain combined phase strings and group blank fields as Missing.",
                   "- Baseline uses the most frequent mapped label in the evaluated sample and is explicitly descriptive.",
                   "- Use direct metric formulas and an independent crosstab cross-check because scikit-learn is unavailable; draw the count heatmap using bundled Pillow because Matplotlib is unavailable.",
                   "- Preserve complete error text in the workbook; long narratives can require cell expansion or formula-bar inspection.",
                   "- All reported evaluation numbers originate in results/evaluation_summary.json and results/evaluation_metrics.txt, generated by src/04_evaluate.py."]
        choices_path.write_text(previous.rstrip() + "\n\n" + "\n".join(choices) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines[lines.index("Overall performance"):lines.index("Rationale ambiguity")]))
    print("\nEvaluation outputs saved. Locked predictions and source workbooks are unchanged.")


if __name__ == "__main__":
    main()
