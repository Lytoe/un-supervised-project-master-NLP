"""C-unit review helper. It flags and proposes; YOU decide.

    python 01_verify_cunits_v4.py flag    # input_csvs/  -> review/*_review.xlsx
    (fill the 'decision' column in Excel; edit 'mdd_text' where needed)
    python 01_verify_cunits_v4.py apply   # review/      -> final/*_audit.xlsx (for 02_compute_mdd.py)

decision:  ok = keep as a C-unit      m = merge into the PAR unit above
           x  = exclude               s = split (put / in mdd_text at the split point)
           inv = the speaker is really the interviewer
Blank is accepted only for unflagged rows (= ok) and backchannels (= x).
"""
import argparse, re, sys
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
import spacy
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

SPK, TXT = "locuteur_pfv", "verbatim_corrige"
ANNOTATORS = [("locuteur_j", "enonce_corrige_j"), ("locuteur_t", "enonce_corrige_t")]
BACKCHANNELS = {"ok", "okay", "yeah", "yes", "yep", "no", "nope", "mm", "mhm", "hmm",
                "oh", "ah", "right", "sure", "alright", "great", "thanks", "thank", "you"}
FILLERS = {"uh", "um", "uhm", "er", "erm", "eh"}
LEGIT_DOUBLES = {"very", "really", "so", "had", "that", "no", "many", "much"}
COORD = {"and", "but", "so", "or"}
DEPENDENT = {"because", "although", "though", "if", "when", "while", "since", "unless",
             "until", "whether", "which", "where", "who", "whose", "whom", "whenever"}
DANGLING = {"and", "but", "or", "so", "the", "a", "an", "to", "my", "should", "would", "could"}
SUBJECTS = {"nsubj", "nsubjpass", "expl", "csubj", "csubjpass"}
QUESTION = re.compile(r"\?|^(so )?(what|where|when|who|why|how|which|do|does|did|can|could|would|"
                      r"are|is|have|has)\b|\b(would you|can you|could you|do you|tell me|maybe you can)\b")


def words(text):
    text = "" if pd.isna(text) else str(text).lower().replace("\u2019", "'")
    return re.findall(r"[\w']+", text)


def drop_repeats(text):
    """Remove fillers and immediately repeated chunks of 1-4 words."""
    toks = [t for t in str(text).split() if t.lower().strip(".,?!") not in FILLERS]
    key = lambda part: [t.lower().strip(".,?!") for t in part]
    i = 0
    while i < len(toks):
        for n in (4, 3, 2, 1):
            a, b = key(toks[i:i + n]), key(toks[i + n:i + 2 * n])
            if len(b) == n and a == b and not (n == 1 and a[0] in LEGIT_DOUBLES):
                del toks[i:i + n]
                break
        else:
            i += 1
    return " ".join(toks)


def parse_flags(nlp, text):
    """Grammar-based flags for one row."""
    low = re.sub(r"\b[A-Z]{2,}\b", lambda m: m.group(0).capitalize(), text)
    doc = nlp(low)
    toks = [t for t in doc if not (t.is_punct or t.is_space)]
    while toks and toks[0].lower_ in {"well", "okay", "ok", "oh", "yeah"}:
        toks = toks[1:]
    if not toks:
        return []
    flags = []
    first = next((t for t in toks if t.lower_ not in COORD | {"then"}), toks[0])
    if first.lower_ in DEPENDENT and first.head.dep_ == "ROOT" and "?" not in text:
        flags.append("DEPENDENT_CLAUSE")
    finite = any("Fin" in t.morph.get("VerbForm") for t in toks)
    if not finite:
        flags.append("NO_FINITE_VERB")
    if toks[-1].lower_ in DANGLING or any(t.dep_ == "ROOT" and t.tag_ == "MD" for t in toks):
        flags.append("UNFINISHED")
    for t in toks:
        has_subj = any(c.dep_ in SUBJECTS for c in t.children)
        aux_fin = any("Fin" in x.morph.get("VerbForm") for x in [t, *t.children]
                      if x is t or x.dep_ in {"aux", "auxpass"})
        if t.dep_ in {"conj", "parataxis"} and t.head.dep_ == "ROOT" and has_subj and aux_fin \
                and any(c.dep_ in SUBJECTS for c in t.head.children):
            flags.append("TWO_MAIN_CLAUSES")
            break
    return flags


def annotator_rows(df, cols):
    out = []
    for spk, txt in ANNOTATORS:
        if spk in cols and txt in cols:
            out.append([(str(r[cols[spk]]).strip().upper(), words(r[cols[txt]]))
                        for _, r in df.iterrows() if words(r[cols[txt]])])
    return out


def speaker_conflict(w, annotators):
    """True if every annotator labelled the closest matching line INV."""
    if len(w) < 4 or not annotators:
        return False
    for rows in annotators:
        score, label = max((SequenceMatcher(None, w, other).ratio(), lab) for lab, other in rows)
        if score < 0.75 or label != "INV":
            return False
    return True


def missing_lines(annotators, final_text):
    """PAR lines an annotator heard that are mostly absent from the merged column."""
    pairs = lambda w: set(zip(w, w[1:]))
    have = pairs(final_text)
    found = []
    for name, rows in zip("JT", annotators):
        for lab, w in rows:
            if lab.startswith("PAR") and len(w) >= 4 and len(pairs(w) & have) / len(pairs(w)) < 0.6:
                found.append({"annotator": name, "text": " ".join(w)})
    return pd.DataFrame(found, columns=["annotator", "text"])


def flag_file(nlp, path):
    df = pd.read_csv(path, encoding="utf-8-sig")
    cols = {str(c).strip().lower(): c for c in df.columns}
    if SPK not in cols or TXT not in cols:
        raise ValueError(f"needs columns {SPK} and {TXT}")
    annotators = annotator_rows(df, cols)
    rows, last_inv, last_speaker = [], "", ""
    for i, r in df.iterrows():
        spk = "" if pd.isna(r[cols[SPK]]) else str(r[cols[SPK]]).strip().upper()
        text = "" if pd.isna(r[cols[TXT]]) else str(r[cols[TXT]]).strip()
        if not text:
            continue
        if spk == "INV":
            last_inv = (last_inv + " " + text) if last_speaker == "INV" else text
            last_speaker = "INV"
            continue
        w, flags, state = words(text), [], "correct"
        after_question = last_speaker == "INV" and bool(QUESTION.search(last_inv.lower()))
        if spk != "PAR":
            flags.append("UNKNOWN_SPEAKER")
        cleaned = drop_repeats(text)
        if all(x in BACKCHANNELS | FILLERS | {"well"} for x in w):
            state = "interjection"
            if after_question:
                flags.append("POSSIBLE_ANSWER")
        else:
            flags += parse_flags(nlp, cleaned)
            if cleaned != " ".join(text.split()):
                flags.append("REPEAT_REMOVED")
            if speaker_conflict(w, annotators):
                flags.append("BOTH_ANNOTATORS_SAY_INV")
            if after_question and {"NO_FINITE_VERB", "UNFINISHED"} & set(flags):
                flags.append("POSSIBLE_ANSWER")
        rows.append({"source_row": i + 2, "previous_INV": last_inv if last_speaker == "INV" else "",
                     SPK: spk, TXT: text, "mdd_text": cleaned if cleaned != " ".join(text.split()) else "",
                     "state": state, "flags": flags})
        last_speaker = spk

    # compare each content row with the 3 before it: duplicates and restarts
    content = [r for r in rows if r["state"] != "interjection"]
    for k, cur in enumerate(content):
        for old in content[max(0, k - 3):k]:
            a, b = words(old[TXT]), words(cur[TXT])
            a, b = a[a[:1] != [] and a[0] in COORD:], b[b[:1] != [] and b[0] in COORD:]
            if len(a) < 3:
                continue
            if a == b:
                cur["flags"].append(f"DUPLICATE_OF_ROW_{old['source_row']}")
            elif b[:len(a)] == a:
                old["flags"].append(f"RESTARTED_IN_ROW_{cur['source_row']}")

    for r in rows:
        f = r["flags"]
        r["suggestion"] = ("x" if "UNFINISHED" in f else
                           "m" if "DEPENDENT_CLAUSE" in f else
                           "inv" if "BOTH_ANNOTATORS_SAY_INV" in f else
                           "x" if any(n.startswith("RESTARTED") for n in f) else
                           "s" if "TWO_MAIN_CLAUSES" in f else
                           "x" if r["state"] == "interjection" and not f else
                           "check" if f else "")
        if f and r["state"] == "correct" and f != ["REPEAT_REMOVED"]:
            r["state"] = "flawed"
        r["flags"] = ", ".join(f)
        r["decision"] = ""
    final_words = [x for t in df[cols[TXT]] for x in words(t)]
    return pd.DataFrame(rows), missing_lines(annotators, final_words)


def save(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            for row in ws.iter_rows():
                for cell in row:
                    cell.font = Font(name="Arial", bold=cell.row == 1)
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
            for col in ws.columns:
                head = col[0].value
                ws.column_dimensions[col[0].column_letter].width = \
                    45 if head in {TXT, "mdd_text", "previous_INV", "flags", "text"} else 14
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            if "flags" in table.columns and len(table):
                col = ws.cell(1, table.columns.get_loc("decision") + 1).column_letter
                dv = DataValidation(type="list", formula1='"ok,m,x,s,inv"', allow_blank=True)
                ws.add_data_validation(dv)
                dv.add(f"{col}2:{col}{len(table) + 1}")
                fill = PatternFill("solid", fgColor="FFC7CE")
                for i, flags in enumerate(table["flags"], start=2):
                    if flags:
                        for cell in ws[i]:
                            cell.fill = fill


def apply_file(path):
    df = pd.read_excel(path, sheet_name="Review", keep_default_na=False)
    units, problems = [], []
    for _, r in df.iterrows():
        d = str(r["decision"]).strip().lower()
        if not d:
            if r["state"] == "interjection" and not r["flags"]:
                d = "x"
            elif r["state"] == "correct":
                d = "ok"
            else:
                problems.append(f"row {r['source_row']}: no decision")
                continue
        text, mdd = str(r[TXT]).strip(), str(r["mdd_text"]).strip()
        base = {"source_row": str(r["source_row"]), SPK: "PAR", "decision": d}
        if d == "inv":
            continue
        elif d == "x":
            state = "interjection" if r["state"] == "interjection" else "flawed"
            units.append({**base, TXT: text, "mdd_text": mdd, "state": state})
        elif d == "ok":
            units.append({**base, TXT: text, "mdd_text": mdd, "state": "correct"})
        elif d == "s" and "/" in mdd:
            for part in filter(None, (p.strip() for p in mdd.split("/"))):
                units.append({**base, TXT: part, "mdd_text": "", "state": "correct"})
        elif d == "m":
            prev = next((u for u in reversed(units) if u["state"] == "correct"), None)
            if prev is None:
                problems.append(f"row {r['source_row']}: nothing above to merge into")
                continue
            joined = f"{prev['mdd_text'] or prev[TXT]} {mdd or text}"
            prev[TXT] = f"{prev[TXT]} {text}"
            prev["mdd_text"] = drop_repeats(joined)
            prev["source_row"] += f"+{r['source_row']}"
        else:
            problems.append(f"row {r['source_row']}: '{d}' not usable (s needs / in mdd_text)")
    return pd.DataFrame(units), problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["flag", "apply"])
    parser.add_argument("--model", default="en_core_web_trf")
    args = parser.parse_args()
    src, dst, pattern = (("input_csvs", "review", "*.csv") if args.step == "flag"
                         else ("review", "final", "*_review.xlsx"))
    files = sorted(f for f in Path(src).glob(pattern) if not f.name.startswith("~$"))
    if not files:
        sys.exit(f"No {pattern} files in {src}/")
    Path(dst).mkdir(exist_ok=True)
    nlp = spacy.load(args.model) if args.step == "flag" else None
    for path in files:
        try:
            if args.step == "flag":
                out = Path(dst) / f"{path.stem}_review.xlsx"
                if out.exists():
                    print(f"{out.name} exists, not overwritten (your decisions are safe)")
                    continue
                table, missing = flag_file(nlp, path)
                save(out, {"Review": table, "Possibly_missing": missing})
                print(f"{path.name}: {(table['flags'] != '').sum()} of {len(table)} rows to check, "
                      f"{len(missing)} possibly missing lines")
            else:
                table, problems = apply_file(path)
                if problems:
                    print(f"{path.name} NOT written:\n  " + "\n  ".join(problems))
                    continue
                save(Path(dst) / f"{path.stem.removesuffix('_review')}_audit.xlsx",
                     {"PAR_Audit": table})
                print(f"{path.name}: {len(table)} rows written")
        except Exception as exc:
            print(f"ERROR {path.name}: {exc}")


if __name__ == "__main__":
    main()