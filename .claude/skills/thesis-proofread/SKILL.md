---
name: thesis-proofread
description: Language and style pass over a thesis .tex file (or a section of one) - grammar, academic register, machine-sounding phrasing, LaTeX typography. Reports findings first and applies them only after approval. Use for "proofread intro.tex", "polish this section", "make this sound academic".
argument-hint: <file under thesis/> [section name] [--apply]
---

Proofread prose in `thesis/` against `thesis/writing-style.md` and the writing rules in `thesis/CLAUDE.md`. Read both first.

Target: `$ARGUMENTS`. If no file is given, use the `.tex` files changed in `git diff --name-only -- thesis/` (and untracked ones from `git status`). If a section name is given, work only on that `\section`/`\subsection`.

## Steps

1. Read the whole target file (and `front/abbrevs.tex`, so you know which acronyms exist).
2. Go through it paragraph by paragraph and collect findings in these classes:
   - **Error**: spelling, grammar, wrong word, broken LaTeX (unescaped `%`/`&`/`_`, `$CO$` instead of `$\mathrm{CO}$`, italic units, missing `~` before `\ref`/`\cite`, acronym written out instead of `\gls{}`).
   - **Style**: first person, register, wordiness, patterns from `writing-style.md` §5, inconsistent terms or spelling variant, decorative `\textbf`. Check every item of the "Author's rules" list in §5 explicitly: long multi-clause sentences (count the words of every sentence and flag each one over 30 words, even if it reads smoothly),
     enumerations of a field's challenges or requirements that list more than this work addresses or give items their own inline definitions ("selectivity, which is the ability to…"), sentences with two or more "and" (flag every one where an "and" inside a noun phrase sits next to an "and" between items, as in "the matching of the active and the blind pixel and the noise"), semicolons, parenthetical asides, repeated sentence openings, front-loaded citation lists, abbreviated subscripts (`act`/`bld`), bullet lists describing a setup, results or instrument names appearing before the setup chapter.
   - **Content flag**: a claim with no source, a verb stronger than the evidence, a number without unit or condition, a value that may disagree with the owner documents. Do not fix these; flag them.
3. Report as a table: line number, class, original snippet (short), proposed text, reason (one phrase). Group by paragraph. End with counts per class and the 2-3 most frequent problems, so the author can learn them.
4. Stop and ask which findings to apply ("all", "errors only", a list of numbers), unless `--apply` was given, in which case apply Errors and Style and leave Content flags as `% TODO:` comments.
5. Apply with Edit, sentence by sentence. Keep every number, equation, `\label`, `\ref`, `\cite`, `\gls` and `% TODO`. Do not reflow lines you did not change.
6. If LaTeX is available, build (`cd thesis && latexmk -interaction=nonstopmode thesis`) and report any new warning. Otherwise say the build was not run.

## Limits

- Do not add content, examples or citations.
- Do not rewrite a paragraph wholesale unless the author asks; propose sentence-level changes.
- Hebrew fields (`\…Hebrew{}`): check only `\textenglish{}` wrapping and obvious typos; do not restyle Hebrew prose.
