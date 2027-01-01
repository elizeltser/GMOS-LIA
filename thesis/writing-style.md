# Writing style for the thesis

Style guide for all prose in `thesis/` (thesis chapters, abstracts, `reports/`). `CLAUDE.md` holds the short list of user-confirmed rules; this file holds the detail. The skills `thesis-draft`, `thesis-proofread` and `thesis-check` and the agent `thesis-examiner` apply it.

The reader is an examiner in electrical engineering: they know circuits, noise and lock-in detection, but not this sensor, this board, or the history of this project.

## 1. Voice and register

- Formal academic English, no first-person pronouns ("I", "we", "our"). Use the passive voice where the actor does not matter ("the gain is set by R12"); use an active voice with a non-human subject where it reads better ("the demodulator rejects…", "Fig. 3 shows…"). Do not turn every sentence passive: a paragraph of "it was done… it was found…" is hard to read.
- Present tense for what the design is and what figures show; past tense for what was measured or done on the bench ("the noise floor was measured at…").
- One term per concept, defined once and then reused. Do not alternate "readout board", "LIA board" and "front end" for the same thing. Acronyms through `\gls{}` only.
- British or American spelling: pick one per document and keep it (the intro currently mixes "optimisation" with "oxidizing").

## 2. Claims and evidence

- Every quantitative claim has a source: a citation, an equation in the thesis, a simulation entry, or a measurement. If none exists yet, write `% TODO: source` and leave the claim weak; never invent a number.
- The verb matches the evidence. Measurement or proof: "shows", "demonstrates". Simulation: "is predicted", "the simulation indicates". Expectation: "is expected", "should" only for a requirement. Avoid "proves", "clearly", "obviously", "significantly" (unless statistical).
- Hedge once, where the uncertainty actually is. "may potentially possibly" → "may".
- Give numbers with units, conditions and uncertainty: "an input-referred noise of 12 nV/√Hz at 1 kHz (simulated, 25 °C)", not "very low noise".
- Design values come from the owner documents listed in the root `CLAUDE.md` (`schematics/LIA-Readout/docs/…`, `simulations/design-context.md`). Where those disagree, do not pick one: flag it in the text with a TODO and report it.

## 3. Structure (engineering thesis)

- Each chapter opens with one short paragraph saying what it covers and why; it does not list every section.
- Each paragraph has one point, stated in its first sentence. Then evidence, then the consequence for the design.
- A design section follows: requirement → options considered → choice and why → resulting values → how it was verified. The reasoning for rejecting alternatives belongs in the text; examiners ask about it.
- Methods give enough detail to repeat the work: instrument models, settings, frequencies, time constants, sample counts, temperatures, software versions.
- Results state the condition, the number, and the comparison with the requirement or the prediction. Interpretation goes after the number, not mixed into it.
- Bullet lists are for genuinely parallel items (a list of requirements, a list of instruments). Argument goes in paragraphs.

## 4. LaTeX conventions

- Element symbols upright: `$\mathrm{CO}$`, `$\mathrm{NO}_2$`. Multi-letter subscripts upright: `$f_{\mathrm{ref}}$`. Units upright and separated from the number by a non-breaking space: `10~k$\Omega$`, `5~\text{ppm}` (or `\SI{}` if `siunitx` is ever added to `misc/my-thesis-specific.tex`).
- Variables italic, functions and operators upright (`\sin`, `\log`, `\mathrm{d}t` is optional but consistent).
- Every displayed equation that is referred to gets a `\label{eq:…}`; every symbol is defined in the sentence that follows it ("where $G_{\mathrm{th}}$ is the thermal conductance…"). Equations are part of the sentence and take its punctuation.
- Cross-references with a non-breaking space: `Fig.~\ref{fig:…}`, `Table~\ref{tab:…}`, `Eq.~\eqref{eq:…}`, `Section~\ref{sec:…}`. Label prefixes: `ch:`, `sec:`, `fig:`, `tab:`, `eq:`.
- Every figure and table is referred to in the text before it appears, and its caption says what is shown and under what conditions, so it can be read without the text.
- Dashes: `--` for ranges (`1--10~kHz`), `---` for a sentence dash (sparingly, see §5). Quotes: ``` ``…'' ```.
- `\textbf{}` and `\emph{}` only for defining a term on first use; not for emphasis inside a sentence.
- Do not reflow or reindent untouched lines when editing: keep diffs minimal so `git diff` stays readable.

## 5. Patterns to remove (machine-sounding prose)

Adapted from the community `humanizer` / `academic-humanizer` skills for an engineering thesis. Any of these in a draft is a sign the text was generated or padded; rewrite it plainly. Patterns marked (weak) are fixed only when they cluster with others.

Words and phrases: delve, underscore, pivotal, crucial (unless it is), paramount, landscape, realm, tapestry, testament, showcase, leverage (as a verb for "use"), harness, robust (without a metric), seamless, cutting-edge, state-of-the-art (without a citation), novel (let the contribution show it), paves the way, sheds light on, plays a key role, in the realm of, it is worth noting that, it is important to note that, in today's world, in recent years (without a citation), to the best of our knowledge (keep only if a literature search backs it), a wide range of, various.

Structure:
- "Not only X but also Y" and "X is not just A; it is B" used for drama.
- Forced triads: three adjectives or three clauses where one or two are true.
- Inflated significance: a sentence that says something is important instead of saying what it does.
- Shallow participle tails: "…, enabling efficient operation." "…, highlighting the importance of…".
- "serves as", "acts as", "features", "boasts" where "is" or "has" is meant.
- Sentence that restates the section heading; closing sentence that summarises the paragraph just read.
- Writing about the document instead of the subject: "This section will discuss…" (one chapter-opening sentence is fine; per-section is not).
- Re-explaining something already defined in an earlier chapter.
- Repeated sentence openings ("This…", "The…", "Furthermore…") and stacked connectives (Moreover, Furthermore, Additionally) (weak).
- Em-dashes as the default connector (weak).
- Bold phrases inside paragraphs (see §4).

Author's rules (from the review of 2026-12-05; these override softer guidance above):
- **Short sentences.** One idea per sentence. A sentence that carries a list of clauses ("It derives how A, how B, how C, and which D…") is split into several sentences. As a rule of thumb, split anything over about 30 words.
- **Short enumerations, focused on this work.** A sentence that lists the challenges, requirements or properties of a field does not enumerate them all, and its items do not carry their own definitions ("selectivity, which is the ability to…, sensitivity at…, stability against…, and power efficiency"). Name only the items this work addresses, as bare nouns, in one short sentence ("This work … focuses on three of its challenges: detection at the ppb level, selectivity and drift."). Define a term later, where it is used.
- **No chained "and".** A sentence with two or more "and" is hard to parse when one "and" joins a pair inside a noun phrase and another joins the items of the sentence ("the matching of the active and the blind pixel and the noise that limits the measurement"). The reader cannot tell where one item ends. Split the sentence, name the pair with a single noun ("the two pixels", "the pixel pair"), or put the pair last. Lists of design variables are written as single items ("the gate bias, the excitation amplitude, …"), not as nested pairs ("the gate bias and excitation, …"). (Author's rule of 2026-12-14.)
- **No semicolons in prose.** Two clauses joined by ";" become two sentences. This also applies to the sentence after an equation.
- **No parenthetical asides.** Do not put notes in "( … )" inside a sentence. If the content matters, write it as part of the sentence; if it does not, drop it. Parentheses remain for equation numbers, acronym definitions and mathematical expressions.
- **No repeated openings.** Do not start consecutive sentences or list items with the same construction ("One field… One field… One field…", "This… This…"). Vary the structure or merge the sentences.
- **Lead with the thesis's own focus.** In motivation text, state the focus of this work first (low-concentration ethylene detection for agriculture) and treat other applications briefly.
- **Citations where they are used.** Do not open a section with a paragraph that lists many papers without context. Cite the few works that founded the topic in the overview, and cite every other paper at the statement it supports. Do not cite a paper before the text reaches a point it supports; keep a `% TODO` noting where it will fit instead.
- **Plain, complete names in symbols.** Write subscripts in full where they label a component: $V_{D,\mathrm{active}}$, $V_{H,\mathrm{blind}}$, not `act`/`bld`.
- **No lists for setups and methods.** Describe every element of a setup in paragraphs, saying what it does and how it relates to the theory (for example, why an amplifier is there and which theoretical requirement it serves). Bullet lists only for a short list of genuinely parallel items, such as the contributions.
- **Order of the chapters.** Theory chapters do not refer to measured results or name the instruments before the chapter that introduces the setup. Theory gives the definitions; the setup and results chapters apply them.

Do not remove: hedging that matches real uncertainty, the passive voice where it is apt, definitions, symbols, equations, numbers, citations, and standard transitions used normally.

## 6. Citations

- Cite only entries that exist in `back/references.bib` (or are copied there from `previous_work/previous_work.bib`). Never invent a key, an author, a DOI or a page number.
- A claim that needs a source and has none gets `% TODO: cite <what is needed>`; it is not left uncited silently and it is not filled with a plausible-looking reference.
- New entries are checked against the publisher page or DOI before they are added (`thesis-cite` skill).
- Cite where the claim is made, before the full stop: "…below 1~ppm~\cite{key}."
- Prior GMOS work (see `previous_work/README.md`) is cited by its paper, not described as "previous studies".
