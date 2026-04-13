# `src/tools/` – Utility Scripts

Standalone scripts that support project maintenance and navigation. These are not part of the data acquisition or analysis pipeline — they are developer/lab tools for working with the repository itself.

---

## Files

| File | Purpose |
|------|---------|
| `printFileStructure.py` | Prints a formatted tree of the repository's file and directory structure to the terminal |
| `compressData.py` | Three-stage pipeline: converts `.npy`→`.npz`, `.csv`→`.parquet`, then compresses the folder to `.7z` at maximum ratio |
| `decompressData.py` | Full inverse: extracts a `.7z` archive, then restores `.parquet`→`.csv` and `.npz`→`.npy` |
| `verifyIntegrity.py` | Compares an original folder against a decompressed folder to confirm the pipeline is fully lossless |
| `pushData.py` | Interactive data transfer utility — compresses and splits data for push, or reassembles and restores on a remote device |

---

## `printFileStructure.py`

Recursively walks the repository from a given root directory and prints a human-readable directory tree. Useful for:

- Getting a quick overview of the repo layout
- Generating structure snapshots for documentation or lab notes
- Verifying that `end_protocol()` created the expected folder structure after a run
- Sharing the repo layout with collaborators without needing GitHub access

### Usage

```bash
cd src/tools
python printFileStructure.py
```

By default, this prints the tree rooted at the repository root (two levels up from `src/tools/`). The output format matches standard Unix `tree` output and is what was used to generate the structure snapshots in this project's documentation.

### Example Output

```
Quantum-Subradience/
├── configs/
│   ├── experimental/
│   │   ├── Config_HR.json
│   │   ├── Config_HS.json
│   │   └── Config_WIDE.json
│   └── comparison/
│       └── default.json
├── data/
│   └── 20260411-191741_JDT_CO_Detection/
│       ├── 20260411-191741_JDT_CO_Detection.csv
│       └── data/
│           ├── powers.npy
│           ├── freqs.npy
│           ├── pressure.npy
│           └── metadata.json
...
```

### No External Dependencies

`printFileStructure.py` uses only Python standard library modules (`os`, `pathlib`). No pip install required.

---

## `compressData.py`

Three-stage compression pipeline that processes a folder of experimental data for long-term archival. Each stage reduces size before the next, achieving significantly better final compression than a single-pass 7-Zip on raw files. The entire pipeline is **fully lossless**.

```
Step 0  ──► staging copy     (input folder copied; originals never touched)
.npy    ──► .npz             (NumPy savez_compressed — applied to staging copy)
.csv    ──► .parquet         (columnar zstd-19 — applied to staging copy)
staging ──► .7z              (LZMA2 ultra, solid, all cores)
staging ──► deleted          (cleanup on success)
```

**The original input folder is never modified.** All conversion work happens on a temporary staging copy created alongside the input folder (named `<input>_compress_staging`). If the pipeline fails or is interrupted at any point — including a power cut mid-compression — the staging folder is deleted and the originals remain completely intact. The staging folder is also automatically cleaned up on successful completion.

### CSV Preamble Handling

Many lab CSVs contain a metadata preamble (key/value header lines) before the tabular data block. The script detects this automatically: the preamble is saved verbatim to a `<stem>.preamble` sidecar file, and the tabular data is written to `<stem>.parquet`. During decompression, `decompressData.py` prepends the preamble back onto the reconstructed CSV, restoring the original file exactly. Nothing is discarded.

### Why Parquet for CSVs?

Standard CSV stores data row-by-row, so values from the same column are far apart in the byte stream. Parquet transposes this: each column is stored contiguously, then encoded with type-aware algorithms (delta encoding for smooth numerical sequences, dictionary encoding for repeated labels, run-length encoding for repeated values) before the outer compression pass. For typical lab data (frequency sweeps, power arrays, timestamps) this routinely produces **5–20× smaller** files compared to compressing raw CSV directly.

### Usage

```bash
python compressData.py <input_folder> <output.7z> [options]
```

### Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `input_folder` | ✔ | Root folder to process recursively |
| `output.7z` | ✔ | Destination archive path |
| `--7zip-path` | | Full path to `7z.exe` (auto-detected if omitted) |
| `--workers` | | Threads for conversion stages (default: CPU count) |
| `--no-npy` | | Skip `.npy` → `.npz` |
| `--no-csv` | | Skip `.csv` → `.parquet` |
| `--no-compress` | | Convert only; skip the 7-Zip stage |

### Example

```bash
# Full pipeline
python compressData.py C:\data\run_20260411 C:\archives\run_20260411.7z

# Convert only, inspect before archiving
python compressData.py C:\data\run_20260411 C:\archives\run_20260411.7z --no-compress

# Skip CSV conversion (no CSVs in this run)
python compressData.py C:\data\run_20260411 C:\archives\run_20260411.7z --no-csv
```

### 7-Zip Compression Settings

| Flag | Effect |
|------|--------|
| `-mx=9` | Ultra LZMA2 compression |
| `-mmt=on` | All CPU cores |
| `-ms=on` | Solid mode — groups similar files for better ratio |
| `-mfb=64` | Larger fast-bytes; improves ratio for binary/float data |
| `-md=128m` | 128 MB dictionary — requires ~1 GB RAM; reduce to `-md=64m` if memory-constrained |

### External Dependencies

```bash
pip install numpy pandas pyarrow
```

7-Zip — [https://www.7-zip.org/](https://www.7-zip.org/)

---

## `decompressData.py`

The exact inverse of `compressData.py`. Three-stage decompression pipeline:

```
.7z      ──► folder   (7-Zip extraction, multithreaded)
.parquet ──► .csv     (restores tabular data; prepends .preamble if present)
.npz     ──► .npy     (restores original NumPy arrays)
```

The extracted `.parquet`, `.preamble`, and `.npz` files are deleted after successful conversion. Stages 2 and 3 run in parallel across all available CPU cores. The full directory structure inside the archive is preserved.

### Usage

```bash
python decompressData.py <archive.7z> <output_folder> [options]
```

### Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `archive.7z` | ✔ | Path to the `.7z` archive |
| `output_folder` | ✔ | Folder to extract into (created if absent) |
| `--7zip-path` | | Full path to `7z.exe` (auto-detected if omitted) |
| `--workers` | | Threads for conversion stages (default: CPU count) |
| `--no-parquet` | | Skip `.parquet` → `.csv` |
| `--no-npz` | | Skip `.npz` → `.npy` |
| `--no-extract` | | Skip 7-Zip extraction; convert an already-extracted folder |

### Example

```bash
# Full pipeline
python decompressData.py C:\archives\run_20260411.7z C:\data\run_20260411_restored

# Extract only, leave intermediate formats in place
python decompressData.py C:\archives\run_20260411.7z C:\data\restored --no-parquet --no-npz

# Convert an already-extracted folder (e.g. after partial failure)
python decompressData.py C:\archives\run_20260411.7z C:\data\restored --no-extract
```

### `.npz` Format Handling

Restores two formats automatically:

- **Single-array** (default from `compressData.py`, key `"array"`) → `filename.npy`
- **Multi-array** (e.g. created externally with `np.savez`) → `filename_a.npy`, `filename_b.npy`, etc.

### External Dependencies

```bash
pip install numpy pandas pyarrow
```

7-Zip — [https://www.7-zip.org/](https://www.7-zip.org/)

---

## `verifyIntegrity.py`

Compares an original data folder against a decompressed folder to confirm the compression/decompression pipeline is fully lossless. Run this after decompressing an archive to obtain confidence before deleting the original.

### Checks Performed

| File type | Check method |
|-----------|-------------|
| `.npy` | Shape, dtype, and element-wise equality (`np.array_equal`) |
| `.csv` | Row count, column count, column names, and per-cell value equality. Numeric columns use `np.isclose` with configurable tolerances; string columns are compared exactly |
| All other files | SHA-256 hash comparison (binary identity) |

Files present in the original but missing from the decompressed folder, or vice versa, are reported as failures.

### Usage

```bash
python verifyIntegrity.py <original_folder> <decompressed_folder> [options]
```

### Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `original_folder` | ✔ | The original (pre-compression) data folder |
| `decompressed_folder` | ✔ | The decompressed output folder to verify |
| `--workers` | | Parallel workers (default: CPU count) |
| `--no-npy` | | Skip `.npy` checks |
| `--no-csv` | | Skip `.csv` checks |
| `--no-other` | | Skip SHA-256 checks for non-npy/csv files |
| `--rtol` | | Relative tolerance for numeric CSV columns (default: `1e-5`) |
| `--atol` | | Absolute tolerance for numeric CSV columns (default: `1e-8`) |

### Example

```bash
# Full check
python verifyIntegrity.py C:\data\run_20260411 C:\data\run_20260411_restored

# Check only .npy files
python verifyIntegrity.py C:\data\run_20260411 C:\data\run_20260411_restored --no-csv --no-other

# Stricter numeric tolerance
python verifyIntegrity.py C:\data\run_20260411 C:\data\restored --rtol 1e-9 --atol 1e-12
```

### Exit Codes

The script exits with code `0` if all checks pass, or `1` if any check fails. This makes it suitable for use in automated pipelines or scripts:

```bash
python verifyIntegrity.py original/ restored/ && echo "Safe to delete original"
```

### External Dependencies

```bash
pip install numpy pandas pyarrow
```

---

## Recommended Archival Workflow

```bash
# 1. Compress
python compressData.py C:\data\run_20260411 C:\archives\run_20260411.7z

# 2. Decompress to a temporary restore folder
python decompressData.py C:\archives\run_20260411.7z C:\data\run_20260411_verify

# 3. Verify integrity against original
python verifyIntegrity.py C:\data\run_20260411 C:\data\run_20260411_verify

# 4. Only if step 3 exits 0 — delete original and temp restore
rmdir /s C:\data\run_20260411_verify
```

---

## `pushData.py`

Interactive two-mode data transfer utility for moving lab data to and from the lab computer. Invoked without arguments — all interaction is menu-driven.

### Modes

**Prepare for push** compresses the configured lab data directory using the full three-stage pipeline (`.npy`→`.npz`, `.csv`→`.parquet`, `.7z`), then splits the archive into 1024 MB chunks and places them in `/compressed_data/chunks`. Any previous contents of `/compressed_data` are deleted first. The original data folder is never modified — all work is done on a staging copy.

**Recover from push** reassembles the split chunks from `/compressed_data/chunks` back into a single `.7z`, then runs the full decompression pipeline to restore the original files into a user-specified output folder.

> ⚠ **Warning:** Recovery should only be run on a **secondary or personal device** to access lab data remotely. **Do not run recovery on the lab computer** — it will overwrite your working data directory.

### Configuration

Edit the `CONFIGURATION` block near the top of `pushData.py` before first use:

```python
DATA_DIR       = Path(r"F:\Quantum-Subradience\data")  # folder to compress
COMPRESSED_DIR = Path(r"F:\compressed_data")             # where chunks are stored
CHUNK_SIZE_MB  = 1024                                     # MB per chunk
SEVEN_ZIP_PATH = None                                     # None = auto-detect
```

### Usage

```bash
python pushData.py
```

The script presents a menu:

```
  [1] Prepare for push  (compress & split data for transfer)
  [2] Recover from push (reassemble & decompress on this device)
```

### Prepare for push — what happens

```
1. /compressed_data is wiped and recreated
2. Data folder is copied to a staging folder (originals untouched)
3. .npy → .npz  (parallel, all cores)
4. .csv → .parquet  (parallel, all cores, preamble preserved)
5. staging → data_push.7z  (LZMA2 ultra)
6. data_push.7z → chunks/*.7z.001, .002, …  (1024 MB each)
7. data_push.7z deleted  (chunks are the deliverable)
8. Staging folder deleted
```

The session ends with a `✔ READY FOR PUSH` summary showing chunk count, location, compressed size, and compression ratio.

### Recover from push — what happens

```
1. Safety warning displayed — confirmation required
2. Chunks in /compressed_data/chunks are concatenated → reassembled .7z
3. .7z extracted to user-specified output folder
4. .parquet → .csv  (preamble restored)
5. .npz → .npy
6. Temporary reassembled archive deleted
```

### External Dependencies

```bash
pip install numpy pandas pyarrow
```

7-Zip — [https://www.7-zip.org/](https://www.7-zip.org/)

`pushData.py` imports directly from `compressData.py` and `decompressData.py` — all three scripts must be in the same directory.

---

## Adding New Tools

If you write a new utility script (e.g. a bulk data migration helper, a config validator, or a figure batch exporter), place it in this directory with a clear descriptive name and update this README with:

1. A one-line entry in the files table above
2. A dedicated section below describing its usage, arguments, and any dependencies