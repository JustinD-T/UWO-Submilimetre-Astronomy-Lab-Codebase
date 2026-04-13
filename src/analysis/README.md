# `src/analysis` – Data Processing & Visualization

This module provides all post-acquisition analysis tools: data loading, signal processing, visualization, multi-experiment comparison, and signal simulation.

---

## Files

| File | Purpose |
|------|---------|
| `QuickStart.py` | Interactive launcher for analysis workflows |
| `Utilities.py` | Core data loading, processing, and mathematical utilities |
| `Graphing.py` | Signal plotting and noise characterization |
| `Comparison.py` | Multi-experiment overlay and comparison |
| `SignalSim.py` | Synthetic signal simulation for validation |

---

## `Utilities.py`

The foundational module. All other analysis scripts import from here.

### Data Loading

```python
from Utilities import loadData

# From raw CSV
powers, spectral_axis, pressure, metadata = loadData('path/to/run.csv')

# From pre-processed numpy directory
powers, spectral_axis, pressure, metadata = loadData('path/to/run_pickled_data/')
```

`loadData` accepts either a `.csv` log file or a directory containing pre-saved `.npy` arrays. When loading from CSV, it optionally pickles the arrays to disk for faster future access (`create_pickled=True` by default).

**Returns:**

| Variable | Shape | Description |
|----------|-------|-------------|
| `powers` | `(n_freqs, n_measurements)` | Power readings in dBm |
| `spectral_axis` | `(n_freqs,)` | Frequency axis in Hz |
| `pressure` | `(n_measurements,)` | Pressure at each sweep |
| `metadata` | `dict` | Instrument settings from CSV header |

### Key Processing Functions

| Function | Description |
|----------|-------------|
| `binData(powers, bin_factor)` | Reduces frequency resolution by averaging adjacent bins |
| `subtractBaseline(powers, spectral_axis, deg, n_sub)` | Fits and removes a polynomial baseline from each sweep |
| `cleanData(powers, sigma)` | Sigma-clip outlier sweeps from the data stack |
| `truncData(powers, spectral_axis, ...)` | Clips frequency ends, offsets center frequency, slices measurement range |
| `computeNoiseIntegral(powers, spectral_axis, freq_center, sigma)` | Integrates power in a Gaussian window around the center frequency; tracks noise floor vs. measurement number |

### Baseline Subtraction

Baseline subtraction fits a polynomial of degree `deg` to the non-signal region of each spectrum sweep, then subtracts it. The `n_sub` parameter controls the window size used for the fit. This is the primary method for removing the smooth instrumental background before looking for a molecular signal.

---

## `Graphing.py`

Generates standardized figures for individual experiment runs.

### Functions

#### `plotNoiseVsTimeAndMeasurement(powers, spectral_axis, meta, sigma, save_fig=False)`

Plots the integrated noise floor as a function of measurement number and elapsed time (dual x-axis). Used to verify that noise is averaging down correctly (∝ 1/√N for radiometric averaging).

**Output:** `noise_vs_time_measurement.png`

#### `plotSignal(powers, spectral_axis, meta, sigma, deg, n_sub, save_fig=False)`

Plots the averaged, baseline-subtracted spectrum with the fitted baseline overlaid. This is the primary diagnostic to check for a molecular signal at the center frequency.

**Output:** `signal_plot.png`

#### `plotBaselineFits(powers, spectral_axis, meta, deg, n_sub, save_fig=False)`

Visualizes the polynomial baseline fits across individual sweeps. Useful for diagnosing unstable baselines or drift.

**Output:** `baseline_fits.png`

### Typical Usage

```python
from Utilities import loadData, cleanData, subtractBaseline
from Graphing import plotSignal, plotNoiseVsTimeAndMeasurement

powers, freqs, pressure, meta = loadData('path/to/data/')
powers_clean = cleanData(powers, sigma=3.0)

plotSignal(powers_clean, freqs, meta, sigma=3.0, deg=5, n_sub=50, save_fig=True)
plotNoiseVsTimeAndMeasurement(powers_clean, freqs, meta, sigma=3.0, save_fig=True)
```

---

## `Comparison.py`

Loads multiple experiment runs and overlays them for direct comparison. Useful for comparing signal vs. no-signal runs, different amplifier configurations, or before/after procedural changes.

### Config-Based Usage (recommended)

```python
from Comparison import Comparison

comp = Comparison(config=my_config_dict)
comp.plot_comparison()
```

Config format (see `configs/comparison/TEMPLATE.json`):
```json
{
  "paths": ["path/to/run_A/data/", "path/to/run_B/data/"],
  "normalize": false,
  "save_path": "experiments/my_experiment/figures/comparisons/",
  "sigma": 3.0,
  "baseline_deg": 5,
  "baseline_window_size": 50,
  "bin_factor": 4,
  "offset_center_freq": false,
  "clip_freq_ends": false,
  "truncate_measurements": false
}
```

### Terminal Usage

```python
comp = Comparison(
    paths=["run_A/data/", "run_B/data/"],
    savepath="figures/comparisons/",
    processing_settings={
        'sigma': 3.0,
        'deg': 5,
        'n_sub': 50,
        'bin_factor': 4,
        'OFFSET_CENTER': None,
        'TRUNCATE_ENDS': None,
        'SLICE_DATA': None,
        'ZERO_CENTER': None
    }
)
```

You will be prompted to rename each dataset for the legend (e.g. "With CO", "Without CO").

---

## `SignalSim.py`

Generates synthetic spectrum data to validate the analysis pipeline and produce example figures without requiring real lab data.

Simulated data mimics the structure of real acquisition output, including realistic noise characteristics, optional injected molecular signals, and the same power/frequency array format that `Utilities.loadData` returns.

### Usage

```python
from SignalSim import simulate_run

powers_sim, freqs_sim = simulate_run(
    n_measurements=500,
    n_freqs=401,
    center_freq=2.5e9,
    span=1e8,
    inject_signal=True,
    signal_amplitude=0.05,
    noise_level=1.0
)
```

Simulated data can then be passed directly into any `Graphing` or `Comparison` function for testing.

---

## `QuickStart.py`

Interactive wrapper that guides you through loading a dataset and generating standard figures. Intended usage point.

```bash
cd src/analysis
python QuickStart.py
```

---

## Typical Post-Run Workflow

```
1. Run ends → end_protocol() organizes data into data/ and experiments/
2. cd src/analysis && python QuickStart.py
3. Load the new experiment's data/ folder
4. Generate noise plot → verify noise is averaging down
5. Generate signal plot → check for signal at center frequency
6. If comparing runs, edit a comparison config and run Comparison
8. Fill in experiments/<run>/notes.md
```