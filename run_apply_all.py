from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location("v4_b2", "03_verify_cunit_v4_batch2.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

src = Path("all_reviewed")
dst = Path("final_all")
dst.mkdir(exist_ok=True)

files = sorted(p for p in src.rglob("*_review.xlsx") if not p.name.startswith("~$"))
ok, skipped = 0, 0

for p in files:
    table, problems = mod.apply_file(p)
    if problems:
        skipped += 1
        print(f"[SKIP] {p.name}: " + " | ".join(problems))
        continue
    out = dst / f"{p.stem.removesuffix('_review')}_audit.xlsx"
    mod.save(out, {"PAR_Audit": table})
    ok += 1
    print(f"[OK] {p.name} -> {out.name} ({len(table)} rows)")

print(f"\nDone: {ok} OK, {skipped} SKIPPED, {len(files)} total")
