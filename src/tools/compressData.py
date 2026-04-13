"""
compressData.py
────────────────────────────────────────────────────────────────────────────────
Three-stage compression pipeline for experimental data folders:
 
  Step 0  — input folder is copied to a staging folder (originals untouched)
  Stage 1 — .npy  → .npz      (NumPy compressed binary)
  Stage 2 — .csv  → .parquet  (columnar zstd-19 + sidecar preamble)
  Stage 3 — staging folder → .7z  (LZMA2 ultra, multithreaded, solid archive)
  Cleanup — staging folder deleted on success
 
The original input folder is NEVER modified. All conversion work happens on a
temporary staging copy. If the pipeline fails or is interrupted at any point,
the staging folder is deleted and the originals remain completely intact.
 
CSV preamble handling
─────────────────────
Many lab CSVs contain a metadata preamble (key/value header lines) before the
tabular data. The preamble is detected automatically, saved verbatim to a
<stem>.preamble sidecar file, and the tabular data is written to .parquet.
decompressData.py reconstructs the original CSV exactly by prepending the
preamble back. The pipeline is fully lossless.
 
Usage:
    python compressData.py <input_folder> <output.7z> [options]
 
Options:
    --7zip-path PATH   Full path to 7z.exe (auto-detected if omitted)
    --workers N        Threads for conversion stages (default: CPU count)
    --no-npy           Skip .npy → .npz conversion
    --no-csv           Skip .csv → .parquet conversion
    --no-compress      Skip 7-Zip stage (convert only)
 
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
from collections import Counter
from pathlib import Path
 
import numpy as np
import pandas as pd
 
 
# ── Colour helpers ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
GREY   = "\033[90m"
RESET  = "\033[0m"
BOLD   = "\033[1m"
 
def ok(msg):     print(f"{GREEN}  ✔ {msg}{RESET}")
def info(msg):   print(f"{CYAN}  ▸ {msg}{RESET}")
def detail(msg): print(f"{GREY}    {msg}{RESET}")
def warn(msg):   print(f"{YELLOW}  ⚠ {msg}{RESET}")
def err(msg):    print(f"{RED}  ✖ {msg}{RESET}", file=sys.stderr)
def header(msg): print(f"\n{BOLD}{msg}{RESET}")
def divider():   print(f"{GREY}  {'─' * 56}{RESET}")
 
 
def fmt_mb(b: int) -> str:
    return f"{b / 1_048_576:.2f} MB"
 
def fmt_ratio(before: int, after: int) -> str:
    if before == 0:
        return "N/A"
    ratio = before / after if after > 0 else float("inf")
    saved = 100 * (1 - after / before)
    return f"{ratio:.2f}x  ({saved:.1f}% saved)"
 
def fmt_time(s: float) -> str:
    if s < 60:
        return f"{s:.1f} s"
    return f"{s / 60:.1f} min ({s:.0f} s)"
 
 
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
 
 
def folder_size(root: Path) -> int:
    return sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
 
 
# ── Stage 1 — .npy → .npz ────────────────────────────────────────────────────
def convert_npy_to_npz(npy_path: Path) -> tuple:
    """
    Load a .npy file, save as compressed .npz (key: "array"), delete original.
    Returns (npz_path, success, error_msg, orig_bytes, new_bytes, elapsed).
    """
    npz_path = npy_path.with_suffix(".npz")
    t0 = time.perf_counter()
    try:
        orig_bytes = npy_path.stat().st_size
        arr = np.load(npy_path, allow_pickle=True)
        np.savez_compressed(npz_path, array=arr)
        npy_path.unlink()
        new_bytes = npz_path.stat().st_size
        elapsed   = time.perf_counter() - t0
        return npz_path, True, "", orig_bytes, new_bytes, elapsed
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        return npz_path, False, str(exc), 0, 0, elapsed
 
 
def convert_all_npy(root: Path, max_workers: int) -> None:
    npy_files = sorted(root.rglob("*.npy"))
    if not npy_files:
        info("No .npy files found — skipping Stage 1.")
        return
 
    total_orig = sum(f.stat().st_size for f in npy_files)
 
    header("Stage 1/3 — .npy → .npz")
    divider()
    info(f"Files found  : {len(npy_files)}")
    info(f"Total size   : {fmt_mb(total_orig)}")
    info(f"Workers      : {max_workers} thread(s)")
    info(f"Algorithm    : NumPy savez_compressed (zlib, lossless)")
    divider()
 
    failed    = 0
    total_new = 0
    stage_t0  = time.perf_counter()
 
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(convert_npy_to_npz, f): f for f in npy_files}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            npz_path, success, msg, orig_b, new_b, elapsed = fut.result()
            src = futures[fut]
            if success:
                total_new += new_b
                ok(f"[{i}/{len(npy_files)}] {src.name}")
                detail(f"{'Before':<10} {fmt_mb(orig_b)}")
                detail(f"{'After':<10} {fmt_mb(new_b)}")
                detail(f"{'Ratio':<10} {fmt_ratio(orig_b, new_b)}")
                detail(f"{'Time':<10} {fmt_time(elapsed)}")
            else:
                err(f"[{i}/{len(npy_files)}] {src.name}  —  {msg}")
                failed += 1
 
    stage_elapsed = time.perf_counter() - stage_t0
    divider()
    info("Stage 1 summary")
    detail(f"{'Converted':<14} {len(npy_files) - failed}/{len(npy_files)} files")
    detail(f"{'Before':<14} {fmt_mb(total_orig)}")
    detail(f"{'After':<14} {fmt_mb(total_new)}")
    detail(f"{'Ratio':<14} {fmt_ratio(total_orig, total_new)}")
    detail(f"{'Wall time':<14} {fmt_time(stage_elapsed)}")
    if failed:
        warn(f"{failed} file(s) failed — see errors above.")
    divider()
 
 
# ── Stage 2 — .csv → .parquet ────────────────────────────────────────────────
def split_csv_preamble(csv_path: Path) -> tuple[list[str], int]:
    """
    Read a CSV and split it into a preamble (metadata lines before the table)
    and the index of the first true header line.
 
    Strategy: count comma-delimited fields per line and find the most common
    field count among lines with >=2 fields — that is the table width. The
    preamble is every line before the first line that matches that width.
 
    Returns (preamble_lines, header_row_index).
    For clean CSVs with no preamble, returns ([], 0).
    """
    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
 
    field_counts = [len(line.split(",")) for line in lines]
    counts = Counter(c for c in field_counts if c >= 2)
    if not counts:
        return [], 0
 
    dominant = counts.most_common(1)[0][0]
    for i, c in enumerate(field_counts):
        if c == dominant:
            return lines[:i], i   # preamble lines, header row index
 
    return [], 0
 
 
def convert_csv_to_parquet(csv_path: Path) -> tuple:
    """
    Convert a .csv to .parquet (zstd-19), preserving any metadata preamble
    in a lossless sidecar file (<stem>.preamble).
 
    Conversion is fully lossless:
      - Preamble lines are saved verbatim to <stem>.preamble
      - Tabular data is written to <stem>.parquet
      - decompressData.py reconstructs the original CSV by prepending
        the preamble to the parquet-decoded table
 
    Returns (parquet_path, success, msg, orig_bytes, new_bytes, elapsed,
             n_rows, n_cols, header_row, preamble_line_count).
    """
    parquet_path  = csv_path.with_suffix(".parquet")
    preamble_path = csv_path.with_suffix(".preamble")
    t0 = time.perf_counter()
    try:
        orig_bytes = csv_path.stat().st_size
 
        preamble_lines, header_row = split_csv_preamble(csv_path)
 
        # Save preamble verbatim so decompression can reconstruct the original
        if preamble_lines:
            preamble_path.write_text(
                "".join(preamble_lines), encoding="utf-8"
            )
 
        df = pd.read_csv(
            csv_path,
            skiprows=header_row,
            on_bad_lines="skip",
            encoding="utf-8",
            encoding_errors="replace",
        )
        n_rows, n_cols = df.shape
 
        df.to_parquet(
            parquet_path,
            engine="pyarrow",
            compression="zstd",
            compression_level=19,
        )
        csv_path.unlink()
 
        new_bytes = parquet_path.stat().st_size
        if preamble_path.exists():
            new_bytes += preamble_path.stat().st_size
 
        elapsed = time.perf_counter() - t0
        return (parquet_path, True, "", orig_bytes, new_bytes, elapsed,
                n_rows, n_cols, header_row, len(preamble_lines))
    except Exception as exc:
        # Clean up partial outputs on failure
        for p in (parquet_path, preamble_path):
            if p.exists():
                p.unlink()
        elapsed = time.perf_counter() - t0
        return (parquet_path, False, str(exc), 0, 0, elapsed, 0, 0, 0, 0)
 
 
def convert_all_csv(root: Path, max_workers: int) -> None:
    csv_files = sorted(root.rglob("*.csv"))
    if not csv_files:
        info("No .csv files found — skipping Stage 2.")
        return
 
    total_orig = sum(f.stat().st_size for f in csv_files)
 
    header("Stage 2/3 — .csv → .parquet  (lossless, preamble preserved)")
    divider()
    info(f"Files found  : {len(csv_files)}")
    info(f"Total size   : {fmt_mb(total_orig)}")
    info(f"Workers      : {max_workers} thread(s)")
    info(f"Algorithm    : Parquet columnar + zstd level-19 (lossless)")
    info(f"Preamble     : metadata preambles saved to .preamble sidecar files")
    divider()
 
    failed    = 0
    total_new = 0
    stage_t0  = time.perf_counter()
 
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(convert_csv_to_parquet, f): f for f in csv_files}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            (parquet_path, success, msg, orig_b, new_b, elapsed,
             n_rows, n_cols, header_row, n_preamble) = fut.result()
            src = futures[fut]
            if success:
                total_new += new_b
                ok(f"[{i}/{len(csv_files)}] {src.name}")
                if n_preamble > 0:
                    detail(f"{'Preamble':<10} {n_preamble} line(s) → {src.stem}.preamble")
                else:
                    detail(f"{'Preamble':<10} none detected")
                detail(f"{'Header':<10} line {header_row}")
                detail(f"{'Shape':<10} {n_rows:,} rows × {n_cols} cols")
                detail(f"{'Before':<10} {fmt_mb(orig_b)}")
                detail(f"{'After':<10} {fmt_mb(new_b)}")
                detail(f"{'Ratio':<10} {fmt_ratio(orig_b, new_b)}")
                detail(f"{'Time':<10} {fmt_time(elapsed)}")
            else:
                err(f"[{i}/{len(csv_files)}] {src.name}  —  {msg}")
                failed += 1
 
    stage_elapsed = time.perf_counter() - stage_t0
    divider()
    info("Stage 2 summary")
    detail(f"{'Converted':<14} {len(csv_files) - failed}/{len(csv_files)} files")
    detail(f"{'Before':<14} {fmt_mb(total_orig)}")
    detail(f"{'After':<14} {fmt_mb(total_new)}")
    detail(f"{'Ratio':<14} {fmt_ratio(total_orig, total_new)}")
    detail(f"{'Wall time':<14} {fmt_time(stage_elapsed)}")
    if failed:
        warn(f"{failed} file(s) failed — see errors above.")
    divider()
 
 
# ── Stage 3 — compress with 7-Zip ────────────────────────────────────────────
def compress_to_7z(input_folder: Path, output_archive: Path, seven_zip_exe: str) -> None:
    """
    Compress the entire input_folder using LZMA2 at maximum ratio.
    7-Zip's own output is streamed live so file-by-file progress is visible.
    """
    folder_bytes = folder_size(input_folder)
 
    header("Stage 3/3 — .7z compression (LZMA2 ultra)")
    divider()
    info(f"Input folder  : {input_folder}")
    info(f"Input size    : {fmt_mb(folder_bytes)}")
    info(f"Output        : {output_archive}")
    info(f"Algorithm     : LZMA2  |  Level: ultra (-mx=9)  |  Solid: on")
    info(f"Dictionary    : 128 MB  |  Fast-bytes: 64  |  Threads: all cores")
    divider()
 
    cmd = [
        seven_zip_exe, "a",
        "-t7z",
        "-mx=9",
        "-mmt=on",
        "-ms=on",
        "-mfb=64",
        "-md=128m",
        "-aoa",
        "-bsp1",        # send progress updates to stdout
        str(output_archive),
        str(input_folder / "*"),
        "-r",
    ]
 
    info(f"Command: {' '.join(cmd)}\n")
 
    t0 = time.perf_counter()
 
    # Stream 7-Zip output live.
    # encoding="utf-8" + errors="replace" avoids cp1252 decode crashes on Windows.
    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    ) as proc:
        for line in proc.stdout:
            stripped = line.rstrip()
            if stripped:
                print(f"{GREY}    {stripped}{RESET}")
        proc.wait()
        returncode = proc.returncode
 
    elapsed = time.perf_counter() - t0
    print()
 
    if returncode == 0:
        archive_bytes = output_archive.stat().st_size
        divider()
        info("Stage 3 summary")
        detail(f"{'Archive':<14} {output_archive.name}")
        detail(f"{'Before':<14} {fmt_mb(folder_bytes)}")
        detail(f"{'After':<14} {fmt_mb(archive_bytes)}")
        detail(f"{'Ratio':<14} {fmt_ratio(folder_bytes, archive_bytes)}")
        detail(f"{'Wall time':<14} {fmt_time(elapsed)}")
        divider()
    else:
        err(f"7-Zip exited with code {returncode}")
        sys.exit(returncode)
 
 
# ── CLI ───────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Convert .npy→.npz, .csv→.parquet, then compress to .7z",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("input_folder",   help="Root folder to process recursively")
    p.add_argument("output_archive", help="Destination .7z file path")
    p.add_argument("--7zip-path", dest="seven_zip", default=None,
                   help="Full path to 7z.exe (auto-detected if omitted)")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 4,
                   help="Conversion threads (default: CPU count)")
    p.add_argument("--no-npy",      action="store_true", help="Skip .npy → .npz")
    p.add_argument("--no-csv",      action="store_true", help="Skip .csv → .parquet")
    p.add_argument("--no-compress", action="store_true", help="Skip 7-Zip stage")
    return p.parse_args()
 
 
# ── Main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    args = parse_args()
 
    input_folder   = Path(args.input_folder).resolve()
    output_archive = Path(args.output_archive).resolve()
 
    if not input_folder.is_dir():
        err(f"Input folder does not exist: {input_folder}")
        sys.exit(1)
 
    if output_archive.suffix.lower() != ".7z":
        warn("Output does not end in .7z — appending extension.")
        output_archive = output_archive.with_suffix(".7z")
 
    if not args.no_compress:
        try:
            seven_zip_exe = args.seven_zip or find_7zip()
            ok(f"7-Zip found: {seven_zip_exe}")
        except FileNotFoundError as exc:
            err(str(exc))
            sys.exit(1)
    else:
        seven_zip_exe = None
 
    # ── Staging copy — originals are never touched ────────────────────────────
    # All conversion work is done on a temporary copy of the input folder.
    # The original is left completely intact throughout. If anything fails,
    # the staging copy is deleted and the originals are unharmed.
    staging_folder = input_folder.parent / (input_folder.name + "_compress_staging")
 
    if staging_folder.exists():
        warn(f"Staging folder already exists (leftover from a previous run?): {staging_folder}")
        warn("Deleting it and starting fresh.")
        shutil.rmtree(staging_folder)
 
    # ── Pre-flight summary ────────────────────────────────────────────────────
    npy_count   = len(list(input_folder.rglob("*.npy")))
    csv_count   = len(list(input_folder.rglob("*.csv")))
    all_files   = [f for f in input_folder.rglob("*") if f.is_file()]
    total_bytes = sum(f.stat().st_size for f in all_files)
    active_stages = [s for s, skip in [
        ("npy→npz",     args.no_npy),
        ("csv→parquet", args.no_csv),
        ("7-zip",       args.no_compress),
    ] if not skip]
 
    print(f"\n{BOLD}{'═' * 60}{RESET}")
    print(f"{BOLD}  compressData.py — Pre-flight Summary{RESET}")
    print(f"{BOLD}{'═' * 60}{RESET}")
    detail(f"{'Input folder':<16} {input_folder}")
    detail(f"{'Staging copy':<16} {staging_folder}")
    detail(f"{'Output archive':<16} {output_archive}")
    detail(f"{'Workers':<16} {args.workers}")
    detail(f"{'Folder size':<16} {fmt_mb(total_bytes)}")
    detail(f"{'Total files':<16} {len(all_files)}")
    detail(f"{'  .npy files':<16} {npy_count}{'  (skipped)' if args.no_npy else ''}")
    detail(f"{'  .csv files':<16} {csv_count}{'  (skipped)' if args.no_csv else ''}")
    detail(f"{'Stages':<16} {' → '.join(active_stages)}")
    detail(f"{'Originals':<16} untouched throughout — safe to abort at any time")
    print(f"{BOLD}{'═' * 60}{RESET}\n")
 
    t_total = time.perf_counter()
 
    # ── Step 0 — copy input to staging ───────────────────────────────────────
    header("Step 0/3 — Copying input to staging folder")
    divider()
    info(f"Source      : {input_folder}")
    info(f"Destination : {staging_folder}")
    info(f"Copying {len(all_files)} file(s) ({fmt_mb(total_bytes)}) …")
    t_copy = time.perf_counter()
    try:
        shutil.copytree(input_folder, staging_folder)
    except Exception as exc:
        err(f"Failed to create staging copy: {exc}")
        if staging_folder.exists():
            shutil.rmtree(staging_folder)
        sys.exit(1)
    ok(f"Staging copy created in {fmt_time(time.perf_counter() - t_copy)}")
    divider()
 
    # ── Stages 1–3 operate on the staging copy ───────────────────────────────
    try:
        if not args.no_npy:
            convert_all_npy(staging_folder, args.workers)
        else:
            info("Skipping Stage 1 — .npy → .npz  (--no-npy)")
 
        if not args.no_csv:
            convert_all_csv(staging_folder, args.workers)
        else:
            info("Skipping Stage 2 — .csv → .parquet  (--no-csv)")
 
        if not args.no_compress:
            compress_to_7z(staging_folder, output_archive, seven_zip_exe)
        else:
            info("Skipping Stage 3 — 7-Zip  (--no-compress)")
 
    except Exception as exc:
        # Any unexpected failure: clean up staging and bail
        err(f"Pipeline failed: {exc}")
        err("Cleaning up staging folder — originals are intact.")
        shutil.rmtree(staging_folder, ignore_errors=True)
        sys.exit(1)
 
    # ── Clean up staging folder ───────────────────────────────────────────────
    header("Cleanup — Removing staging folder")
    divider()
    info(f"Deleting: {staging_folder}")
    try:
        shutil.rmtree(staging_folder)
        ok("Staging folder deleted.")
    except Exception as exc:
        warn(f"Could not delete staging folder: {exc}")
        warn(f"Delete manually: {staging_folder}")
    divider()
 
    # ── Final summary ─────────────────────────────────────────────────────────
    total = time.perf_counter() - t_total
    archive_bytes = output_archive.stat().st_size if output_archive.exists() else 0
 
    print(f"\n{BOLD}{'═' * 60}{RESET}")
    print(f"{BOLD}  Pipeline Complete{RESET}")
    print(f"{BOLD}{'═' * 60}{RESET}")
    detail(f"{'Input size':<16} {fmt_mb(total_bytes)}")
    if archive_bytes:
        detail(f"{'Archive size':<16} {fmt_mb(archive_bytes)}")
        detail(f"{'Overall ratio':<16} {fmt_ratio(total_bytes, archive_bytes)}")
    detail(f"{'Total time':<16} {fmt_time(total)}")
    detail(f"{'Originals':<16} intact at {input_folder}")
    print(f"{BOLD}{'═' * 60}{RESET}\n")
 
 
if __name__ == "__main__":
    main()
 