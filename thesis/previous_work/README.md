# Previous work on GMOS (Nemirovsky group, Technion)

Survey of the published work of Prof. Yael Nemirovsky's group on the GMOS gas sensor and the TMOS thermal sensor it is based on. Compiled 2026-11-28 from publisher pages, PubMed Central, and the reference lists of the downloaded papers.

- Open-access PDFs are in [papers/](papers/). The file name starts with the year.
- BibTeX entries for every item are in [previous_work.bib](previous_work.bib). They are not yet copied into `../back/references.bib`.
- "Not downloaded" means the paper is paywalled (IEEE) or the publisher blocked automated download (MDPI, Sciforum). Those papers are open access and can be saved by hand from the link given.

Most GMOS work was funded by TODOS Technologies, which holds the IP. There are no published GMOS papers from 2026 found as of this date.

## 1. GMOS, the sensor in one paragraph

GMOS is a pellistor-like (catalytic combustion) gas sensor made in a standard CMOS-SOI process (1 µm partially depleted high-voltage XFAB process in the readout paper) and released by MEMS post-processing. Each pixel is a suspended membrane holding a MOSFET that works as a thermometer (the TMOS), a meander heater, and a nanoparticle catalytic layer (Pt, Pd, Pd-Pt, Pt/TiO2). The heater brings the pixel to the ignition temperature of the target gas; the gas burns on the catalyst, the pixel warms up, and the subthreshold transistor converts the temperature rise into a voltage change. Gas is measured differentially between an "active" pixel (with catalyst) and a "blind" pixel (without). The die is 1.6 × 2.2 mm with six pixels (four active, two blind). Pixel and plate sizes differ between papers: 213 × 213 µm (Part 3, Part 4), 300 × 300 µm (Pd-Pt paper), 384 × 384 µm (model in Part 2). Selectivity comes from the ignition temperature and heat of reaction, measured at several heater voltages.

## 2. Journal papers on GMOS

| Year | Paper | PDF |
|------|-------|-----|
| 2018 | Nemirovsky et al., *A new pellistor-like gas sensor based on micromachined CMOS transistor*, IEEE TED 65 | not downloaded (IEEE) |
| 2020 | Shlenkevitch et al., *Novel miniature and selective combustion-type CMOS gas sensor for gas-mixture analysis, Part 1: chemical aspects*, Micromachines 11, 345 | not downloaded |
| 2020 | Avraham et al., *Part 2: physical aspects*, Micromachines 11, 587 | [papers/2020_Part2_physical_mi11060587.pdf](papers/2020_Part2_physical_mi11060587.pdf) |
| 2023 | Goikhman et al., *Part 3: extending the chemical modeling*, Micromachines 14, 270 | [papers/2023_Part3_chemical_modeling_mi14020270.pdf](papers/2023_Part3_chemical_modeling_mi14020270.pdf) |
| 2023 | Krayden et al., *Selective sensing of mixtures of gases with CMOS-SOI-MEMS sensor dubbed GMOS*, Micromachines 14, 390 | [papers/2023_Krayden_selective_mixtures_mi14020390.pdf](papers/2023_Krayden_selective_mixtures_mi14020390.pdf) |
| 2024 | Avraham et al., *Part 4: the effect of humidity*, Micromachines 15, 264 | [papers/2024_Part4_humidity_mi15020264.pdf](papers/2024_Part4_humidity_mi15020264.pdf) |
| 2025 | Bukshish et al., *Design considerations of an analog voltage mode readout circuit for the CMOS-SOI-MEMS gas sensor dubbed GMOS*, Micromachines 16, 658 | [papers/2025_Bukshish_voltage_mode_readout_mi16060658.pdf](papers/2025_Bukshish_voltage_mode_readout_mi16060658.pdf) |
| 2025 | Ashkar et al., *The role of Pd-Pt bimetallic catalysts in ethylene detection by CMOS-MEMS gas sensor dubbed GMOS*, Micromachines 16, 672 | [papers/2025_Ashkar_PdPt_ethylene_mi16060672.pdf](papers/2025_Ashkar_PdPt_ethylene_mi16060672.pdf) |
| 2025 | *TinyML-based real-time drift compensation for gas sensors using spectral–temporal neural networks*, Chemosensors 13, 223 | not downloaded |
| 2025 | Ashkar et al., *XPS study of nanostructured Pt catalytic layer surface of gas sensor dubbed GMOS*, Chemosensors 13, 407 | not downloaded |

### Notes per paper

**Nemirovsky et al. 2018, IEEE TED.** First report of GMOS: a micromachined CMOS-SOI transistor (TMOS) with an embedded heater and a Pt catalytic layer, used as a pellistor. Proof of concept on ethanol and acetone (500 ppm). Page numbers differ between citing papers (5494–5498 vs. 5494–5948); check on IEEE Xplore.

**Part 1, 2020 (chemical aspects).** Not read in full; summary from the abstract and citing papers. Catalytic layer deposition (Pt nanoparticles) as a back-end step on released pixels, combustion kinetics, ignition temperatures. Ethanol over 1–700 ppm. Basis of the selectivity argument (ignition temperature differs per gas).

**Part 2, 2020 (physical aspects).** Thermal and electro-thermal MEMS simulations of the hot plate: thermal conductance G_th through air and holding arms, heater power, heater resistance TCR model, optimal plate area for a given pixel size (figure of merit Area/G_th). Gives the signal model v_sig ∝ (dV_DS/dT) · P_reaction / G_th. States that the full sensing system on a board would be reported elsewhere.

**Part 3, 2023 (chemical modeling).** Simulation (COMSOL/ANSYS-type) of operating temperature versus heater voltage, temperature dynamics under cyclic (duty-cycled) heating, and the link between temperature and response. Heater input 0.5–3.0 V, heater designed for 600 Ω at room temperature. Subthreshold I–V model of the TMOS (equations 1–2). Response time of a few seconds, sub-ppm sensitivity claimed.

**Krayden et al. 2023 (mixtures).** Selective sensing of ethanol, acetone and their mixtures (100 ppm each). Kalman filter for SNR improvement, then TinyML classification (Edge Impulse on Arduino). Data-processing paper; the electronics are a given.

**Part 4, 2024 (humidity).** Most relevant to the readout. Describes the front end as a "bridge-like" differential circuit between active and blind pixels: it removes the baseline DC current and baseline drift, and sets the subthreshold operating points. A calibration block injects a small DC current (tens of nA) to correct active/blind mismatch and bring the output to mid-supply; calibration is run with Joule heating on and off and at fixed intervals. Differential thermal model (equation 5): the Joule-heating term cancels when G_th and T_0 are equal, leaving P_reaction / G_th. Humidity changes air thermal conductivity; simulations and measurements show the sensor works at high humidity, with a separate humidity sensor for compensation.

**Bukshish et al. 2025 (voltage-mode readout).** Direct prior art for this thesis. Integrated analog voltage-mode readout for a GMOS transistor in three-terminal configuration (gate driven separately from the drain; a differential pair with a current-mirror source), with an NMOS current-mirror current source, an instrumentation amplifier with selectable gain 2/12/22/132 (6–42.4 dB), common-mode feedback through the source current mirror (offset drops from ~430 mV without CMFB), and a PTAT/CTAT temperature-independent current reference. Sensor in XFAB 1 µm SOI; readout in XFAB 0.13 µm (monolithic, input bias 350 mV) or 0.18 µm (chiplet, input bias 1.1 V). Measured with 2.5 V on the heater, 14 ppm ethanol at 190 °C. Conclusion: give up the monolithic system-on-chip and use a chiplet (separate sensor and readout dies), since the two technologies conflict.

**Ashkar et al. 2025 (Pd-Pt).** Compares Pd, Pt and Pd-Pt nanoparticle catalysts for ethylene and ethanol. Pd-Pt ignites at lower temperature, has the lowest activation energy, and gives higher sensitivity, so heater power is lower. Ethylene 5–1000 ppm on one sensor, with different heater settings for low and high concentrations. Die layout and differential VDS measurement between active and blind pixels described clearly (Figures 1–3).

**TinyML drift compensation 2025, Chemosensors.** Temporal CNN with a Hadamard spectral transform, quantized (>70 % smaller) to run on the embedded GMOS system for sub-ppm ethylene monitoring without recalibration. Not downloaded; author list not verified.

**Ashkar et al. 2025, XPS.** Surface chemistry of the Pt nanoparticle layer under indoor and outdoor exposure. Heating restores catalyst activity; a filter is needed to keep contaminants off. Relevant to the heater cleaning cycle and the package.

## 3. Conference papers on GMOS

| Year | Paper | PDF |
|------|-------|-----|
| 2019 | Shlenkevitch et al., *Catalytic gas sensor based on micro machined CMOS transistor*, IEEE COMCAS 2019, Tel Aviv | not downloaded |
| 2019 | Avraham et al., *Modeling the thermal performance of a packaged MEMS thermal sensor at wide pressure range for IoT applications*, IEEE COMCAS 2019 | not downloaded |
| 2020 | Shlenkevitch et al., *The GMOS: towards a gas sensor for smart phones*, 2nd Conf. Chemical Sensors for Wearable Devices, Haifa | not online |
| 2020 | Shlenkevitch et al., *Reducing food waste with a tiny CMOS-MEMS gas sensor, dubbed GMOS*, Eng. Proc. 2, 36 (ECSA-7) | not downloaded |
| 2022 | Krayden et al., *CMOS-MEMS gas sensor dubbed GMOS for selective analysis of gases with tiny edge machine learning*, Eng. Proc. 27, 81 (ECSA-9) | not downloaded |

- **COMCAS 2019 (catalytic gas sensor):** early GMOS results; content not checked.
- **ECSA-7 2020 (food waste):** ethylene detection with Pt and Pt/TiO2 nanoparticle catalysts, 1–100 ppm, sensitivity reported as 40 mV/ppm; aimed at the food supply chain.
- **ECSA-9 2022 (TinyML):** first version of the Krayden 2023 work; Arduino + Edge Impulse classifier for ethanol and acetone.

## 4. Patents

- Y. Nemirovsky, *Gas sensing device and a method for sensing gas*, US 2017/0205366 A1, 2017 (TODOS-Technion).
- Y. Nemirovsky, A. Nemirovsky, S. Melman, *Gas sensing device having distributed gas sensing elements and a method for sensing gas*, US 2019/0011415 A1, 2019.

## 5. TMOS background (the thermal sensor inside GMOS)

These describe the suspended subthreshold transistor as a thermal/IR sensor. They give the temperature coefficient of current, noise and self-heating that set the GMOS signal.

- E. Socher, S. M. Beer, Y. Nemirovsky, *Temperature coefficient of current of CMOS SOI transistors for sensing applications*, IEEE TED 52(12), 2784–2790, 2005.
- L. Gitelman, S. Stolyarova, S. Bar-Lev, Z. Gutman, Y. Ochana, Y. Nemirovsky, *CMOS-SOI-MEMS transistor for uncooled IR imaging*, IEEE TED 56(9), 1935–1942, 2009.
- M. Malits, D. Corcos, A. Svetlitza, D. Elad, Y. Nemirovsky, *Thermal performance of CMOS-SOI transistors from weak to strong inversion*, IEEE Instrum. Meas. Mag., 2012.
- Y. Nemirovsky, A. Svetlitza, I. Brouk, S. Stolyarova, *Nanometric CMOS-SOI-NEMS transistor for uncooled THz sensing*, IEEE TED 60(5), 1575–1583, 2013.
- A. Zviagintsev, I. Brouk, I. Bloom, Y. Nemirovsky, *Self-heating effects in CMOS-SOI-NEMS transistors for uncooled passive IR sensors*, IEEE COMCAS 2015.
- T. Saraf et al., *CMOS-SOI-MEMS uncooled infrared security sensor with integrated readout*, IEEE J. Electron Devices Soc. 4(3), 2016. Earlier TMOS sensor with on-chip readout.
- M. Malits, Y. Nemirovsky, *Nanometric integrated temperature and thermal sensors in CMOS-SOI technology*, Sensors 17, 2017.
- A. Zviagintsev, T. Blank, I. Brouk, I. Bloom, Y. Nemirovsky, *Modeling the performance of nano machined CMOS transistors for uncooled IR sensing*, IEEE TED, 2017 (volume not verified).
- A. Zviagintsev et al., *Micro-machined CMOS-SOI transistor (TMOS) thermal sensor operating in air*, IEEE COMCAS 2017. TMOS in air rather than vacuum, the condition GMOS runs in.
- Wafer-level packaged CMOS-SOI-MEMS thermal sensor, ECSA-7 2020 (Sciforum manuscript 8191; title and authors not verified).

The group's earlier thermoelectric, pyroelectric and bolometer work (1995–2005) and the THz antenna papers are left out; they do not use the TMOS principle.

## 6. Points that matter for this thesis

- **Differential active/blind measurement** is used in every paper. The published front ends are DC: a bridge-like circuit with periodic calibration (Part 4) and an integrated inst-amp with CMFB (Bukshish 2025). No paper uses lock-in detection or modulated heating for the readout. The duty-cycled heating in Part 3 is for operating temperature control, not demodulation.
- **Bias point**: subthreshold, three-terminal transistor, current-source biased; the published DC input levels are 350 mV and 1.1 V, depending on the readout process.
- **Heater**: 0.5–3.5 V, ~600 Ω at room temperature (Part 3); 2.5 V in the readout measurement. Compare with `schematics/LIA-Readout/docs/requirements.md` before citing a value.
- **Signal model**: v_sig = (dV_DS/dT) · P_reaction / G_th (Part 2, Part 4, Bukshish 2025). The readout paper also expresses it per ppm.
- **System level**: Part 2 says a board-level system would be reported later; the readout paper argues for a chiplet. This thesis's discrete lock-in board fills that gap.
- **Values that disagree between papers**: pixel size (213, 300, 384 µm), the TED 2018 page range, and the reported ethylene range. Cite the specific paper for each value.
