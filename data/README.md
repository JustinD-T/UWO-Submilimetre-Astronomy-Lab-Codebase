# `data/` – Processed Experimental Data

This directory contains all experimental data that has been acquired, validated, and organized. Each subdirectory corresponds to a single data acquisition run and is created automatically by `end_protocol()` at the end of a recording session.

> **Do not manually add or modify files in this directory.** Data is managed by the acquisition pipeline (`src/communication/StartCommunicationMinimal.py`).

---

## Directory Structure

```
data/
└── <timestamp>_<user>_<desc>/       # One folder per run
    ├── <timestamp>_<user>_<desc>.csv  # Raw log file
    └── data/                          # Pre-processed numpy arrays
        ├── powers.npy                 # Power data (float32, shape: n_freqs × n_measurements)
        ├── freqs.npy                  # Frequency axis (float64, shape: n_freqs)
        ├── pressure.npy               # Pressure readings (float64, shape: n_measurements)
        └── metadata.json              # Instrument settings snapshot
```

### Naming Convention

Folder names follow the format: `YYYYMMDD-HHMMSS_<INITIALS>_<Description>`

Examples:
- `20260411-191741_JDT_CO_Detection`
- `20260401-154733_JDT_CH3CN_Baseline`

---

## File Descriptions

### `<timestamp>.csv` — Raw Log File

The primary record of the experiment. Contains:
- **Comment header lines** (prefixed with `#`): instrument metadata including center frequency, span, sweep time, RBW/VBW, number of points, etc.
- **Data rows**: one row per spectrum sweep, with columns for timestamp, elapsed time, cycle count, efficiency percentage, pressure, and one column per frequency bin (labeled `<freq_Hz> Hz`).

This file is the source of truth. The `.npy` arrays are derived from it.

### `powers.npy`

2D array of power readings in dBm.
- Shape: `(n_freqs, n_measurements)`
- Each column is one complete spectrum sweep.
- Load with: `np.load('powers.npy')`

### `freqs.npy`

1D array of the frequency axis in Hz.
- Shape: `(n_freqs,)`
- Computed from the instrument's start/stop frequency and number of points at acquisition time.

### `pressure.npy`

1D array of pressure readings, one per sweep.
- Shape: `(n_measurements,)`
- Units are stored in `metadata.json`.
- Values may be `NaN` if the pressure sensor failed during the run.

### `metadata.json`

JSON snapshot of all instrument settings at the time of acquisition. Parsed from the CSV header. Includes fields such as:

```json
{
  "Center Frequency (Hz)": "2500000000.0",
  "Span": "100000000.0",
  "Sweep Time (ms)": "5000.0",
  "RBW (Hz)": "1000000.0",
  "VBW (Hz)": "100000.0",
  "Number of Points": "401",
  "Attenuation (dB)": "20.0",
  "Detector Type": "AVER",
  "Amplitude Space": "LOG"
}
```

---

## Loading Data

Use `Utilities.loadData()` from `src/analysis/`:

```python
from Utilities import loadData

# Load from the numpy directory (fast)
powers, freqs, pressure, metadata = loadData('data/20260411-191741_JDT_CO_Detection/data/')

# Or load from the raw CSV (slower)
powers, freqs, pressure, metadata = loadData('data/20260411-191741_JDT_CO_Detection/20260411-191741_JDT_CO_Detection.csv')
```

---

## Template

A `template/` folder is included as a reference example showing the expected file format and naming conventions.

---

## Storage Notes

- numpy `.npy` files are significantly faster to load than the raw CSV (especially for long runs with many sweeps).
- For very long runs (hours), the CSV can be several hundred MB. The `.npy` arrays are substantially more compact.
- If a run's `.npy` files are missing but the `.csv` exists, regenerate them with `loadData(csv_path, create_pickled=True)`, which will generate the pickled files in the same folder, which can be replaced in the data folder.