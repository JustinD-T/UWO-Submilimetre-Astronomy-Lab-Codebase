# `configs/` – Instrument & Analysis Configuration Files

All experiment configurations are stored here as JSON files. Separating configuration from code means you can adjust instrument settings, processing parameters, or file paths without modifying any source files.

---

## Directory Structure

```
configs/
├── experimental/       # Active instrument configs used during data acquisition
│   ├── Config_HR.json  # High-Resolution sweep configuration
│   ├── Config_HS.json  # High-Speed sweep configuration
│   └── Config_WIDE.json # Wide-span survey configuration
│
├── comparison/         # Configs for the Comparison analysis tool
│   ├── default.json
│   └── TEMPLATE.json
│
├── plotting/           # Configs for the Graphing analysis tool
    ├── default.json
    └── TEMPLATE.json
```

---

## Experimental Configs (`configs/experimental/`)

These are loaded by `QuickStart.py` (communication) and passed to `CommunicationMaster`. Config naming convention:

| Suffix | Meaning |
|--------|---------|
| `_HR`  | High Resolution — slow sweep, narrow span, more frequency points |
| `_HS`  | High Speed — fast sweep, optimized for maximum measurement cadence |
| `_WIDE`| Wide span — broad survey of the full available frequency range |

### Structure

```json
{
  "spectrum_analyzer": {
    "visa_backend": null,
    "visa": {
      "resource_string": "GPIB0::18::INSTR",
      "timeout": 15000,
      "center_frequency": 2500000000,
      "span": 100000000,
      "num_points": 401,
      "reference_level": 0,
      "power_unit": "DBM",
      "detector_mode": "AVER",
      "attenuation": 20,
      "RBW": 1000000,
      "VBW": 100000,
      "amplitude_space": "LOG",
      "sweep_time": 5000,
      "auto_sweep_time": 0,
      "auto_sweep": "OFF",
      "display_on": "ON",
      "averaging_state": "OFF",
      "pre_amp": "OFF"
    },
    "commands": {
      "set_center_frequency":   "SENS:FREQ:CENT value",
      "query_center_frequency": "SENS:FREQ:CENT?",
      ...
    }
  },
  "pressure_sensor": {
    "port": "COM3",
    "baud_rate": 9600,
    "timeout": 2
  },
  "acquisition": {
    "gas_correction_factor": null,
    "logging_enabled": true,
    "spectrum_enabled": true,
    "pressure_enabled": true,
    "verbose": false
  }
}
```

### Key `visa` Parameters

| Parameter | Unit | Description |
|-----------|------|-------------|
| `center_frequency` | Hz | Center of the sweep band |
| `span` | Hz | Total frequency span |
| `num_points` | — | Number of frequency bins per sweep |
| `sweep_time` | ms | Duration of one sweep (ignored if `auto_sweep_time: 1`) |
| `auto_sweep_time` | 0/1 | Let instrument choose sweep time automatically |
| `RBW` | Hz | Resolution bandwidth — affects sensitivity vs. speed |
| `VBW` | Hz | Video bandwidth — post-detection smoothing |
| `attenuation` | dB | Input attenuator setting |
| `detector_mode` | string | `AVER` (average), `SAMP` (sample), etc. |
| `pre_amp` | `ON`/`OFF` | Enable internal preamplifier for low-signal runs |
| `reference_level` | dBm | Top of the display scale |

> **Sweep Time vs. Sensitivity Trade-off:** Longer sweep times increase integration per sweep but reduce the number of measurements per unit time. For the subradiance detection goal, a high measurement cadence with moderate sweep time is preferred, relying on post-processing averaging to reduce noise.

---

## Comparison Configs (`configs/comparison/`)

Used by `src/analysis/Comparison.py` to define multi-run overlay plots.

```json
{
  "normalize": false,
  "save_path": "experiments/my_comparison/figures/comparisons/",
  "sigma": 3.0,
  "baseline_deg": 5,
  "baseline_window_size": 50,
  "bin_factor": 4,
  "offset_center_freq": false,
  "clip_freq_ends": false,
  "truncate_measurements": false
}
```

| Field | Description |
|-------|-------------|
| `normalize` | Normalize experiment integration time, binning, etc. to eachother |
| `sigma` | Width around central point to ignore in reduction |
| `baseline_deg` | Polynomial degree for baseline subtraction |
| `baseline_window_size` | Number of adjacent measurements to average for baseline |
| `bin_factor` | Frequency binning factor (reduces noise, lowers resolution) |
| `offset_center_freq` | Shift frequency axis so center = 0 (or `false` to disable) |
| `clip_freq_ends` | Frequency width to clip from each end (or `false`) |
| `truncate_measurements` | `{"start_index": N, "end_index": M}` to use a subset of sweeps |

---

## Plotting Configs (`configs/plotting/`)

Used by `src/analysis/Graphing.py` for individual run figure generation. Same processing fields as comparison configs but for a single dataset.

---

## Adding a New Config (Plotting & Comparison)

1. Run analysis/QuickStart.py
2. Navigate terminal interface and select Y to create new config
3. Fill in fields, which will automatically be generated into a new comparison/plotting config.

### Adding a New Config (Experimental)
1. Copy an existing config and adjust given settings, ensure setting changes are compatable (eg. $n_{pts}*RBW=SPAN$).
2. Rename copied file with appropriate title
3. Adjust description parameter to appropriately reflect new usage