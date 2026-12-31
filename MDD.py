"""02_compute_mdd.py - speaker-level MDD, MLU-c and arc yield from reviewed C-unit audit files.

Usage:
    python 02_compute_mdd.py AUDIT_FOLDER [--out results] [--groups groups.csv]

Reads the PAR_Audit sheet of every *_audit.xlsx in AUDIT_FOLDER. One row = one C-unit.
Only rows whose speaker is PAR are used. A row is measured only if its state is correct (or FA,
false alarm). All other rows (flawed, interjection, ...) are left out of MDD and MLU-c, but their
tokens still count in total_PAR_tokens.

Optional PAR_Audit column mdd_text: a cleaned copy of the row (repetitions and false
starts deleted). If filled, it is measured instead of the original text, which stays untouched.

Optional groups.csv columns: speaker_id, group (PD/HC), plus any severity columns.
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import spacy
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

# ---------------- SETTINGS (report these in your methods section) ----------------
MIN_UNITS = 5          # units with >= 1 arc needed for mdd_eligible
MIN_ARCS = 25          # arcs needed for mdd_eligible
FILLERS = {"uh", "um", "uhm", "er", "erm", "eh"}   # removed before parsing
UNINTELLIGIBLE = {"xxx"}                           # removed before parsing
COUNTED_STATES = {"correct", "fa"}                 # states that enter MDD and MLU-c

SPEAKER_COLS = ["ppv_locuteur", "locuteur_pfv"]        # compared case-insensitively
TEXT_COLS = ["verbatim_corrige", "enonce_corrige_t"]

METRICS = ["mdd_pooled", "mlu_c", "arc_yield", "token_retention",
           "mdd_incl_flawed", "mlu_c_incl_flawed", "n_valid_arcs",
           "pct_correct", "pct_flawed", "pct_interjection", "pct_flawed_excl_interj"]


def pick_column(df, candidates, filename):
    lookup = {str(c).strip().lower(): c for c in df.columns}
    for name in candidates:
        if name in lookup:
            return lookup[name]
    raise ValueError(f"{filename}: none of {candidates} found. Columns: {list(df.columns)}")


def clean_text(raw):
    """Normalise transcription conventions. Returns (text, n_fillers, n_unintelligible)."""
    text = "" if pd.isna(raw) else str(raw)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    kept, n_fill, n_unint = [], 0, 0
    for word in text.split():
        bare = re.sub(r"[^\w']", "", word).lower()
        if bare in FILLERS:
            n_fill += 1
        elif bare in UNINTELLIGIBLE:
            n_unint += 1
        else:
            kept.append(word)
    # ALL-CAPS place names confuse the parser: HYDE PARK -> Hyde Park
    text = re.sub(r"\b[A-Z]{2,}(?:'[A-Z]+)?\b", lambda m: m.group(0).capitalize(), " ".join(kept))
    return text, n_fill, n_unint


def parse_as_one_unit(nlp, text):
    """Parse a row as ONE sentence, because the row is the C-unit."""
    doc = nlp.make_doc(text)
    for token in doc[1:]:
        token.is_sent_start = False
    for _, component in nlp.pipeline:
        doc = component(doc)
    return doc


def measure(nlp, text):
    """Token count and dependency distances, with punctuation removed from positions."""
    if not text:
        return 0, [], 0
    doc = parse_as_one_unit(nlp, text)
    words = [t for t in doc if not (t.is_punct or t.is_space)]
    position = {t.i: k for k, t in enumerate(words)}
    distances = [abs(position[t.i] - position[t.head.i])
                 for t in words if t.head.i != t.i and t.head.i in position]
    # unconstrained parse: more than one sentence suggests the row may need splitting
    n_sentences = sum(1 for s in nlp(text).sents if any(not (t.is_punct or t.is_space) for t in s))
    return len(words), distances, n_sentences


def process_file(nlp, path):
    df = pd.read_excel(path, sheet_name="PAR_Audit")
    speaker_col = pick_column(df, SPEAKER_COLS, path.name)
    text_col = pick_column(df, TEXT_COLS, path.name)
    state_col = pick_column(df, ["state"], path.name)
    match = re.search(r"S\d+", path.stem, re.IGNORECASE)
    speaker_id = match.group(0).upper() if match else path.stem
    mdd_col = next((c for c in df.columns if str(c).strip().lower() == "mdd_text"), None)

    units = []
    for index, row in df.iterrows():
        excel_row = index + 2
        speaker = "" if pd.isna(row[speaker_col]) else str(row[speaker_col]).strip().upper()
        state = "" if pd.isna(row[state_col]) else str(row[state_col]).strip().lower()
        raw = row[text_col]
        base = {"speaker_id": speaker_id, "file": path.name, "excel_row": excel_row,
                "speaker": speaker, "state": state, "raw_text": raw}

        if speaker != "PAR":
            if speaker == "" and not pd.isna(raw):
                print(f"  WARNING {path.name} row {excel_row}: text but no speaker label, skipped")
            units.append({**base, "used": False, "excluded_reason": "not_PAR"})
            continue

        text, n_fill, n_unint = clean_text(raw)
        n_maze = 0
        if mdd_col is not None and str(row[mdd_col]).strip() not in {"", "nan"}:
            edited = clean_text(row[mdd_col])[0]
            n_maze = max(len(text.split()) - len(edited.split()), 0)
            text = edited
        n_tokens, distances, n_sentences = measure(nlp, text)
        reason = ""
        if state not in COUNTED_STATES:
            reason = state or "no_state"
        elif n_tokens == 0:
            reason = "empty"
        if state not in COUNTED_STATES | {"flawed", "interjection"}:
            print(f"  NOTE {path.name} row {excel_row}: PAR row with state '{state}' is SKIPPED")

        units.append({**base, "parsed_text": text, "used": reason == "", "excluded_reason": reason,
                      "n_tokens": n_tokens, "n_arcs": len(distances), "sum_dd": sum(distances),
                      "unit_mdd": sum(distances) / len(distances) if distances else None,
                      "possible_split": n_sentences > 1,
                      "n_maze_words": n_maze, "n_fillers": n_fill, "n_unintelligible": n_unint})
    return speaker_id, units


def speaker_metrics(speaker_id, units):
    df = pd.DataFrame(units)
    par = df[df["speaker"] == "PAR"]
    if par.empty:
        return {"speaker_id": speaker_id, "file": df["file"].iloc[0], "mdd_eligible": False,
                "n_valid_arcs": 0}
    used = par[par["used"].astype(bool)]
    # sensitivity check: what the result would be if flawed rows were counted too
    incl = par[(par["used"].astype(bool) | (par["state"] == "flawed")) & (par["n_tokens"] > 0)]
    with_arcs = used[used["n_arcs"] > 0]

    def ratio(a, b):
        return a / b if b else None

    total_tokens = int(par["n_tokens"].sum())
    n_arcs = int(used["n_arcs"].sum())
    n_par = len(par)
    n_correct_state = int((par["state"] == "correct").sum())
    n_flawed_state = int((par["state"] == "flawed").sum())
    n_interj_state = int((par["state"] == "interjection").sum())
    n_attempted = n_correct_state + n_flawed_state

    return {
        "speaker_id": speaker_id,
        "file": par["file"].iloc[0],
        "mdd_pooled": ratio(used["sum_dd"].sum(), n_arcs),
        "n_valid_arcs": n_arcs,
        "mlu_c": ratio(used["n_tokens"].sum(), len(used)),
        "arc_yield": ratio(n_arcs, total_tokens),
        "token_retention": ratio(with_arcs["n_tokens"].sum(), total_tokens),
        "mdd_eligible": len(with_arcs) >= MIN_UNITS and n_arcs >= MIN_ARCS,
        "total_PAR_tokens": total_tokens,
        "n_PAR_rows": n_par,
        "n_units_used": len(used),
        "n_units_with_arcs": len(with_arcs),
        "n_one_word_units": int((used["n_tokens"] == 1).sum()),
        "n_interjections": int((par["excluded_reason"] == "interjection").sum()),
        "n_flawed_skipped": n_flawed_state,
        "pct_correct": ratio(n_correct_state, n_par) * 100 if n_par else None,
        "pct_flawed": ratio(n_flawed_state, n_par) * 100 if n_par else None,
        "pct_interjection": ratio(n_interj_state, n_par) * 100 if n_par else None,
        "pct_flawed_excl_interj": ratio(n_flawed_state, n_attempted) * 100 if n_attempted else None,
        "mdd_incl_flawed": ratio(incl["sum_dd"].sum(), incl["n_arcs"].sum()),
        "mlu_c_incl_flawed": ratio(incl["n_tokens"].sum(), len(incl)),
        "n_possible_splits": int(used["possible_split"].astype(bool).sum()),
        "n_maze_words_removed": int(par["n_maze_words"].sum()),
        "n_fillers_removed": int(par["n_fillers"].sum()),
        "n_unintelligible_removed": int(par["n_unintelligible"].sum()),
    }


def summarise(speakers, has_group):
    """Across-speaker statistics: each speaker counts once."""
    subsets = [("all", speakers), ("eligible", speakers[speakers["mdd_eligible"]])]
    if has_group:
        for group, part in speakers.groupby("group"):
            subsets += [(f"{group}_all", part), (f"{group}_eligible", part[part["mdd_eligible"]])]
    rows = []
    for label, part in subsets:
        for metric in METRICS:
            if metric not in part:
                continue
            values = pd.to_numeric(part[metric], errors="coerce").dropna()
            rows.append({"subset": label, "metric": metric, "n_speakers": len(values),
                         "mean": values.mean(), "sd": values.std(), "median": values.median(),
                         "min": values.min(), "max": values.max()})
    return pd.DataFrame(rows)


def style(worksheet):
    for row in worksheet.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial", bold=cell.row == 1)
            if cell.row == 1:
                cell.fill = PatternFill("solid", fgColor="D9E1F2")
            elif isinstance(cell.value, float):
                cell.number_format = "0.000"
    for i, column in enumerate(worksheet.iter_cols(), start=1):
        width = max(len(str(c.value)) if c.value is not None else 0 for c in column)
        worksheet.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 9), 60)
    worksheet.freeze_panes = "B2"
    worksheet.auto_filter.ref = worksheet.dimensions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    parser.add_argument("--out", default="mdd_results")
    parser.add_argument("--groups", help="CSV with speaker_id, group, optional severity columns")
    parser.add_argument("--model", default="en_core_web_trf")
    args = parser.parse_args()

    files = sorted(f for f in Path(args.folder).glob("*_audit.xlsx") if not f.name.startswith("~$"))
    if not files:
        sys.exit(f"No *_audit.xlsx files found in {args.folder}")

    nlp = spacy.load(args.model)
    speakers, all_units, errors, seen = [], [], [], {}
    for path in files:
        print(path.name)
        try:
            speaker_id, units = process_file(nlp, path)
            if speaker_id in seen:
                raise ValueError(f"duplicate speaker {speaker_id}, already read from {seen[speaker_id]}")
            metrics = speaker_metrics(speaker_id, units)
        except Exception as exc:          # one broken file must not stop the run
            print(f"  ERROR: {exc}")
            errors.append({"file": path.name, "error": str(exc)})
            continue
        seen[speaker_id] = path.name
        speakers.append(metrics)
        all_units += units

    if not speakers:
        sys.exit("No file could be processed.")
    speakers = pd.DataFrame(speakers)

    has_group = False
    if args.groups:
        groups = pd.read_csv(args.groups, sep=None, engine="python", encoding="utf-8-sig")
        groups["speaker_id"] = groups["speaker_id"].astype(str).str.strip().str.upper()
        speakers = speakers.merge(groups, on="speaker_id", how="left", validate="one_to_one")
        has_group = "group" in speakers
        missing = speakers.loc[speakers["group"].isna(), "speaker_id"].tolist() if has_group else []
        if missing:
            print(f"WARNING: no group for {missing}")

    settings = pd.DataFrame(
        [("spaCy", spacy.__version__), ("model", f"{args.model} {nlp.meta['version']}"),
         ("MIN_UNITS", MIN_UNITS), ("MIN_ARCS", MIN_ARCS),
         ("fillers removed", ", ".join(sorted(FILLERS))),
         ("unit", "one PAR_Audit row, parsed as one sentence"),
         ("states counted", ", ".join(sorted(COUNTED_STATES))),
         ("punctuation", "excluded from tokens and positions"),
         ("mdd_pooled", "sum of distances / number of arcs, per speaker"),
         ("arc_yield", "valid arcs / all PAR tokens (skipped rows included)"),
         ("token_retention", "tokens in units with >= 1 arc / all PAR tokens")],
        columns=["setting", "value"])

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    speakers.to_csv(out / "speaker_metrics.csv", index=False, encoding="utf-8-sig")
    sheets = {"Speakers": speakers, "Summary": summarise(speakers, has_group),
              "Units": pd.DataFrame(all_units), "Settings": settings}
    if errors:
        sheets["Errors"] = pd.DataFrame(errors)
    with pd.ExcelWriter(out / "mdd_results.xlsx", engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            style(writer.sheets[name])

    print(f"\n{len(speakers)} speakers done, {len(errors)} files failed. Results in {out.resolve()}")


if __name__ == "__main__":
    main()