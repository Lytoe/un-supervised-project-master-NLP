"""Run MDD.py on the audit files and report results WITH and WITHOUT low-data speakers.

    python run_mdd_renamed.py final_renamed

Needs MDD.py (the 02_compute_mdd script) in the same folder; MDD.py is not changed.
Low data = mdd_eligible is False (fewer than MIN_UNITS units with arcs, or fewer than MIN_ARCS arcs).
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import mannwhitneyu

import MDD as m

COMPARE = ["mdd_pooled", "mlu_c", "arc_yield", "token_retention",
           "mdd_incl_flawed", "mlu_c_incl_flawed"]


def compare_groups(speakers):
    rows = []
    sets = [("all_speakers", speakers), ("without_low_data", speakers[~speakers["low_data"]])]
    for label, part in sets:
        for metric in COMPARE:
            hc, pdg = (pd.to_numeric(part.loc[part["group"] == g, metric], errors="coerce").dropna()
                       for g in ("HC", "PD"))
            row = {"set": label, "metric": metric, "n_HC": len(hc), "n_PD": len(pdg),
                   "mean_HC": hc.mean(), "sd_HC": hc.std(), "median_HC": hc.median(),
                   "mean_PD": pdg.mean(), "sd_PD": pdg.std(), "median_PD": pdg.median()}
            if len(hc) and len(pdg):
                u, p = mannwhitneyu(pdg, hc, alternative="two-sided")
                row.update(U_PD=u, p_value=p, rank_biserial=2 * u / (len(pdg) * len(hc)) - 1)
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    parser.add_argument("--out", default="mdd_results")
    parser.add_argument("--model", default="en_core_web_trf")
    args = parser.parse_args()

    files = sorted(f for f in Path(args.folder).glob("*_audit.xlsx") if not f.name.startswith("~$"))
    if not files:
        sys.exit(f"No *_audit.xlsx files in {args.folder}")
    # ID, group and scores come from names like ID02_pd_2_0_0_audit.xlsx
    info = []
    for path in files:
        match = re.match(r"(ID\d+)_?(hc|pd)_(\d)_(\d)_(\d)_audit$", path.stem, re.IGNORECASE)
        if not match:
            sys.exit(f"Unexpected file name: {path.name}")
        real_id, group, hy, ii5, iii18 = match.groups()
        info.append({"speaker_id": real_id.upper(), "real_id": real_id.upper(), "group": group.upper(),
                     "hoehn_yahr": int(hy), "updrs_ii_5": int(ii5), "updrs_iii_18": int(iii18)})
    groups = pd.DataFrame(info).drop_duplicates("speaker_id")

    nlp = m.spacy.load(args.model)
    speakers, units, errors = [], [], []
    for path in files:
        print(path.name)
        try:
            _, rows = m.process_file(nlp, path)
            sid = path.stem.split("_")[0][:4].upper()
            for row in rows:
                row["speaker_id"] = sid
            if any(s["speaker_id"] == sid for s in speakers):
                raise ValueError(f"duplicate speaker {sid}")
            speakers.append(m.speaker_metrics(sid, rows))
            units += rows
        except Exception as exc:
            print(f"  ERROR: {exc}")
            errors.append({"file": path.name, "error": str(exc)})
    if not speakers:
        sys.exit("No file could be processed.")

    speakers = pd.DataFrame(speakers).merge(groups, on="speaker_id", how="left", validate="one_to_one")
    speakers["low_data"] = ~speakers["mdd_eligible"].astype(bool)
    first = ["speaker_id", "real_id", "group", "low_data"]
    speakers = speakers[first + [c for c in speakers.columns if c not in first]]
    units = pd.DataFrame(units).merge(groups[["speaker_id", "real_id", "group"]],
                                      on="speaker_id", how="left")
    units = units[first[:3] + [c for c in units.columns if c not in first[:3]]]

    states = pd.crosstab(units.loc[units["speaker"] == "PAR", "speaker_id"],
                         units.loc[units["speaker"] == "PAR", "state"], margins=True).reset_index()
    comparison = compare_groups(speakers)
    sheets = {"All_speakers": speakers,
              "Without_low_data": speakers[~speakers["low_data"]],
              "HC_vs_PD": comparison,
              "Summary": m.summarise(speakers, True),
              "State_counts": states,
              "Units": units,
              "Settings": pd.DataFrame([("spaCy", m.spacy.__version__),
                                        ("model", f"{args.model} {nlp.meta['version']}"),
                                        ("MIN_UNITS", m.MIN_UNITS), ("MIN_ARCS", m.MIN_ARCS),
                                        ("states counted", ", ".join(sorted(m.COUNTED_STATES)))],
                                       columns=["setting", "value"])}
    if errors:
        sheets["Errors"] = pd.DataFrame(errors)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    speakers.to_csv(out / "speaker_metrics.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(out / "mdd_results.xlsx", engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            m.style(writer.sheets[name])

    print("\nPAR rows by state (all speakers):")
    print(states.iloc[-1].to_string())
    print("\nLow-data speakers:", speakers.loc[speakers["low_data"], "real_id"].tolist())
    print(comparison[["set", "metric", "n_HC", "n_PD", "mean_HC", "mean_PD"]].to_string(index=False))
    print(f"\n{len(speakers)} speakers done, {len(errors)} files failed. Results in {out.resolve()}")


if __name__ == "__main__":
    main()