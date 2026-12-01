"""Validate semantic batch outputs, export predictions, and round-trip check."""
from pathlib import Path
import argparse
import hashlib
import json
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
LABELS = {"Human Factors", "Aircraft", "Weather", "Procedure", "Other"}
COLS = ["acn_num_ACN", "predicted_problem", "rationale"]

def check_batch(number):
    logs = ROOT / "results/classification_logs"
    source = json.loads((logs / f"batch_{number:02d}_input.json").read_text(encoding="utf-8"))
    output = json.loads((logs / f"batch_{number:02d}_output.json").read_text(encoding="utf-8"))
    assert source["batch"] == output["batch"] == number
    records = output["records"]
    assert len(records) == 25
    assert [r["acn_num_ACN"] for r in records] == [r["acn_num_ACN"] for r in source["records"]]
    for row in records:
        assert list(row) == COLS
        assert row["predicted_problem"] in LABELS
        assert isinstance(row["rationale"], str) and row["rationale"].strip()
        assert "\n" not in row["rationale"]
    report = {"script": "src/03_validate_predictions.py", "batch": number, "rows": 25,
              "ids_match_expected_order": True, "labels_valid": True, "rationales_present": True}
    (logs / f"batch_{number:02d}_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Batch {number}: 25 expected rows, labels and rationales validated.")
    return records

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-batch", type=int)
    args = parser.parse_args()
    if args.check_batch is not None:
        check_batch(args.check_batch)
        return
    records = []
    for number in range(1, 9):
        records.extend(check_batch(number))
    predictions = pd.DataFrame(records, columns=COLS)
    source_path = ROOT / "data/derived/test_200_input.xlsx"
    source = pd.read_excel(source_path, engine="openpyxl")
    inspection = json.loads((ROOT / "results/input_inspection.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == inspection["input_sha256"]
    expected = source[COLS[0]].sort_values(kind="stable").astype(int).tolist()
    assert len(predictions) == 200 and predictions[COLS[0]].is_unique
    assert predictions[COLS[0]].tolist() == expected
    output_path = ROOT / "data/derived/predictions_200.xlsx"
    predictions.to_excel(output_path, index=False, engine="openpyxl", sheet_name="Predictions")
    book = load_workbook(output_path)
    sheet = book.active
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    for col, width in {"A": 19, "B": 24, "C": 110}.items():
        sheet.column_dimensions[col].width = width
    sheet.row_dimensions[1].height = 24
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="334155")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in sheet.iter_rows(min_row=2):
        sheet.row_dimensions[row[0].row].height = 36
        for cell in row:
            cell.font = Font(name="Arial", size=10, color="202020")
            cell.alignment = Alignment(vertical="center", wrap_text=True,
                                       horizontal="right" if cell.column == 1 else "left")
        row[0].number_format = "0"
    book.save(output_path)
    book.close()
    reopened = pd.read_excel(output_path, engine="openpyxl", keep_default_na=False)
    pd.testing.assert_frame_equal(predictions, reopened)
    assert list(reopened) == COLS
    examples = pd.read_excel(ROOT / "data/derived/codebook_example.xlsx", usecols=[COLS[0]], engine="openpyxl")
    assert not reopened[COLS[0]].isin(examples[COLS[0]]).any()
    raw_ids = pd.read_excel(ROOT / "data/raw/asrs_clean_raw.xlsx", usecols=[COLS[0]], engine="openpyxl")
    eligible_ids = raw_ids.loc[~raw_ids[COLS[0]].isin(examples[COLS[0]])]
    print(f"Rows after independent example exclusion: {len(eligible_ids)}; reason: reproduce seed-2910 sample using identifiers only")
    reproduced = eligible_ids.sample(n=200, random_state=2910).sort_values(COLS[0], kind="stable")
    print(f"Rows after independent sample selection: {len(reproduced)}; reason: verify the original seed-2910 draw")
    assert reproduced[COLS[0]].astype(int).tolist() == expected
    split = json.loads((ROOT / "results/split_validation.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((ROOT / "data/raw/asrs_clean_raw.xlsx").read_bytes()).hexdigest() == split["raw_sha256_before_and_after"]
    report = {"script": "src/03_validate_predictions.py", "rows": len(reopened), "columns": COLS,
              "batches": 8, "batch_size": 25, "random_state": 2910,
              "exact_identifier_coverage": True, "ascending_order": True, "duplicate_ids": 0,
              "missing_predictions": 0, "missing_rationales": 0, "invalid_labels": 0,
              "example_overlap": 0, "round_trip_equal": True, "input_hash_unchanged": True,
              "sample_reproduced_using_ids_only": True,
              "raw_hash_unchanged": True, "ground_truth_inspected": False, "evaluation_performed": False,
              "label_counts": reopened["predicted_problem"].value_counts().to_dict(),
              "ambiguous_rows": int(reopened["rationale"].str.contains("AMBIGUOUS", regex=False).sum()),
              "predictions_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest()}
    (ROOT / "results/prediction_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
