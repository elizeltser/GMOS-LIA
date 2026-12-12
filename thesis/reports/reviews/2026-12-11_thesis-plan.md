---
title: "Thesis plan, start to finish"
date: 2026-12-11
geometry: margin=2cm
fontsize: 10pt
colorlinks: true
---

# 1. Overview

| Ch. | Title | Status | Pages now | Estimate |
|---|---|---|---|---|
| 1 | Introduction | Written. Die figure and cross section added. Some citations open | 9 | 10 |
| 2 | Theory of the Gate-Modulated Readout | Written. Two placeholders, α open | 12 | 13–14 |
| 3 | Methods (bench setup) | Drafted. Photo, block diagram and details open | 4 | 6–8 |
| 4 | Proof-of-Concept Results | 4.1, 4.3 (placeholder plot), 4.5 and 4.6 drafted. 4.2 and 4.4 waiting. α section held back | 6 | 12–16 |
| 5 | Dedicated Readout Board | Not started | 0 | 15–20 |
| 6 | Conclusion and Future Work | Future work drafted | 1 | 3 |
| — | Front matter, abstracts (English, extended Hebrew), bibliography | Template | ~22 | ~25 |

The main text is about 26 pages now and should reach **60–70 pages**. The whole document is 49 pages now and should reach **about 85–95 pages**. About 40% of the main text is drafted.

# 2. Chapter by chapter

## Chapter 1: Introduction (`main/intro.tex`)

| Section | Content | Open |
|---|---|---|
| 1.1 Research Motivation and Challenges | Ethylene in agriculture and the food supply chain, the need below 1 ppm. Other fields in brief. Challenges. | Check that Kaur 2024 supports the sub-ppm response. Cite the application examples and a review of sensor types. |
| 1.2 The GMOS Gas Sensor | The 2018 paper and the four-part series. Pixel, catalyst, light-off temperature. | Done: die micrograph (Fig. 1.1, adapted from Ashkar 2025), cross section (Fig. 1.2), 300 µm pixel cited. Open: credit the source of the cross-section drawing, and the range of n. |
| 1.3 Readout in Previous Work | Pulsed-heater readout, 2T, Bukshish voltage-mode readout, drift. | Place the two Ashkar 2025 references later, for example at the board requirement for catalyst restoration. Source for flicker noise being dominant. |
| 1.4 Approach of This Work | Gate modulation, differential active–blind pair, lock-in detection. | The phase-calibration claim needs the quadrature section, or it should be removed. |
| 1.5 Modulation of the Gate Instead of the Heater | Thermal low-pass of the pixel against the 1/√f roll-off of flicker noise. Costs: multiplicative noise and continuous heater power. | Confirm the power framing (you). Cite a typical flicker corner and the PSD exponent range. |
| 1.6 Lock-In Detection | Principle, from the SRS application note. | — |
| 1.7 Thesis Outline and Contributions | — | Add the board chapter and the key numbers once results exist. |

## Chapter 2: Theory (`main/theory.tex`)

| Section | Content | Open |
|---|---|---|
| 2.1 Catalytic Reaction and Heat Release | Langmuir–Hinshelwood rate, first-order reduction, reaction-limited and diffusion-limited regimes, α = ΔT/C. Transport sets the rise time. | Citations: ΔH_c, L–H law, O₂ saturation, E_a = 29 kJ/mol, light-off. **α: 1 mK/ppm (reaction-limited) against about 25 mK/ppm (diffusion-limited).** Compare with α computed from the measured S. |
| 2.2 Readout Configuration | 3T pair with R_s, small-signal model, upper bound on R_s, Johnson SNR, thermal sensitivity. | Examiner: eq. bias_condition and eq. Rs_condition need revising. |
| 2.3 Lock-In Operation Principles | Mixer, rms output, R = (G R_s v_g/√2)(Δg_m,mismatch + Δg_m), ENBW table. | **2.3.x Quadrature output: placeholder, waiting for you.** |
| 2.4 Differential Detection and Matching | Small-signal difference, heater sensitivity, V_GS\*, trimming by heater voltage. | — |
| 2.5 Noise and the Modulation Frequency | Noise model, physical floor (R_s Johnson noise about 74 nV/√Hz, channel noise about 0.53 µV/√Hz), multiplicative noise. | — |
| 2.6 Response Dynamics | **Placeholder.** Could be merged into 2.1. | Your decision. |
| 2.7 Limit of Detection | 3σ/S, Currie levels, effective sample size, drift, Allan deviation, time scale of short recordings. | Cite IUPAC and an n_eff reference. |

## Chapter 3: Methods (`main/method.tex`)

Written in prose, with no results.

| Section | Content | Open |
|---|---|---|
| 3.1 Laboratory Setup | Die and pixel pair, gate drive (5 mV rms, 7.1 mV peak), B2962A drains with 330 kΩ, HP 6624A heaters, SR560 roles, SR860 settings, 6 L chamber. | Setup photo and block diagram. Die package or socket. SR560 filter corners. **R_s bound and drain swing at 7.1 mV peak (see §3).** Chamber details. GC-FID citation. |
| 3.2 Automation | Python over GPIB, CSV, event marks, safety bounds. | — |
| 3.3 Operating Point | I–V sweeps, heater step, V_GS\*, heater trim. | How n is obtained. |
| 3.4 Choice of the Modulation Frequency | Spectrum with the excitation off, fit, mains-free bands, 518 and 224 Hz, instrument floor of at most 4 nV/√Hz. | **The spectrum must be remeasured at V_D = 3.1 V (see §3).** Cite the SR560 noise spec. |
| 3.5 Calibration and Drift | Phase zeroing, heater trim (or no trim when the drift is already low), drift recordings. | Confirm the trim parameters. |
| 3.6 Gas Exposure and Data Analysis | R = X, protocol, ΔR from the last 40 samples, S, σ, LOD. | Relate σ to the step noise of 2.7. Confirm that results are divided by G. |

## Chapter 4: Proof-of-Concept Results (`main/results.tex`)

| Section | Status |
|---|---|
| 4.1 I–V characterization and operating point | Text drafted, figure placeholder. Waiting for your I–V data and n. |
| 4.2 Heater sensitivity and matching | Plan in the review of 2026-12-12, waiting for approval. |
| 4.3 Noise spectrum and choice of frequency | Text drafted for V_D = 3.1 V, figure placeholder. Waiting for the remeasurement (M1). |
| 4.4 Baseline stability and drift | Placeholder. Waiting for your decision. |
| 4.5 Response to ethylene (518 Hz, 224 Hz) | Drafted with the paper figures. TODOs on G, die and pair, σ, and the factor-40 difference between the runs. |
| 4.6 Calibration and detection limit | Drafted: S = 6.49 µV/ppm, LOD = 340 ppb (extrapolated), with its limitations. LOQ to be added on approval. |
| 4.7 α from S | Plan only, held back. |

There is no Y check. The quadrature output stays in theory and future work.

## Chapter 5: Dedicated Readout Board (new chapter)

Requirements, architecture, analog front end, gate drive, demodulation and firmware, power, layout, simulations, and board measurements if available. Sources: `schematics/LIA-Readout/docs/`, `simulations/`, `firmware/`. The board documents and `simulations/design-context.md` still disagree on supply, excitation, gain and time constant. You must reconcile them before this chapter is written. The heater-voltage headroom for restoring the catalyst (Ashkar 2025) fits here.

References for this chapter:

- **Harvie & de Mello 2023, OLIA** (`harvie2023olia`, cited in 1.6; PDF in `previous_work/papers/2023_Harvie_OLIA_digital_lockin_fsens041102176.pdf`). This is an open-source digital lock-in amplifier on a microcontroller that costs about $35. It is a published comparison for the board. Points to use:
  - the reference frequency is set to f_d/m, an exact fraction of the sampling rate, to avoid timing errors;
  - two-stage exponential filtering, with step response R(t) = R∞[1 − e^{−t/τ}(1 + t/τ)];
  - the requirement on τ for suppressing the 2f term, and synchronous filtering;
  - the programmable gain amplifier and the dynamic-reserve trade-off;
  - a DC servo, the counterpart of the AC coupling;
  - the anti-aliasing filter and the 12-bit ADC as the main limits;
  - noise estimation on the device;
  - its benchmark: a 0.81 µV noise floor and linearity down to 7 µV.

  Do not use its statement that the effective bandwidth is twice the cut-off frequency. It conflicts with the ENBW values from the SR860 manual.
- Candidates from its reference list, to fetch and verify: Kishore & Akbar 2020 (IEEE Sens. J. 20, 10345, a review of the lock-in amplifier as a portable sensor interface), Bengtsson 2012 (Rev. Sci. Instrum. 83, 075103) and Kim 2014 (J. Sens. Sci. Technol. 23, 24, a lock-in on a microcontroller for capacitive sensors).

## Chapter 6: Conclusion and Future Work (`main/conclusion.tex`)

Summary of the results and key numbers, then future work: dual modulation, and gate modulation combined with pulsed heating.

## Front and back matter

English abstract of 200–500 words, extended Hebrew abstract of 500–2000 words, acknowledgements, and the list of abbreviations. These are written last. The LIA paper is not cited and not listed until it is published.

## Applied from the proposal presentation (2026-12-12)

Source: `previous_work/New Proposal Presentation.pptx` (H. Ashkar). Slide 35 (fruit-storage chamber) is not the 6 L box used here and is ignored.

- **Slide 13:** die micrograph, 1.6 × 2.2 mm, six pixels of 300 × 300 µm, 4 active + 2 blind, with their layout. Added as Fig. 1.1, citing Ashkar 2025, which has the same figure and values.
- **Slide 12:** cross sections of the active and blind pixels, added as Fig. 1.2. The source still needs a credit.
- **Slide 44:** the small-signal condition v_g << nV_T, from the ratio v_g/(2nV_T) of the second-order to the first-order Taylor term. Added to 2.2 as eqs. gm_derivative, small_signal_ratio and small_signal_condition. 3.1 now uses it: 7.1 mV peak against 35 mV gives a ratio of about 0.1. The slide's denominator g_m·v_ac² is a typo for g_m·v_ac. The result is right.
- **Slide 26 / Ashkar 2025:**
  - E_a = 29.7 ± 1.1 kJ/mol (Pd–Pt), against 35.5 (Pt) and 50.8 (Pd);
  - ΔH_c = −1410.97 kJ/mol;
  - the series model C/(1/k_s + δ/D), which links the two regimes;
  - the reaction-controlled vs diffusion-controlled regimes, with Schwartz 1971 added to the bibliography.

  All are now cited in 2.1. Still open: whether 2.9 V DC puts the pixel above ignition. Ashkar's Pd–Pt operating point is about 3.2 V pulsed.
- **Slide 42:** a constant heater avoids thermal cycling of the membrane. One sentence added to 1.5.
- **Slide 43:** gain g_m R_L ≈ 70–80 for the 3T. This makes the drain-swing issue concrete: about 0.54 V peak against about 0.46 V DC V_DS (M3).
- **Slide 48:** frequency rules 3 and 4 (SR560 pass band, 1/(2πτ) << f_mod) are added to 3.4. The 89 Hz corner and 2.6 nV/√Hz on that slide come from the invalid 2.7 V spectrum (M1) and are not used.
- **Slide 51:** the drift the lock-in cannot remove (mismatch temperature coefficient, v_g, R_s, G, ∂g_m/∂T, catalyst ageing) is added to 2.4. The 3%/K, 3500 µV, 1.5 ppm example is left as a TODO until it is measured.
- **Slides 49–50:** gas results (0.5 ppm step at 3.4σ, S = 6.49 µV/ppm, σ = 0.74 µV, extrapolated LOD of about 340 ppb). These belong in Chapter 4 from your own recordings. The submitted paper is not cited.
- **Slide 52:** using Y to separate the gas from the mismatch is the PhD research question. This agrees with keeping Y to one theoretical mention and future work.

# 3. Measurements to do or redo

| # | Measurement | Why | Needed for |
|---|---|---|---|
| M1 | **Noise spectrum at V_D = 3.1 V** (redo) | The spectrum in the LIA paper was taken at V_D = 2.7 V, which leaves almost no drain voltage. It is not valid. | 3.4, Results 3. Recheck 518/224 Hz and the ≤4 nV/√Hz bound. |
| M2 | Noise of X and Y with the carrier on, at the operating point (optional) | The excitation-off spectrum cannot show multiplicative noise. | 2.5, Results 3 |
| M3 | DC drain voltage with the 7.1 mV peak excitation on | At room temperature the R_s bound is about 320 kΩ, below 330 kΩ, and the drain swing (about ±0.48 V) reaches the DC drain voltage (about 0.46 V). | 2.2, 3.1 |
| M4 | I_D,max over the heater range | Needed for the R_s bound. | 2.2, 3.1 |
| M5 | Slope factor n from the subthreshold I–V slope | nV_T = 35 mV (n ≈ 1.35) is taken from slide 44 of the proposal presentation without a measurement. Needed for g_m, the distortion estimate, the drain swing and the R_s bound. | 3.1, 3.3 |
| M6 | For every recording used: die, pixel pair, gain G, time constant, sampling | Results are referred to the preamplifier input and must be reproducible. | 3.6, Results 5–7 |
| M7 | Heater resistance at 2.9 V (heater_resistance experiment) | Ashkar 2025 gives about 1000 Ω hot (at 3.2 V). The 600 Ω is probably the cold value, so the 14 mW is likely too high. | 3.1 |

# 4. Decisions waiting for you

1. α: compare 1 against about 25 mK/ppm with the α computed from S.
2. Chamber details: carrier gas, humidity, temperature, exhaust, sub-ppm injection, number of repetitions.
3. Power framing in 1.5.
4. Quadrature (2.3.x) and Response Dynamics (2.6) placeholders.
5. Reconcile the board values before Chapter 5.

Settled since 5 Dec: 5 mV is rms. The ≤4 nV/√Hz floor is the instrument noise. R is evaluated and Y is used only in theory. Balancing is done by heater trim or not at all. The gain is per test and divided out. The pixel pair and die are given per result.

# 5. Suggested order of work

1. Measurements M1, M3–M5 and M7 (bench, one session), plus M6 bookkeeping for the existing recordings.
2. Chapter 4, Results, with a figure plan first.
3. Close the theory placeholders (2.3.x, 2.6) and α with the results in hand.
4. Reconcile the board values, then Chapter 5.
5. Chapter 6, abstracts, citation and TODO sweep (`/thesis-check`), then a full `thesis-examiner` pass before sending to the supervisor.
