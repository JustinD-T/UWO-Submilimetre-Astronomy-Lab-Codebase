# `src/communication` – Instrument Drivers & Data Acquisition

This module handles all real-time communication with lab instruments during an experimental run. It connects to the **Agilent E4407B Spectrum Analyzer** and the **vacuum pressure sensor**, coordinates their data streams, and writes everything to disk.

---

## Files

| File | Purpose |
|------|---------|
| `QuickStart.py` | **Main entry point.** Interactive launcher for data acquisition. |
| `StartCommunicationMinimal.py` | Core acquisition engine (`CommunicationMaster` class + threading architecture). |
| `SpectrumAnalyzer.py` | VISA driver for the Agilent E4407B spectrum analyzer. |
| `PressureSensor.py` | Serial driver for the pressure gauge. |

---

## Architecture

Data acquisition uses a **multi-threaded pipeline** to maximize instrument duty cycle:

```
┌─────────────────────────────────┐
│   SPECTRUM THREAD (tight loop)  │
│  initiate → wait OPC → read →   │
│  push to spec_queue             │
└──────────────┬──────────────────┘
               │ spec_queue
┌──────────────▼──────────────────┐
│    COORDINATOR THREAD (main)    │
│  pop spectrum result            │
│  read pressure (fast, serial)   │
│  compute efficiency metrics     │
│  push to write_queue            │
└──────────────┬──────────────────┘
               │ write_queue
┌──────────────▼──────────────────┐
│     CSV WRITER THREAD           │
│  format row → append → flush    │
└─────────────────────────────────┘
┌─────────────────────────────────┐
│     STDIN WATCHER THREAD        │
│  blocks on input() → sets       │
│  stop_event on Enter key        │
└─────────────────────────────────┘
```

**Key design principle:** The spectrum analyzer is never left idle. As soon as one sweep completes, the next is initiated immediately. Pressure reads are interleaved in the coordinator thread (serial read takes ~3 ms). CSV writes are fully off the hot path — a slow disk can never stall acquisition.

---

## Usage

### Standard (recommended)
```bash
python QuickStart.py
```
Prompts you to select a config from `configs/experimental/`, then starts the acquisition loop. Press **Enter** or **Ctrl+C** to stop cleanly.

### Programmatic
```python
from StartCommunicationMinimal import CommunicationMaster, load_config

config = load_config(r'configs/experimental/Config_HS.json')
master = CommunicationMaster(config, log_folder=r'temp_logs')
master.run()
```

---

## `SpectrumAnalyzer.py`

A VISA wrapper around the Agilent E4407B (9 kHz–26.5 GHz ESA-E Series).

**Constructor:** `SpectrumAnalyzer(config, callback)`
- `config`: the `spectrum_analyzer` block from your JSON config
- `callback`: a function `(log_type: str, message: str)` for error/message routing

On initialization, every instrument setting is **written and read back** with retry logic (3 attempts, 2.5 s between retries) to confirm it was applied correctly. A settling sweep is then performed and discarded before real acquisition begins.

**Key methods:**

| Method | Returns | Description |
|--------|---------|-------------|
| `get_amplitudes()` | `dict` | Initiates one sweep, waits for OPC, returns amplitude array + timestamp |
| `get_instrument_data()` | `dict` | Full snapshot of current instrument settings |
| `get_spectral_axis()` | `list[float]` | Frequency axis in Hz, computed at init |

**`get_amplitudes()` return dict:**
```python
{
    "N_pts":           int,    # Number of frequency points
    "Amplitudes":      list,   # Power values in dBm (length = N_pts)
    "Timestamp":       float,  # Unix timestamp at fetch
    "_diag_fetch_ms":  float   # Diagnostic: total fetch time in ms
}
```

---

## `PressureSensor.py`

Serial driver for the pressure gauge connected to the vacuum chamber.

**Key methods:**

| Method | Returns | Description |
|--------|---------|-------------|
| `get_reading()` | `dict` | Latest pressure reading with value and unit |
| `disconnect()` | — | Cleanly closes the serial connection |

**`get_reading()` return dict:**
```python
{
    "pressure": float,  # Pressure value
    "unit":     str     # Unit string, e.g. "mbar"
}
```

If the pressure sensor fails mid-run, `CommunicationMaster` catches the exception, logs a warning, and continues recording spectrum-only data with `NaN` in the pressure columns.

---

## Post-Run: `end_protocol()`

Called automatically on shutdown. Guides you through:

1. **Optional raw file deletion** (with double-confirmation)
2. **Metadata collection:** experimenter name/initials, experiment description, procedure number
3. **File organization:** moves the raw CSV from `temp_logs/` → `data/<timestamp>_<user>_<desc>/`
4. **Array pickling:** saves `powers.npy`, `freqs.npy`, `pressure.npy`, `metadata.json` to `data/.../data/`
5. **Experiment folder creation:** creates `experiments/<timestamp>_<user>_<desc>/` with a symlink back to the data, a config copy, and a pre-populated `notes.md`

> ⚠️ **Always fill in `notes.md`** in the experiment folder after every run.

---

## Configuration

All instrument settings are read from a JSON config file. See `configs/experimental/` for working examples. The relevant blocks are:

```json
{
  "spectrum_analyzer": {
    "visa_backend": null,
    "visa": {
      "resource_string": "GPIB0::18::INSTR",
      "center_frequency": 2500000000,
      "span": 100000000,
      "num_points": 401,
      "sweep_time": 5000,
      ...
    },
    "commands": { ... }
  },
  "pressure_sensor": {
    "port": "COM3",
    ...
  }
}
```

See `configs/README.md` for full field documentation.