# GMOS Testing: What Is New in This Work

Previous GMOS work from the Technion group read out the sensor essentially at DC. The GMOS transistor was biased in subthreshold, the heater was operated in a pulsed, duty-cycled manner, and the gas response was extracted as a change in drain voltage or current at a fixed operating point, with reported sensitivities of roughly 1.8–2.5 mV/ppm for ethanol. Noise and drift were handled mainly after acquisition, for example by differential comparison of pixels. In such a DC scheme the weak thermal signal sits at low frequency, where 1/f noise, offset and slow thermal drift of the transistor are strongest, so these effects are likely to set the practical detection limit.

The new approach in this project moves the measurement into the frequency domain. A small sinusoidal excitation is superimposed on the DC gate bias from a commertial lock-in-amplifier device (SR860) reference output, and the readout becomes a lock-in measurement of the differential small-signal transconductance of the active and blind transistors, instead of a DC level. Each drain is connected through a series resistor resistor, the two drain nodes are fed to a lab instrumentation differential amplifier with a 300 Hz–1 kHz band-pass (SR560), and the SR860 then measures the magnitude R and phase θ at the modulation frequency. The signal is therefore moved above the 1/f corner (about 200 Hz) and narrowed to a very small detection bandwidth. The heater is also driven with a constant DC voltage, which replaces the pulsed heating of earlier work. The principle can be written as


```latex
R \propto \left(g_{m,A} - g_{m,B}\right)\,\delta V_{GS}\,R_D\,G_{\mathrm{amplifier}}
```

Here the differential transconductance reflects the temperature difference caused by the combustion heat, because `gm` depends on pixel temperature in subthreshold.

The practical advantage is that common-mode contributions (supply, ambient temperature, heater fluctuations) are rejected twice: once by the active/blind differential pair and once by the narrow-band synchronous detection. The phase θ adds a second channel that carries information on reactive elements in the signal path and can be used for calibration. The trade-off is that several parameters that were fixed implicitly in DC work now become design variables, namely the modulation frequency, the AC amplitude (and its harmonic distortion), the gate DC bias, the load resistance relative to the transistor output resistance, and the quality of current matching between the pixels. Most of these have so far been set empirically and not yet optimized against the noise-equivalent temperature difference, which is the main route to improved sensitivity. The same principle is also the basis for the planned compact LIA readout PCB, which is intended to replace the bench instruments (SR860, SR560, lab supplies) in a deployable system.

