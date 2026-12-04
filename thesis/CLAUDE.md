# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Template

The thesis uses the Technion `iitthesis` template (https://github.com/eyalroz/technion-iit-thesis), copied into this folder at upstream commit `93638a9` (no submodule). `README-template.md` is the upstream README. The compiled thesis itself also documents the template.

- `misc/iitthesis.cls` and `misc/iitthesis-extra.sty` are upstream files. Do not edit them unless there is no other way. If you do, list the change below, so that a later manual diff against upstream stays possible.
- Local edits to upstream files: `.latexmkrc` (output in `build/` instead of `aux/`, and it creates the `build/` subfolders needed by `\include`).
- Page layout, chapter and figure numbering, the title pages, the abbreviations list and the bibliography placement come from the class. Do not override them in `misc/my-thesis-specific.tex`.

## Directory Layout

- `thesis.tex` — main file: class options (`MSc,with-ethics-statement`), front-matter inputs, `\include` of the chapters
- `misc/thesis-fields.tex` — title, author, supervisor, discipline, dates, ethics and publication fields (English and Hebrew)
- `misc/my-thesis-specific.tex` — packages and macros of this thesis; `misc/my-general.tex` — general macros (template default)
- `front/abstract.tex` — `\abstractEnglish{}` (200–500 words) and `\abstractHebrew{}` (extended abstract, 500–2000 words)
- `front/abbrevs.tex` — acronyms (see below)
- `front/personal-acks.tex` — acknowledgements (printed only without the `beforeDefense` option)
- `front/pubinfo.bib` — the author's publications, listed on the title pages (currently empty; the publication fields in `thesis-fields.tex` are empty, so the lists are omitted)
- `main/` — one file per chapter: `intro`, `method`, `results`, `conclusion`; `matching_transistor_pair` is a draft chapter, commented out in `thesis.tex`
- `back/references.bib` — main bibliography (biblatex/biber)
- `graphics/` — standalone TikZ/CircuiTikZ figure sources
- `reports/readout/` — separate readout report (pdfLaTeX, its own `.latexmkrc`; not part of the thesis)
- `tools/pdf_to_png.py` — crops a PDF and renders it to PNG via Ghostscript (currently unused, kept for later)
- `build/` — all build output (gitignored), also in `reports/readout/build/`

## Build Commands

```bash
cd thesis && latexmk thesis                  # → build/thesis.pdf (XeLaTeX + biber + makeglossaries, as many passes as needed)
cd thesis && latexmk -pvc thesis             # rebuild on every save
cd thesis && latexmk -C thesis               # clean
cd thesis/reports/readout && latexmk readout # → build/readout.pdf
cd thesis/reports/readout && pandoc readout.tex -o build/readout.docx
```

All settings are in `.latexmkrc`. Without a terminal, add `-interaction=nonstopmode`: on an error XeLaTeX otherwise waits for input. Requirements: XeLaTeX (`texlive-xetex`), `latexmk` (`texlive-binextra`), `bidi` (`texlive-langarabic`), Culmus fonts (AUR `culmus`). Paths in `.tex` files are relative to `thesis/`.

Known warnings that need no action: ``requested document class `misc/iitthesis'``, ``Label `refsection:1' multiply defined`` (template), `biblatex: Language 'hebrew' not supported`, and the `…/b/sc` font substitutions.

## Acronyms

Defined in `front/abbrevs.tex` as `\newacronym[category=notation-category,description={}]{key}{SHORT}{Long form}`:
- `category=notation-category` is required for the entry to appear in "Notation and Abbreviations".
- `description={}` prevents the long form from being printed twice; put a real description there if one is wanted.

In the text, use `\gls{key}`: the first use expands to "Long form (SHORT)", later uses print "SHORT". Only acronyms used in the text are listed (template default; the class option `keep-unused-abbrevs` is not used).

## Figures

1. Create `graphics/<name>.tex` as a standalone document (`\documentclass[tikz, border=12pt]{standalone}`), so it can still be compiled alone for checking.
2. Include it with `\includestandalone[width=…]{graphics/<name>}` inside a `\begin{figure}[H]` environment. `[H]` (package `float`) keeps the figure exactly where it is written; do not use `[htbp]`. The figure's own preamble is ignored, so every package and TikZ library it uses must also be loaded in `misc/my-thesis-specific.tex`.
3. Figures wider than ~15 cm go in `\begin{sidewaysfigure}[p]` with `width=\textheight` (landscape page). A landscape page cannot sit inside the text: it appears on the next page, and `placeins` (`[section]`) keeps it from moving past the next `\section`.
4. Give every figure a short List of Figures title: `\caption[Short title]{Long caption}`.
5. Raster images (photos, plots) go in `graphics/` and are included with `\includegraphics`.

## Writing Rules (user-confirmed)

- **Academic writing style**: all user-added prose must be revised to academic English: passive voice where appropriate, no first-person pronouns, formal vocabulary (e.g., "suppresses" not "supresses", "is assumed" not "should be"), and correct grammar. Apply this check whenever editing or adding text to any `.tex` file.
- **Chemical formulas**: use `\mathrm{}` for element symbols in math mode (e.g., `$\mathrm{CO}$`, `$\mathrm{NO}_2$`), never `$CO$`.
- **Multi-character subscripts**: always wrap in `\mathrm{}` (e.g., `$f_{\mathrm{ref}}$`, `$V_{\mathrm{th}}$`).
- **Units / abbreviations in math**: use `\text{ppm}`, `\text{ppb}` etc., not italic math.
- **Hebrew text**: Hebrew is the default direction inside `\…Hebrew{}` fields; wrap Latin words in `\textenglish{}` (e.g., `\textenglish{GMOS}`). Keep files UTF-8.

The full style guide (voice, claims and evidence, chapter structure, LaTeX conventions, machine-sounding patterns to remove, citation rules) is [writing-style.md](writing-style.md). Read it before drafting or revising prose.

## Rules for Claude when writing

- **Never invent facts, numbers or references.** Values come from the owner documents in the root `CLAUDE.md`, from simulation results, or from the author. Citations use only keys that exist in `back/references.bib`. If a source is missing, write `% TODO: …` and say so in the reply.
- **The author's content, your wording.** When revising, keep every claim, number, equation, label and `\cite`; change only how it is said. If a claim looks wrong or unsupported, flag it instead of rewriting it into something else.
- **Minimal diffs.** Edit only the sentences that need it; do not reflow paragraphs or reindent untouched lines.
- **Draft from an outline.** For new sections, propose an outline (one line per paragraph, with its source) and get it confirmed before writing prose.
- **Leave TODOs visible.** Never delete an existing `% TODO` without resolving it.
- **Build after editing** when LaTeX is available (`latexmk -interaction=nonstopmode thesis`), and report new errors, undefined references/citations and overfull boxes > 10 pt. LaTeX is not installed on the Windows machine; there, say the build was not run.

## Writing tools

| Tool | Use |
|------|-----|
| `/thesis-draft <section>` | Outline, then draft a section from repository sources |
| `/thesis-proofread <file>` | Language and style pass: report first, apply on approval |
| `/thesis-check` | Consistency: refs, cites, acronyms, units, numbers vs. owner docs, TODOs, build log |
| `/thesis-cite <paper or key>` | Verify a reference online and add it to `back/references.bib` |
| `thesis-examiner` agent | Independent critical review of a chapter or of the latest changes, as an examiner would read it. Ask: "have the thesis-examiner review intro.tex" |
