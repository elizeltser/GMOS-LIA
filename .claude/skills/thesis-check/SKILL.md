---
name: thesis-check
description: Mechanical consistency check of the whole thesis - labels and references, citations vs. bibliography, acronyms, units and math typography, numbers vs. the owner design documents, open TODOs, and the LaTeX build log. Report only. Use before sending a draft to the supervisor, or for "check the thesis", "is everything consistent".
argument-hint: [chapter file to limit the check to]
---

Check `thesis/` for consistency. Report only; change nothing unless the author then asks. Read `thesis/CLAUDE.md` and `thesis/writing-style.md` first. Scope: the files `\include`d or `\input` in `thesis/thesis.tex` (skip commented-out ones), or only `$ARGUMENTS` if given.

## Checks

1. **Build** (if `latexmk` exists): `cd thesis && latexmk -interaction=nonstopmode thesis`, then read `build/thesis.log` and `build/thesis.blg`. Report errors, undefined references and citations, multiply-defined labels, overfull boxes > 10 pt, missing figures. Ignore the known warnings listed in `thesis/CLAUDE.md`. Without LaTeX, say so and do the static checks below instead.
2. **Labels and references**: every `\ref`/`\eqref`/`\autoref` has a `\label`; labels use the `ch:/sec:/fig:/tab:/eq:` prefixes; every figure and table is referenced in the text, before it appears; `~` before `\ref` and `\cite`.
3. **Citations**: every `\cite` key exists in `back/references.bib`; list unused entries; list placeholder entries (`PLACEHOLDER`, `key2024`, missing year/DOI); keys from `previous_work/previous_work.bib` cited but not copied over.
4. **Acronyms**: every `\gls{key}` is defined in `front/abbrevs.tex`; acronyms written out or spelled in caps without `\gls` (e.g. `GMOS`, `CMOS` in plain text); defined but unused entries; long forms with inconsistent capitalisation.
5. **Typography**: grep for `$CO$`-style chemical formulas, multi-letter italic subscripts (`_{ref}` without `\mathrm`), italic units, number-unit pairs without a space, `"` straight quotes, `\textbf` inside paragraphs, first-person pronouns, the §5 word list of `writing-style.md`.
6. **Terms**: the same concept named in different ways (e.g. readout board / LIA board / front end), British/American spelling mixed.
7. **Numbers vs. owner documents**: for every design value stated in the text (supply, excitation frequency and amplitude, gain, time constant, bandwidth, noise, part numbers), compare with the owner document in the root `CLAUDE.md` table. Report mismatches with both values and both file locations; do not decide which is right.
8. **TODOs**: list every `% TODO` and `\todo` with file:line.

## Report

One section per check, each finding as `file:line — problem — suggested fix`. Start with a summary: counts per check, and the five findings that matter most before a supervisor reads the draft.
