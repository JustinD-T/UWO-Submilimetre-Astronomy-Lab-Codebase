"""
decompressData.py
────────────────────────────────────────────────────────────────────────────────
Full inverse of compressData.py. Three-stage decompression pipeline:

  Stage 1 — .7z      → folder     (7-Zip extraction, multithreaded)
  Stage 2 — .parquet → .csv       (restores original tabular data)
  Stage 3 — .npz     → .npy       (restores original NumPy arrays)

Stages 2 and 3 run in parallel using all available CPU cores.
The .parquet and .npz files are deleted after successful conversion.

Usage:
    python decompressData.py <archive.7z> <output_folder> [options]

Options:
    --7zip-path PATH   Full path to 7z.exe (auto-detected if omitted)
    --workers N        Threads for conversion stages (default: CPU count)
    --no-parquet       Skip .parquet → .csv conversion
    --no-npz           Skip .npz → .npy conversion
    --no-extract       Skip 7-Zip extraction (convert existing folder only)

Requirements:
    pip install numpy pandas pyarrow
    7-Zip: https://www.7-zip.org/
"""

import argparse
import os
import sys
import subprocess
import shutil
import time
import concurrent.futures
from pathlib import Path

import numpy as np
import pandas as pd


# ── Colour helpers ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

def ok(msg):     print(f"{GREEN}  ✔ {msg}{RESET}")
def info(msg):   print(f"{CYAN}  ▸ {msg}{RESET}")
def warn(msg):   print(f"{YELLOW}  ⚠ {msg}{RESET}")
def err(msg):    print(f"{RED}  ✖ {msg}{RESET}", file=sys.stderr)
def header(msg): print(f"\n{BOLD}{msg}{RESET}")


# ── Locate 7-Zip ──────────────────────────────────────────────────────────────
def find_7zip() -> str:
    which = shutil.which("7z") or shutil.which("7za")
    if which:
        return which
    for c in [r"C:\Program Files\7-Zip\7z.exe",
              r"C:\Program Files (x86)\7-Zip\7z.exe"]:
        if Path(c).is_file():
            return c
    raise FileNotFoundError(
        "7z.exe not found. Install 7-Zip (https://www.7-zip.org/) "
        "or pass its path with --7zip-path."
    )


# ── Stage 1 — extract .7z ─────────────────────────────────────────────────────
def extract_archive(archive: Path, output_folder: Path, seven_zip_exe: str) -> None:
    header("Stage 1/3 — Extracting .7z archive")
    info(f"Archive : {archive}")
    info(f"Into    : {output_folder}")

    output_folder.mkdir(parents=True, exist_ok=True)

    cmd = [
        seven_zip_exe, "x",
        str(archive),
        f"-o{output_folder}",   # no space after -o
        "-aoa",                 # overwrite without prompt
        "-mmt=on",              # multithreaded decompression
    ]

    info("7-Zip command: " + " ".join(cmd) + "\n")

    t0 = time.perf_counter()
    result = subprocess.run(cmd, text=True)
    elapsed = time.perf_counter() - t0

    if result.returncode == 0:
        ok(f"Extraction complete in {elapsed:.1f} s")
    else:
        err(f"7-Zip exited with code {result.returncode}")
        sys.exit(result.returncode)


# ── Stage 2 — .parquet → .csv ────────────────────────────────────────────────
def convert_parquet_to_csv(parquet_path: Path) -> tuple[Path, bool, str]:
    """
    Load a .parquet file and write it back as a .csv, then delete the .parquet.
    """
    csv_path = parquet_path.with_suffix(".csv")
    try:
        df = pd.read_parquet(parquet_path, engine="pyarrow")
        df.to_csv(csv_path, index=False)
        parquet_path.unlink()
        size_mb = csv_path.stat().st_size / 1_048_576
        return csv_path, True, f"{parquet_path.name} → {csv_path.name}  ({size_mb:.2f} MB)"
    except Exception as exc:
        return csv_path, False, f"{parquet_path.name} FAILED: {exc}"


def convert_all_parquet(root: Path, max_workers: int) -> None:
    parquet_files = sorted(root.rglob("*.parquet"))
    if not parquet_files:
        info("No .parquet files found — skipping Stage 2.")
        return

    header(f"Stage 2/3 — Converting {len(parquet_files)} .parquet file(s) to .csv")
    info(f"Using {max_workers} worker thread(s)")

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(convert_parquet_to_csv, f): f for f in parquet_files}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            _, success, msg = fut.result()
            if success:
                ok(f"[{i}/{len(parquet_files)}] {msg}")
            else:
                err(f"[{i}/{len(parquet_files)}] {msg}")
                failed += 1

    if failed:
        warn(f"{failed} file(s) could not be converted.")
    print(f"\n  Converted {len(parquet_files) - failed}/{len(parquet_files)} .parquet files.")


# ── Stage 3 — .npz → .npy ────────────────────────────────────────────────────
def convert_npz_to_npy(npz_path: Path) -> tuple[Path, bool, str]:
    """
    Load a .npz file and restore each array as a .npy file, then delete the .npz.

    Single-array .npz (key "array", written by compressData.py):
        mydata.npz  →  mydata.npy

    Multi-array .npz (e.g. written externally with np.savez):
        mydata.npz  →  mydata_a.npy, mydata_b.npy, ...
    """
    try:
        data   = np.load(npz_path, allow_pickle=True)
        keys   = list(data.files)
        created = []

        if len(keys) == 1 and keys[0] == "array":
            npy_path = npz_path.with_suffix(".npy")
            np.save(npy_path, data["array"])
            created.append(npy_path)
        else:
            for key in keys:
                suffix   = f"_{key}" if len(keys) > 1 else ""
                npy_path = npz_path.with_name(npz_path.stem + suffix + ".npy")
                np.save(npy_path, data[key])
                created.append(npy_path)

        data.close()
        npz_path.unlink()

        names = ", ".join(p.name for p in created)
        return created[0], True, f"{npz_path.name} → {names}"
    except Exception as exc:
        return npz_path, False, f"{npz_path.name} FAILED: {exc}"


def convert_all_npz(root: Path, max_workers: int) -> None:
    npz_files = sorted(root.rglob("*.npz"))
    if not npz_files:
        info("No .npz files found — skipping Stage 3.")
        return

    header(f"Stage 3/3 — Converting {len(npz_files)} .npz file(s) to .npy")
    info(f"Using {max_workers} worker thread(s)")

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(convert_npz_to_npy, f): f for f in npz_files}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            _, success, msg = fut.result()
            if success:
                ok(f"[{i}/{len(npz_files)}] {msg}")
            else:
                err(f"[{i}/{len(npz_files)}] {msg}")
                failed += 1

    if failed:
        warn(f"{failed} file(s) could not be converted.")
    print(f"\n  Converted {len(npz_files) - failed}/{len(npz_files)} .npz files.")


# ── CLI ───────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Extract .7z then convert .parquet→.csv and .npz→.npy",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("archive",       help="Path to the .7z archive")
    p.add_argument("output_folder", help="Folder to extract into (created if absent)")
    p.add_argument("--7zip-path", dest="seven_zip", default=None,
                   help="Full path to 7z.exe (auto-detected if omitted)")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 4,
                   help="Conversion threads (default: CPU count)")
    p.add_argument("--no-parquet", action="store_true", help="Skip .parquet → .csv")
    p.add_argument("--no-npz",     action="store_true", help="Skip .npz → .npy")
    p.add_argument("--no-extract", action="store_true",
                   help="Skip 7-Zip extraction (process an already-extracted folder)")
    return p.parse_args()


# ── Main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    args = parse_args()

    archive       = Path(args.archive).resolve()
    output_folder = Path(args.output_folder).resolve()

    if not args.no_extract:
        if not archive.is_file():
            err(f"Archive not found: {archive}")
            sys.exit(1)
        if archive.suffix.lower() != ".7z":
            warn(f"File does not end in .7z — proceeding anyway.")
        try:
            seven_zip_exe = args.seven_zip or find_7zip()
            ok(f"7-Zip found: {seven_zip_exe}")
        except FileNotFoundError as exc:
            err(str(exc))
            sys.exit(1)
    else:
        seven_zip_exe = None
        if not output_folder.is_dir():
            err(f"Output folder not found (required with --no-extract): {output_folder}")
            sys.exit(1)

    print(f"\n{BOLD}{'─'*60}{RESET}")
    print(f"{BOLD}  Archive       : {archive}{RESET}")
    print(f"{BOLD}  Output folder : {output_folder}{RESET}")
    print(f"{BOLD}  Workers       : {args.workers}{RESET}")
    print(f"{BOLD}{'─'*60}{RESET}\n")

    t_total = time.perf_counter()

    if not args.no_extract:
        extract_archive(archive, output_folder, seven_zip_exe)
    else:
        info("Skipping Stage 1 — 7-Zip extraction  (--no-extract)")

    if not args.no_parquet:
        convert_all_parquet(output_folder, args.workers)
    else:
        info("Skipping Stage 2 — .parquet → .csv  (--no-parquet)")

    if not args.no_npz:
        convert_all_npz(output_folder, args.workers)
    else:
        info("Skipping Stage 3 — .npz → .npy  (--no-npz)")

    total = time.perf_counter() - t_total
    print(f"\n{BOLD}{GREEN}All done in {total:.1f} s ({total/60:.1f} min).{RESET}\n")


if __name__ == "__main__":
    main()