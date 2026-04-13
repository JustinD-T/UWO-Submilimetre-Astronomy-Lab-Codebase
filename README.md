# Quantum Subradiance Experiment – Submillimetre Astronomy Laboratory
**Western University | Department of Physics and Astronomy**  
**PI:** Prof. Martin Houde | **Contact:** jdomaga2@uwo.ca

---

## Project Overview

This repository contains all code, data, procedures, and documentation for the experimental investigation of **steady-state quantum subradiance** as a potential mechanism for dark matter.

The experiment previously targeted the **J=3→2 rotational transition of Carbon Monoxide (CO) at 345.796 GHz**, with current work investigating Acetonitrile (CH3CN) as an alternative. A millimetre-wave beam irradiates a custom-built vacuum chamber filled with CO gas. A spectrum analyzer monitors thermal emission perpendicular to the incident beam. If the theory (Houde & Rajabi, 2024) is correct, the thermal emission should be suppressed — the gas "goes dark" — demonstrating a quantum optical mechanism by which ordinary baryonic matter can mimic the observable properties of dark matter.

> **Key reference:** Houde, M. & Rajabi, F. (2024). *Quantum coherence and the invisible Universe: Subradiance as a dark matter mechanism.* arXiv:2412.16663

---

## Repository Structure

```
.
├── compressed_data # Contains compressed /data folder
|   ├── data.7z.00x # Partioned 7z compressed data folder
|
├── src/                    # All source code
│   ├── communication/      # Instrument drivers and data acquisition
│   ├── analysis/           # Data processing, visualization, simulation
│   └── tools/              # Utility scripts (e.g. file structure printer)
│
├── configs/                # JSON configuration files for instruments
│   ├── experimental/       # Active configs used during data runs
│   ├── comparison/         # Configs for the Comparison analysis tool
│   └── plotting/           # Configs for the Graphing analysis tool
│
├── data/                   # Processed experimental data (git ignored)
│   └── <timestamp>_<user>_<desc>/
│       ├── <timestamp>.csv         # Raw log file
│       └── data/                   # Pre-processed numpy arrays
│           ├── powers.npy
│           ├── freqs.npy
│           ├── pressure.npy
│           └── metadata.json
|
├── documentation/
│   ├── figures & diagrams
│   |   ├── Gas Cell Diagram.drawio.svg
│   |   ├── RF Chain Digram.svg
|   |
│   ├── reports
│   |   ├── Domagala-Tang, Justin_SE Final Report.pdf
│   |   ├── JDT_Interim_Report.pdf
│   |   ├── Lab_Calculations.pdf
│   |   ├── Quantum coherence and the invisible Universe_Subradiance as a Dark Matter Mechanism.pdf
│   |   └── SE Report Presentation - Justin DT.pdf
│   ├── README.md
|
├── experiments/            # Experiment-level records (figures, notes, config)
│   └── <timestamp>_<user>_<desc>/
│       ├── notes.md                # Experimenter notes (fill in after each run)
│       ├── figures/
│       │   ├── plots/
│       │   └── comparisons/
│       └── data/
│           ├── config.json         # Config used for this run
│           ├── metadata.json       # Instrument metadata snapshot
│           └── experimental_data   # Symlink → data/<run>/data/
│
├── procedures/             # Step-by-step lab procedures (Markdown)
│   ├── P0_Shutdown_Protocol.md
│   ├── P1_CH3CN_Detection.md
│   ├── P1I_CH3CN_Detection_Endcap.md
│   ├── P1II_CH3CN_Detection_Heating.md
│   ├── P2_CO_Detection.md
│   ├── P3_Vaccum_Stability.md
│   └── P4_Incident_Signal_Classification.md
│
├── old_data/               # Legacy data from previous experimental iterations, zipped to .7z and partitioned
│   ├── ExperimentLogs/     # Raw CSVs and pickled arrays from older runs
│   └── Experiments/        # Organized older experiment folders with figures
│
└── temp_logs/              # Temporary storage for in-progress data acquisition
                            # Files here are moved to data/ at end of each run
```

---

## Quick Start

### 1. Acquire Data

```bash
cd src/communication
python QuickStart.py
```

You will be prompted to select a config file from `configs/experimental/`. The system will then begin recording. Press **Enter** or **Ctrl+C** to stop and trigger post-processing.

### 2. Analyze Data

```bash
cd src/analysis
python QuickStart.py
```
- Use verbose terminal to compare multiple different experiments
- Use verbose terminal to analyze a specfic experiment

---

## Procedures

All experimental procedures are in `/procedures/`. Always consult the relevant procedure before starting a run. The procedure numbering is:

| ID   | Procedure                          |
|------|------------------------------------|
| P0   | Shutdown Protocol                  |
| P1   | CH₃CN (Acetonitrile) Detection     |
| P1I  | CH₃CN Detection (Endcap variant)   |
| P1II | CH₃CN Detection (Heating variant)  |
| P2   | CO Detection                       |
| P3   | Vacuum Stability Test              |
| P4   | Incident Signal Classification     |

---

## Dependencies

### Python Packages

| Package | Used in | Purpose |
|---------|---------|---------|
| `pyvisa` | `SpectrumAnalyzer.py` | VISA communication with the Agilent E4407B spectrum analyzer |
| `pyserial` | `PressureSensor.py` | Serial (RS-232) communication with the Pfeiffer vacuum gauge |
| `numpy` | All analysis modules | Array operations, `.npy` data storage and loading |
| `pandas` | `Utilities.py` | CSV parsing of raw experiment log files |
| `scipy` | `Utilities.py`, `Graphing.py`, `SignalSim.py` | Optimization (`scipy.optimize`), signal processing (`scipy.signal`), physical constants (`scipy.constants`) |
| `matplotlib` | `Utilities.py`, `Graphing.py`, `SignalSim.py`, `Comparison.py` | All figure generation |
| `Pillow` | `Graphing.py` | Evolution figure generation |

Install all Python packages with:
```bash
pip install pyvisa pyserial numpy pandas scipy matplotlib Pillow
```

### System-Level Requirements

**VISA Backend (for spectrum analyzer)**  
A VISA backend must be installed separately — `pyvisa` is only the Python wrapper. Either of the following works:

- **NI-VISA** (recommended): [Download from National Instruments](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html)
- **pyvisa-py** (pure Python, no NI install required — limited compatibility):
  ```bash
  pip install pyvisa-py
  ```
  Note: `pyvisa-py` may have issues with some GPIB adapters. If the spectrum analyzer connects via GPIB-USB, NI-VISA is more reliable.

**Serial Driver (for Pfeiffer gauge)**  
The Pfeiffer vacuum gauge communicates via RS-232 serial (wrapped in `pyserial`). On Windows, direct download and association is sometimes required. On Linux, ensure your user is in the `dialout` group:
```bash
sudo usermod -aG dialout $USER
```

Verify the correct COM port (Windows) or `/dev/ttyUSB*` / `/dev/ttyS*` path (Linux) and set it in your config under `pressure_sensor.serial.port`.

**7-Zip (for compression)**  
A program must be installed separately — https://www.7-zip.org/.


---

## Notes for New Contributors

- **Always fill in `notes.md`** in the experiment folder after every run. Document deviations from procedure, observations, and any anomalies.
- Raw data is written to `temp_logs/` during acquisition and automatically moved and organized on shutdown.
- Never delete files from `data/` or `experiments/` without team consultation.
- The `old_data/` directory is read-only archival — do not modify.