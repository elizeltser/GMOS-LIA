---
name: thesis-draft
description: Draft a new thesis section or chapter in LaTeX from the repository's own sources (board docs, simulation results, measurements, previous_work papers). Outline first, prose after the author confirms. Use for "write the method section on the readout board", "draft section X".
argument-hint: <chapter/section to write> [notes from the author]
---

Draft `$ARGUMENTS` for the thesis in `thesis/`. Read `thesis/CLAUDE.md`, `thesis/writing-style.md` and the root `CLAUDE.md` ("Where facts live") first.

## 1. Gather sources

- Read the chapter file the section belongs to (`thesis/main/*.tex`) to match its terms, labels and what is already explained.
- Find the facts in their owner documents (root `CLAUDE.md` table): board docs in `schematics/LIA-Readout/docs/`, `simulations/design-context.md` and `simulations/**/docs/sim-results/`, bench setup in `ate_lia/FSD.md`, prior art in `thesis/previous_work/README.md` and its PDFs.
- If two owner documents disagree on a value you need, note both and do not choose.

## 2. Outline (stop here for confirmation)

Present:
- the section's purpose in one sentence and where it sits in the chapter;
- one line per paragraph: its point, and the source for each fact (file path, sim entry, or `\cite` key);
- figures/tables/equations it needs, and whether they exist already;
- gaps: facts with no source, citations missing from `back/references.bib`, value disagreements.

Wait for the author to confirm or edit the outline.

## 3. Draft

- Write LaTeX directly into the chapter file (or a new `\section`), following `writing-style.md`: one point per paragraph, requirement → choice → reason → values → verification for design sections, numbers with units and conditions.
- Use `\gls{}` for acronyms (add missing ones to `front/abbrevs.tex` in the existing format), labels with `sec:`/`fig:`/`tab:`/`eq:` prefixes, `\cite{}` only with existing keys.
- Every gap from the outline becomes a `% TODO:` comment at the place it matters.
- Do not pad: a short accurate paragraph beats a long general one. No introduction of things already explained in earlier chapters.

## 4. Self-check and report

- Run the §5 pattern list of `writing-style.md` over your own draft, including every item of its "Author's rules" list, and fix hits. Check sentence by sentence for semicolons, parenthetical asides and sentences over about 30 words.
- Build if LaTeX is available; otherwise say it was not run.
- Report: what was written (file and line range), the TODOs left, and any value disagreement found. Suggest running the `thesis-examiner` agent on the result.
