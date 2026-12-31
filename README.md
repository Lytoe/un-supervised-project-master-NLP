# Unsupervised NLP Project — C-Unit Verification & Dependency Distance Analysis

This repository contains my individual contribution to our M1 group project in Natural Language Processing: C-unit segmentation verification, triage summary statistics, and Mean Dependency Distance (MDD) analysis comparing healthy controls (HC) and speakers with Parkinson's disease (PD).

## Repository Contents

### Scripts
- `rename_audits.py` — Standardizes and renames audit files.
- `run_apply_all.py` — Applies triage/verification decisions across files.
- `run_mdd_renamed.py` — Runs the MDD computation pipeline on the renamed files.
- `triage_stats.py` — Generates summary and transition statistics from triage files.

### Outputs
- `mdd_results/speaker_metrics.csv` — Per-speaker MDD and unit metrics.
- `triage_stats/triage_summary_by_file.csv` — Triage decision counts summarized by file.
- `triage_stats/triage_transitions_by_file.csv` — Triage transition statistics by file.

## Data and Annotation

The data comprised 36 anonymised transcripts (21 healthy controls, HC; 15 speakers with Parkinson's disease, PD). Each transcript was annotated independently by two annotators. A third annotator merged the two versions, resolved disagreements, and made the final decision for each file.

## C-Unit Verification

The C-unit was adopted as the unit of segmentation, as agreed by the research team before the annotation guidelines were drafted. Only participant speech was analysed. Each line was manually reviewed and assigned a decision code: retain, merge, split, exclude, or reassign to the interviewer. Repetitions, false starts, and abandoned phrases within otherwise valid units were removed in a separate text field, leaving the original transcription intact. Interjections, backchannels, and utterances that could not be aligned with the C-unit criteria were excluded from the MDD calculation.

A preliminary descriptive analysis then examined how each speaker's utterances aligned with C-unit segmentation before the final dataset was prepared.

## Dependency Distance

Mean dependency distance (MDD) was computed per speaker using spaCy (`en_core_web_trf`), treating each C-unit as one sentence. Punctuation, fillers, and unintelligible segments were not counted. Analyses were run both with all speakers and without the two who provided insufficient data (ID31 and ID35).

## Preliminary Findings

Of 888 participant units in the current dataset, 610 entered the primary analysis. Contrary to our prediction, MDD was not lower in the PD group, and no clear association with disease stage was observed. Given the modest sample, these findings should be regarded as exploratory and do not establish that the groups are equivalent.

### Table 1. C-unit verification: decision codes

| Decision | HC | PD | Total | % of all lines |
| :--- | :---: | :---: | :---: | :---: |
| Retain (`ok`) | 322 | 239 | 561 | 59.0% |
| Merge (`m`) | 51 | 24 | 75 | 7.9% |
| Split (`s`) | 15 | 6 | 21 | 2.2% |
| Exclude (`x`) | 177 | 100 | 277 | 29.1% |
| Interviewer line (`inv`) | 3 | 8 | 11 | 1.2% |
| No code assigned | 1 | 5 | 6 | 0.6% |
| **Total** | **569** | **382** | **951** | **100.0%** |

*Counts from the triage files, before the merge and split decisions were applied.*

### Table 2. Participant units after verification

| Status | HC | PD | Total | % of all units |
| :--- | :---: | :---: | :---: | :---: |
| Entered MDD analysis | 352 | 258 | 610 | 68.7% |
| Flawed (not in MDD) | 96 | 63 | 159 | 17.9% |
| Interjection (not in MDD) | 81 | 38 | 119 | 13.4% |
| **Total** | **529** | **359** | **888** | **100.0%** |

*Current results file. The primary analysis uses retained units only.*

### Table 3. Dependency distance and unit length by group

| Measure and set | HC n | HC mean | HC SD | PD n | PD mean | PD SD | U (PD) | p |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| MDD: All speakers | 21 | 1.96 | 0.28 | 15 | 2.01 | 0.24 | 196 | 0.223 |
| MLU-c: All speakers | 21 | 9.69 | 3.25 | 15 | 9.51 | 2.56 | 163 | 0.873 |
| MDD: Without low data | 19 | 2.01 | 0.24 | 15 | 2.01 | 0.24 | 168 | 0.386 |
| MLU-c: Without low data | 19 | 10.24 | 2.88 | 15 | 9.51 | 2.56 | 134 | 0.781 |

*U and two-sided Mann-Whitney p are copied from the `HC_vs_PD` results sheet. Low data: ID31 and ID35.*

### Table 4. Preliminary findings within the PD group, by disease stage

| Stage | n | Mean MDD | Median MDD | Mean MLU-c |
| :--- | :---: | :---: | :---: | :---: |
| H&Y 2 | 8 | 2.02 | 2.04 | 9.54 |
| H&Y 3 | 6 | 1.98 | 2.10 | 9.43 |
| H&Y 4 | 1 | 2.05 | 2.05 | 9.78 |

*Spearman rho = .03, p = .92 (stage and MDD). Descriptive only: H&Y 4 is one speaker.*
