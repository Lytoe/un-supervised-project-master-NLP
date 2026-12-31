from pathlib import Path
import pandas as pd

REVIEW_DIR = Path(r".\all_reviewed")

file_rows = []
transition_rows = []

for xlsx_path in sorted(REVIEW_DIR.rglob("*_review.xlsx")):
    df = pd.read_excel(xlsx_path, sheet_name="Review")
    state = df["state"].fillna("(blank)").astype(str).str.strip()
    decision = df["decision"].fillna("(blank)").astype(str).str.strip()
    mdd_edited = df["mdd_text"].notna() & (df["mdd_text"].astype(str).str.strip() != "")

    total = len(df)
    flawed = int((state == "flawed").sum())
    correct = int((state == "correct").sum())
    interjection = int((state == "interjection").sum())

    file_rows.append({
        "file": xlsx_path.name,
        "review_rows": total,
        "state_correct": correct,
        "state_flawed": flawed,
        "state_interjection": interjection,
        "state_other": total - (flawed + correct + interjection),
        "flawed_pct": round(flawed / total * 100, 1) if total else 0.0,
        "dec_ok": int((decision == "ok").sum()),
        "dec_m": int((decision == "m").sum()),
        "dec_s": int((decision == "s").sum()),
        "dec_x": int((decision == "x").sum()),
        "dec_inv": int((decision == "inv").sum()),
        "dec_blank": int((decision == "(blank)").sum()),
        "dec_other": int((~decision.isin(["ok", "m", "s", "x", "inv", "(blank)"])).sum()),
        "mdd_text_filled": int(mdd_edited.sum()),
    })

    ct = (
        pd.DataFrame({"state": state, "decision": decision})
        .value_counts()
        .reset_index(name="count")
    )
    ct.insert(0, "file", xlsx_path.name)
    transition_rows.append(ct)

summary_df = pd.DataFrame(file_rows)
trans_df = pd.concat(transition_rows, ignore_index=True) if transition_rows else pd.DataFrame()

summary_df.to_csv("triage_summary_by_file.csv", index=False)
trans_df.to_csv("triage_transitions_by_file.csv", index=False)

totals = summary_df.drop(columns=["file", "flawed_pct"]).sum(numeric_only=True)
print("=== ALL FILES TOTAL ===")
print(totals.to_string())

if not trans_df.empty:
    print("\n=== STATE -> DECISION (ALL FILES) ===")
    print(trans_df.groupby(["state", "decision"])["count"].sum().unstack(fill_value=0))


    