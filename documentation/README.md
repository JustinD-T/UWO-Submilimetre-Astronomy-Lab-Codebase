# `documentation/` – Project Documentation

This directory collects all formal written and presented work produced over the course of the Quantum Subradiance project. These documents serve as the primary academic record of the research and should be kept up to date as new versions are produced.

---

## Files

| File | Description |
|------|-------------|
| `Domagala-Tang, Justin_SE Final Report.pdf` | Final written report submitted for Scholars Electives 2200E |
| `JDT_Interim_Report.pdf` | Interim report submitted mid-cycle for Scholars Electives 2200E |
| `Lab_Calculations.pdf` | Supporting laboratory calculations (signal estimates, noise floor, physical constants, instrument parameters) |
| `Quantum coherence and the invisible Universe_Subradiance as a Dark Matter Mechanism.pdf` | Key theoretical reference: Houde & Rajabi (2024/2025), arXiv:2412.16663 — the foundational paper motivating this experiment |
| `SE Report Presentation - Justin DT.pdf` | Slide deck presented for the Scholars Electives final report presentation |
| `README.md` | This file |

---

## Document Summaries

### Interim Report (`JDT_Interim_Report.pdf`)
Written mid-way through the Scholars Electives research cycle. Covers:
- Background and motivation for the subradiance/dark matter hypothesis
- Chamber design history and the transition from NPT fittings to KF-flange connectors
- RF setup overview (signal chain, subharmonic mixer, spectrum analyzer)
- Python data acquisition pipeline and its dead-time optimization (~4% instrumental dead-time achieved)
- Preliminary CO detection results and next steps

### Final Report (`Domagala-Tang, Justin_SE Final Report.pdf`)
The complete written submission for Scholars Electives 2200E. Supersedes the interim report and constitutes the primary academic deliverable of the project.

### Final Presentation (`SE Report Presentation - Justin DT.pdf`)
Slide deck accompanying the final report presentation. Structured around five sections: background, theory, experimental overview, preliminary results, and conclusion/next steps. Contains figures from the data acquisition pipeline and signal simulation.

### Lab Calculations (`Lab_Calculations.pdf`)
Working document containing the quantitative underpinning of experimental design decisions. Includes:
- Expected thermal emission signal strength estimates
- Noise floor projections vs. integration time
- Instrument parameter justifications (RBW, VBW, sweep time, attenuation)
- Physical constants and molecular transition data used in `SignalSim.py`

### Houde & Rajabi — Key Reference
The theoretical paper this entire experiment is designed to test. Should be consulted when interpreting any signal results or when explaining the physical motivation of the experiment. The relevant prediction: a molecular gas irradiated by an anisotropic radiation field at a resonant transition frequency will enter a subradiant state in which thermal emission is suppressed perpendicular to the beam.

---

## Notes

- Rights to materials remain to the author, these are provided as reference and should not be modified or re-published in any form. 