from pathlib import Path
import pandas as pd

files = sorted(Path("final_all").glob("*_audit.xlsx"))
print(f"Found {len(files)} audit files")

rows = []
for p in files:
    df = pd.read_excel(p, sheet_name="PAR_Audit", keep_default_na=False)
    decisions = df["decision"].value_counts().to_dict() if "decision" in df.columns else {}
    states = df["state"].value_counts().to_dict() if "state" in df.columns else {}
    merges = int(df["source_row"].astype(str).str.contains(r"\+").sum()) if "source_row" in df.columns else 0
    empty_txt = int((df["verbatim_corrige"].astype(str).str.strip() == "").sum()) if "verbatim_corrige" in df.columns else 0
    rows.append({
        "file": p.name,
        "rows": len(df),
        "merges": merges,
        "empty_txt": empty_txt,
        "states": states,
        "decisions": decisions,
    })

out = pd.DataFrame(rows)
print(out.to_string(index=False))
print("Total PAR_Audit rows:", out["rows"].sum())
print("Total merged rows (+):", out["merges"].sum())
print("Total empty verbatim_corrige:", out["empty_txt"].sum())
