import csv
import re
import shutil
from pathlib import Path

corr_path = Path("correspondance.csv")
src_dir = Path("final_all")
dst_dir = Path("final_renamed")
dst_dir.mkdir(exist_ok=True)

mapping = {}
group_rows = []

with corr_path.open(encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        sid = row["identifiant"].strip().upper()
        orig = row["fichier_original"].strip()
        stem = Path(orig).stem
        mapping[sid] = stem

        m_grp = re.search(r"_(hc|pd)_|(\d+)(hc|pd)_", stem, re.IGNORECASE)
        grp = (m_grp.group(1) or m_grp.group(3)).upper() if m_grp else ""
        group_rows.append({
            "speaker_id": stem,
            "group": grp,
            "original_identifiant": sid,
            "fichier_original": orig,
            "sha256": row["sha256"].strip(),
        })

renamed = 0
for audit_path in sorted(src_dir.glob("*_audit.xlsx")):
    if audit_path.name.startswith("~$"):
        continue
    m = re.search(r"(S\d+)", audit_path.stem, re.IGNORECASE)
    if not m:
        print(f"[SKIP] No S### ID in {audit_path.name}")
        continue
    sid = m.group(1).upper()
    if sid not in mapping:
        print(f"[SKIP] {sid} not found in correspondance.csv ({audit_path.name})")
        continue
    out_name = f"{mapping[sid]}_audit.xlsx"
    shutil.copy2(audit_path, dst_dir / out_name)
    renamed += 1

with Path("groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=["speaker_id", "group", "original_identifiant", "fichier_original", "sha256"],
    )
    writer.writeheader()
    writer.writerows(group_rows)

print(f"Renamed/copied {renamed} files -> {dst_dir}")
print(f"Wrote groups.csv ({len(group_rows)} rows)")
