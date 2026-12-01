"""Seeded input sample; blind transfer of held-out targets (never displayed)."""
from pathlib import Path
import hashlib
import json
import random
import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
SEED = 2910
ID = "acn_num_ACN"
INPUTS = [ID, "Aircraft 1.9_Flight Phase", "Environment_Flight Conditions",
          "Report 1.2_Synopsis", "Report 1_Narrative"]
TARGETS = ["Assessments.1_Primary Problem", "Assessments_Contributing Factors / Situations"]

def main():
    random.seed(SEED)
    np.random.seed(SEED)
    derived, results = ROOT / "data/derived", ROOT / "results"
    results.mkdir(exist_ok=True)
    source = ROOT / "data/raw/asrs_clean_raw.xlsx"
    raw_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    inputs = pd.read_excel(source, usecols=INPUTS, engine="openpyxl")[INPUTS]
    examples = pd.read_excel(derived / "codebook_example.xlsx", usecols=[ID], engine="openpyxl")
    assert inputs[ID].notna().all() and inputs[ID].is_unique, "Invalid raw identifiers"
    assert examples[ID].notna().all() and examples[ID].is_unique, "Invalid example identifiers"
    assert examples[ID].isin(inputs[ID]).all(), "Example identifiers absent from raw source"
    eligible = inputs.loc[~inputs[ID].isin(examples[ID])]
    print(f"Rows after example exclusion: {len(eligible)}; reason: exclude all {len(examples)} example IDs")
    selected = eligible.sample(n=200, random_state=SEED).sort_values(ID, kind="stable")
    print(f"Rows after sample selection: {len(selected)}; reason: fixed test sample, random_state={SEED}")
    assert len(selected) == 200 and not selected[ID].isin(examples[ID]).any()
    selected.to_excel(derived / "test_200_input.xlsx", index=False, engine="openpyxl")

    # Targets are transferred opaquely into the held-out file. No target value is
    # printed, summarized, branched on, logged, or exposed to the classifier.
    source_book = load_workbook(source, read_only=True, data_only=True)
    sheet = source_book.active
    headers = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
    target_positions = [headers.index(name) for name in TARGETS]
    selected_positions = {int(index) + 2: int(acn) for index, acn in selected[ID].items()}
    opaque_rows = {}
    for excel_row, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if excel_row in selected_positions:
            opaque_rows[selected_positions[excel_row]] = [values[pos] for pos in target_positions]
    held_out = Workbook()
    held_out.active.title = "Ground truth"
    held_out.active.append([ID] + TARGETS)
    for acn in selected[ID]:
        held_out.active.append([int(acn)] + opaque_rows[int(acn)])
    held_out.save(derived / "ground_truth_200.xlsx")
    source_book.close()
    del opaque_rows, held_out
    assert hashlib.sha256(source.read_bytes()).hexdigest() == raw_hash, "Raw source changed"
    report = {"script": "src/01_prepare_splits.py", "random_state": SEED,
              "raw_sha256_before_and_after": raw_hash, "raw_rows": len(inputs),
              "example_rows": len(examples), "eligible_rows": len(eligible),
              "sample_rows": len(selected), "example_overlap": 0,
              "selected_ids_ascending": selected[ID].astype(int).tolist(),
              "excluded_example_ids": examples[ID].astype(int).tolist(),
              "target_handling": "Blind copy only; no target content printed or inspected"}
    (results / "split_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Split validation saved; targets copied without disclosure; raw hash unchanged.")

if __name__ == "__main__":
    main()
