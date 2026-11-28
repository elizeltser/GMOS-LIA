---
name: thesis-cite
description: Find, verify and add a bibliography entry for the thesis - checks the paper exists (DOI/publisher page), builds a correct biblatex entry, and adds it to thesis/back/references.bib. Also fixes placeholder entries and copies verified entries from previous_work.bib. Use for "add a reference for X", "cite the Bukshish paper", "fix the placeholder citations".
argument-hint: <paper title, DOI, bib key, or claim that needs a source>
---

Add or repair a reference for `$ARGUMENTS` in `thesis/back/references.bib`. Read `thesis/writing-style.md` §6 first.

## Steps

1. **Look locally first**: `thesis/back/references.bib`, `thesis/previous_work/previous_work.bib` and `thesis/previous_work/README.md` (it notes known errors, e.g. disputed page numbers). If the entry is in `previous_work.bib`, use it as the starting point.
2. **Verify online**: find the paper's DOI and publisher page (doi.org, IEEE Xplore, MDPI, arXiv, Crossref `api.crossref.org/works/<doi>`). Confirm title, all authors, venue, year, volume, issue/article number, pages. If it cannot be found, say so and stop: never write an entry from memory or guesswork.
3. **If the input was a claim** ("cite something for ethylene in fruit ripening"): search, propose 1-3 real candidate papers with DOI and one line on why each supports the claim, and let the author choose. Prefer peer-reviewed journal papers and datasheets/standards from the manufacturer or standards body.
4. **Write the entry** in biblatex style: key `firstauthorYEARword` (e.g. `bukshish2025readout`), `author` with full names joined by `and`, `title` with `{}` around acronyms and proper nouns (`{GMOS}`, `{CMOS-SOI}`), `journaltitle` or `booktitle`, `year`, `volume`, `number`, `pages` with `--`, `doi`. Datasheets: `@manual` with `organization`, `url`, `urldate`.
5. **Add** it to `thesis/back/references.bib` (keep previous_work.bib unchanged). If it replaces a placeholder, update the `\cite` keys in the `.tex` files and remove the placeholder.
6. Report the entry, the source used to verify it, and any field that could not be confirmed.
