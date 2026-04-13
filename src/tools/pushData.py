"""
pushData.py
────────────────────────────────────────────────────────────────────────────────
Two-mode data transfer utility for the Quantum-Subradiance lab.

  PREPARE FOR PUSH
  ────────────────
  Compresses the lab data directory using the full three-stage pipeline
  (compressData.py), splits the resulting .7z into 1024 MB chunks, and
  places all chunks in /compressed_data ready for transfer (USB, cloud,
  network share, etc.).

  Any existing contents of /compressed_data are deleted before starting,
  ensuring the folder always reflects the current state of the data.

  RECOVER FROM PUSH
  ─────────────────
  Reassembles the split chunks in /compressed_data back into a single .7z,
  then runs the full decompression pipeline (decompressData.py) to restore
  the original files into a specified output folder.

  ⚠  WARNING: Recovery should ONLY be used on a secondary/personal device
     to access lab data remotely. Do NOT run recovery on the lab computer —
     it will overwrite your working data directory.

Usage:
    python pushData.py

The script is fully interactive — no command-line arguments required.

Configuration (edit the CONSTANTS block below):
    DATA_DIR          — absolute path to the lab data folder to compress
    COMPRESSED_DIR    — folder where split chunks are placed (default: F:/compressed_data)
    CHUNK_SIZE_MB     — size of each split chunk in MB (default: 1024)
    SEVEN_ZIP_PATH    — leave None for auto-detection

Requirements:
    pip install numpy pandas pyarrow
    7-Zip: https://www.7-zip.org/
"""

import os
import sys
import shutil
import subprocess
import time
from pathlib import Path

# ══════════════════════════════════════════════════════════════════════════════
#  CONFIGURATION — edit these paths before first use
# ══════════════════════════════════════════════════════════════════════════════
DATA_DIR       = Path(r"data")   # folder to compress
COMPRESSED_DIR = Path(r"compressed_data")             # where chunks live
CHUNK_SIZE_MB  = 1024                                    # MB per split chunk
SEVEN_ZIP_PATH = None                                    # None = auto-detect
# ══════════════════════════════════════════════════════════════════════════════

# Re-use all conversion logic from the sibling scripts in the same directory
_HERE = Path(__file__).parent
sys.path.insert(0, str(_HERE))

from compressData   import (
    find_7zip, folder_size, fmt_mb, fmt_time, fmt_ratio,
    convert_all_npy, convert_all_csv, compress_to_7z,
)
from decompressData import (
    extract_archive, convert_all_parquet, convert_all_npz,
)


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
def banner(msg): print(f"\n{BOLD}{'═' * 60}\n  {msg}\n{'═' * 60}{RESET}")


# ── Locate 7-Zip (use configured path or auto-detect) ─────────────────────────
def get_7zip() -> str:
    if SEVEN_ZIP_PATH and Path(SEVEN_ZIP_PATH).is_file():
        return str(SEVEN_ZIP_PATH)
    return find_7zip()   # raises FileNotFoundError if not found


# ── Chunk splitting via 7-Zip -v flag ─────────────────────────────────────────
def split_archive(archive: Path, output_dir: Path,
                  chunk_mb: int, seven_zip_exe: str) -> list[Path]:
    """
    Split archive into <chunk_mb>-MB volumes using 7-Zip's built-in
    -v flag. Output files are named archive.7z.001, .002, etc.

    Returns sorted list of volume paths.
    """
    header(f"Splitting archive into {chunk_mb} MB chunks")
    divider()

    # 7-Zip volumes are placed next to the archive, named <archive>.001 etc.
    # We compress directly into output_dir with the -v flag so chunks land
    # in the right place without a second move step.
    chunk_bytes = chunk_mb * 1024 * 1024
    archive_in_output = output_dir / archive.name

    cmd = [
        seven_zip_exe, "a",
        "-t7z",
        "-mx=9",
        "-mmt=on",
        "-ms=on",
        "-mfb=64",
        "-md=128m",
        "-aoa",
        "-bsp1",
        f"-v{chunk_bytes}b",          # split into N-byte volumes
        str(archive_in_output),       # base name inside output_dir
        str(archive),                 # source: the single .7z
    ]

    info(f"Chunk size   : {chunk_mb} MB")
    info(f"Output dir   : {output_dir}")
    info(f"Command: {' '.join(cmd)}\n")

    t0 = time.perf_counter()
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

    if returncode != 0:
        err(f"7-Zip split exited with code {returncode}")
        raise RuntimeError("Split failed")

    volumes = sorted(output_dir.glob(f"{archive.name}.*"))
    divider()
    info("Split summary")
    detail(f"{'Chunks':<14} {len(volumes)}")
    for v in volumes:
        detail(f"  {v.name:<40} {fmt_mb(v.stat().st_size)}")
    detail(f"{'Wall time':<14} {fmt_time(elapsed)}")
    divider()
    return volumes


# ── Chunk reassembly ──────────────────────────────────────────────────────────
def reassemble_archive(chunk_dir: Path, output_archive: Path,
                       seven_zip_exe: str) -> None:
    """
    Reassemble split 7-Zip volumes (*.7z.001, .002, …) back into a single
    .7z by using 7-Zip's 'e'/'x' on the first volume — 7-Zip handles the
    rest automatically.

    Actually we just use the first volume as the input; 7-Zip reads the
    subsequent volumes automatically when extracting. For reassembly into
    a single file we use the 'copy /b' trick on Windows or 'cat' on Unix
    to concatenate the binary volumes.
    """
    header("Reassembling split chunks into single archive")
    divider()

    volumes = sorted(chunk_dir.glob("*.7z.*"))
    if not volumes:
        # Maybe it wasn't split (single file push)
        single = list(chunk_dir.glob("*.7z"))
        if single:
            volumes = single
    if not volumes:
        raise FileNotFoundError(
            f"No .7z or .7z.001 files found in {chunk_dir}"
        )

    info(f"Found {len(volumes)} chunk(s) in {chunk_dir}")
    for v in volumes:
        detail(f"  {v.name}  ({fmt_mb(v.stat().st_size)})")

    total_bytes = sum(v.stat().st_size for v in volumes)
    detail(f"\n  Total compressed size: {fmt_mb(total_bytes)}")
    divider()

    if len(volumes) == 1 and volumes[0].suffix.lower() == ".7z":
        # No splitting was done — just use it directly
        info("Single archive detected — no reassembly needed.")
        shutil.copy2(volumes[0], output_archive)
        ok(f"Copied to {output_archive}")
        return

    # Concatenate volumes binary in order → single .7z
    info(f"Concatenating {len(volumes)} volumes → {output_archive.name} …")
    t0 = time.perf_counter()
    with open(output_archive, "wb") as fout:
        for vol in volumes:
            detail(f"  appending {vol.name} …")
            with open(vol, "rb") as fin:
                shutil.copyfileobj(fin, fout, length=1 << 23)  # 8 MB buffer

    elapsed = time.perf_counter() - t0
    ok(f"Reassembled → {output_archive}  ({fmt_mb(output_archive.stat().st_size)})")
    detail(f"Wall time: {fmt_time(elapsed)}")
    divider()


# ── Interactive prompt helpers ────────────────────────────────────────────────
def prompt_choice(question: str, choices: list[str]) -> str:
    """Print a numbered menu and return the chosen item."""
    print(f"\n{CYAN}{question}{RESET}")
    for i, c in enumerate(choices, 1):
        print(f"  {BOLD}[{i}]{RESET} {c}")
    while True:
        raw = input(f"\n  Enter choice (1–{len(choices)}): ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        warn("Invalid choice — please try again.")


def prompt_path(prompt_text: str, must_exist: bool = False) -> Path:
    """Prompt for a folder path, optionally validating existence."""
    while True:
        raw = input(f"\n{CYAN}  {prompt_text}{RESET} ").strip().strip('"')
        p = Path(raw)
        if must_exist and not p.is_dir():
            warn(f"Folder not found: {p}  — try again.")
        else:
            return p


def confirm(question: str) -> bool:
    raw = input(f"\n{YELLOW}  {question} [y/N]: {RESET}").strip().lower()
    return raw == "y"


# ── Mode: PREPARE FOR PUSH ────────────────────────────────────────────────────
def prepare_for_push(seven_zip_exe: str) -> None:
    banner("PREPARE FOR PUSH")

    info(f"Data folder  : {DATA_DIR}")
    info(f"Output dir   : {COMPRESSED_DIR}")
    info(f"Chunk size   : {CHUNK_SIZE_MB} MB")

    if not DATA_DIR.is_dir():
        err(f"DATA_DIR not found: {DATA_DIR}")
        err("Edit the CONFIGURATION block at the top of pushData.py.")
        sys.exit(1)

    all_files   = [f for f in DATA_DIR.rglob("*") if f.is_file()]
    total_bytes = sum(f.stat().st_size for f in all_files)

    detail(f"\n  Files to compress : {len(all_files)}")
    detail(f"  Uncompressed size : {fmt_mb(total_bytes)}")
    detail(f"  Estimated chunks  : ~{max(1, int(total_bytes / (CHUNK_SIZE_MB * 1024 * 1024))) + 1}")

    if not confirm("Proceed? This will DELETE all existing contents of /compressed_data."):
        info("Aborted.")
        return

    t_total = time.perf_counter()

    # ── Wipe and recreate compressed_data ────────────────────────────────────
    header("Preparing output directory")
    divider()
    if COMPRESSED_DIR.exists():
        info(f"Deleting existing contents of {COMPRESSED_DIR} …")
        shutil.rmtree(COMPRESSED_DIR)
        ok("Cleared.")
    COMPRESSED_DIR.mkdir(parents=True)
    ok(f"Created: {COMPRESSED_DIR}")
    divider()

    # ── Staging copy ─────────────────────────────────────────────────────────
    staging = DATA_DIR.parent / (DATA_DIR.name + "_push_staging")
    if staging.exists():
        warn(f"Stale staging folder found — deleting: {staging}")
        shutil.rmtree(staging)

    header("Step 0 — Copying data to staging folder")
    divider()
    info(f"Source      : {DATA_DIR}")
    info(f"Staging     : {staging}")
    t_copy = time.perf_counter()
    try:
        shutil.copytree(DATA_DIR, staging)
    except Exception as exc:
        err(f"Failed to create staging copy: {exc}")
        shutil.rmtree(staging, ignore_errors=True)
        sys.exit(1)
    ok(f"Staging copy ready  ({fmt_time(time.perf_counter() - t_copy)})")
    divider()

    # ── Three-stage conversion on staging ────────────────────────────────────
    intermediate_archive = COMPRESSED_DIR / "data_push.7z"
    try:
        convert_all_npy(staging, os.cpu_count() or 4)
        convert_all_csv(staging, os.cpu_count() or 4)
        compress_to_7z(staging, intermediate_archive, seven_zip_exe)
    except Exception as exc:
        err(f"Compression failed: {exc}")
        shutil.rmtree(staging, ignore_errors=True)
        if intermediate_archive.exists():
            intermediate_archive.unlink()
        sys.exit(1)

    # ── Split archive ─────────────────────────────────────────────────────────
    # Split directly into COMPRESSED_DIR; the intermediate archive is then removed.
    split_dir = COMPRESSED_DIR / "chunks"
    split_dir.mkdir(parents=True, exist_ok=True)
    try:
        split_archive(intermediate_archive, split_dir, CHUNK_SIZE_MB, seven_zip_exe)
    except Exception as exc:
        err(f"Splitting failed: {exc}")
        shutil.rmtree(staging, ignore_errors=True)
        sys.exit(1)

    # Remove the intermediate monolithic archive — only chunks are needed
    intermediate_archive.unlink()

    # ── Clean up staging ─────────────────────────────────────────────────────
    header("Cleanup")
    divider()
    info(f"Deleting staging folder: {staging}")
    shutil.rmtree(staging, ignore_errors=True)
    ok("Staging folder deleted.")
    divider()

    # ── Done ──────────────────────────────────────────────────────────────────
    chunks       = sorted(split_dir.glob("*"))
    total_out    = sum(c.stat().st_size for c in chunks)
    total_elapsed = time.perf_counter() - t_total

    banner("✔  READY FOR PUSH")
    detail(f"{'Chunks':<18} {len(chunks)}")
    detail(f"{'Location':<18} {split_dir}")
    detail(f"{'Total size':<18} {fmt_mb(total_out)}")
    detail(f"{'Ratio':<18} {fmt_ratio(total_bytes, total_out)}")
    detail(f"{'Total time':<18} {fmt_time(total_elapsed)}")
    detail(f"{'Originals':<18} intact at {DATA_DIR}")
    print(f"{BOLD}{'═' * 60}{RESET}\n")


# ── Mode: RECOVER FROM PUSH ───────────────────────────────────────────────────
def recover_from_push(seven_zip_exe: str) -> None:
    banner("RECOVER FROM PUSH")

    # ── Safety warning ────────────────────────────────────────────────────────
    print(f"""
{BOLD}{RED}  ╔══════════════════════════════════════════════════════╗
  ║                  ⚠  WARNING                          ║
  ║                                                      ║
  ║  RECOVERY should only be run on a SECONDARY or       ║
  ║  PERSONAL device to access lab data remotely.        ║
  ║                                                      ║
  ║  Do NOT run recovery on the LAB COMPUTER.            ║
  ║  It will overwrite your working data directory.      ║
  ╚══════════════════════════════════════════════════════╝{RESET}
""")

    if not confirm("I confirm this is NOT the lab computer — proceed with recovery?"):
        info("Aborted.")
        return

    # ── Check chunks exist ────────────────────────────────────────────────────
    chunk_dir = COMPRESSED_DIR / "chunks"
    if not chunk_dir.is_dir():
        err(f"Chunk folder not found: {chunk_dir}")
        err("Copy the /compressed_data folder from the lab machine first.")
        sys.exit(1)

    chunks = sorted(chunk_dir.glob("*"))
    if not chunks:
        err(f"No files found in {chunk_dir}")
        sys.exit(1)

    info(f"Found {len(chunks)} chunk(s) in {chunk_dir}")
    for c in chunks:
        detail(f"  {c.name}  ({fmt_mb(c.stat().st_size)})")

    output_folder = prompt_path(
        "Enter the destination folder for recovered data\n  (will be created if absent):",
        must_exist=False,
    )

    if output_folder.exists() and any(output_folder.iterdir()):
        warn(f"Destination folder is not empty: {output_folder}")
        if not confirm("Continue anyway? Existing files may be overwritten."):
            info("Aborted.")
            return

    t_total = time.perf_counter()

    # ── Reassemble chunks → single .7z ───────────────────────────────────────
    temp_archive = COMPRESSED_DIR / "data_push_reassembled.7z"
    try:
        reassemble_archive(chunk_dir, temp_archive, seven_zip_exe)
    except Exception as exc:
        err(f"Reassembly failed: {exc}")
        if temp_archive.exists():
            temp_archive.unlink()
        sys.exit(1)

    # ── Decompress + convert ──────────────────────────────────────────────────
    try:
        extract_archive(temp_archive, output_folder, seven_zip_exe)
        convert_all_parquet(output_folder, os.cpu_count() or 4)
        convert_all_npz(output_folder, os.cpu_count() or 4)
    except Exception as exc:
        err(f"Decompression failed: {exc}")
        if temp_archive.exists():
            temp_archive.unlink()
        sys.exit(1)

    # ── Clean up temp archive ─────────────────────────────────────────────────
    header("Cleanup")
    divider()
    info(f"Deleting reassembled archive: {temp_archive}")
    temp_archive.unlink(missing_ok=True)
    ok("Done.")
    divider()

    total_elapsed = time.perf_counter() - t_total
    recovered_bytes = sum(
        f.stat().st_size for f in output_folder.rglob("*") if f.is_file()
    )

    banner("✔  RECOVERY COMPLETE")
    detail(f"{'Recovered to':<18} {output_folder}")
    detail(f"{'Recovered size':<18} {fmt_mb(recovered_bytes)}")
    detail(f"{'Total time':<18} {fmt_time(total_elapsed)}")
    print(f"{BOLD}{'═' * 60}{RESET}\n")


# ── Entry point ───────────────────────────────────────────────────────────────
def main() -> None:
    print(f"""
{BOLD}{'═' * 60}
  pushData.py — Quantum-Subradiance Lab Data Transfer Utility
{'═' * 60}{RESET}
  Data source : {DATA_DIR}
  Chunk store : {COMPRESSED_DIR}
  Chunk size  : {CHUNK_SIZE_MB} MB
{BOLD}{'═' * 60}{RESET}""")

    try:
        seven_zip_exe = get_7zip()
        ok(f"7-Zip found: {seven_zip_exe}")
    except FileNotFoundError as exc:
        err(str(exc))
        sys.exit(1)

    mode = prompt_choice(
        "What would you like to do?",
        ["Prepare for push  (compress & split data for transfer)",
         "Recover from push (reassemble & decompress on this device)"],
    )

    if mode.startswith("Prepare"):
        prepare_for_push(seven_zip_exe)
    else:
        recover_from_push(seven_zip_exe)


if __name__ == "__main__":
    main()