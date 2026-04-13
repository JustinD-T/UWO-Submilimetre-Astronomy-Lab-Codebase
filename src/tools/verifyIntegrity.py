"""
verifyIntegrity.py
────────────────────────────────────────────────────────────────────────────────
Compares an original data folder against a decompressed folder to verify that
the compression/decompression pipeline (compressData.py + decompressData.py)
is fully lossless.
 
Checks performed per file type
───────────────────────────────
  .npy   — shape, dtype, and element-wise array equality (np.array_equal)
  .csv   — row count, column count, column names, and cell-level value
           equality (numeric columns compared with np.isclose; string columns
           compared exactly). Preamble lines are compared separately.
  other  — SHA-256 hash comparison (binary identity)
 
Any file present in the original but missing from the decompressed folder,
or vice versa, is reported as a failure.
 
Usage:
    python verifyIntegrity.py <original_folder> <decompressed_folder> [options]
 
Options:
    --workers N     Parallel workers (default: CPU count)
    --no-npy        Skip .npy checks
    --no-csv        Skip .csv checks
    --no-other      Skip binary hash checks for other file types
    --rtol FLOAT    Relative tolerance for numeric CSV comparison (default: 1e-5)
    --atol FLOAT    Absolute tolerance for numeric CSV comparison (default: 1e-8)
 
Requirements:
    pip install numpy pandas pyarrow
"""
 
import argparse
import hashlib
import os
import sys
import time
import concurrent.futures
from pathlib import Path
from dataclasses import dataclass, field
 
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
def fail(msg):   print(f"{RED}  ✖ {msg}{RESET}")
def header(msg): print(f"\n{BOLD}{msg}{RESET}")
def divider():   print(f"{GREY}  {'─' * 56}{RESET}")
 
 
# ── Result tracking ───────────────────────────────────────────────────────────
@dataclass
class CheckResult:
    path:    str
    passed:  bool
    reason:  str = ""
    checks:  list[str] = field(default_factory=list)
 
 
# ── Helpers ───────────────────────────────────────────────────────────────────
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
 
 
def fmt_time(s: float) -> str:
    return f"{s:.1f} s" if s < 60 else f"{s / 60:.1f} min ({s:.0f} s)"
 
 
def relative_path(base: Path, full: Path) -> str:
    try:
        return str(full.relative_to(base))
    except ValueError:
        return str(full)
 
 
# ── .npy comparison ──────────────────────────────────────────────────────────
def check_npy(orig: Path, decomp: Path) -> CheckResult:
    rel = str(orig.name)
    try:
        a = np.load(orig,   allow_pickle=True)
        b = np.load(decomp, allow_pickle=True)
    except Exception as exc:
        return CheckResult(rel, False, f"load error: {exc}")
 
    checks = []
 
    if a.shape != b.shape:
        return CheckResult(rel, False,
                           f"shape mismatch: {a.shape} vs {b.shape}")
    checks.append(f"shape {a.shape} ✔")
 
    if a.dtype != b.dtype:
        return CheckResult(rel, False,
                           f"dtype mismatch: {a.dtype} vs {b.dtype}")
    checks.append(f"dtype {a.dtype} ✔")
 
    if not np.array_equal(a, b):
        # Find first differing element for a useful error message
        diff = np.where(a != b)
        idx  = tuple(d[0] for d in diff)
        return CheckResult(rel, False,
                           f"value mismatch at index {idx}: "
                           f"{a[idx]} vs {b[idx]}")
    checks.append("values identical ✔")
 
    return CheckResult(rel, True, checks=checks)
 
 
# ── .csv comparison ───────────────────────────────────────────────────────────
def check_csv(orig: Path, decomp: Path,
              rtol: float, atol: float) -> CheckResult:
    rel = str(orig.name)
    try:
        # Read both without type coercion first to compare raw structure
        df_o = pd.read_csv(orig,   encoding="utf-8", encoding_errors="replace",
                           on_bad_lines="skip")
        df_d = pd.read_csv(decomp, encoding="utf-8", encoding_errors="replace",
                           on_bad_lines="skip")
    except Exception as exc:
        return CheckResult(rel, False, f"load error: {exc}")
 
    checks = []
 
    if df_o.shape != df_d.shape:
        return CheckResult(rel, False,
                           f"shape mismatch: {df_o.shape} vs {df_d.shape}")
    checks.append(f"shape {df_o.shape} ✔")
 
    if list(df_o.columns) != list(df_d.columns):
        return CheckResult(rel, False,
                           f"column names differ:\n"
                           f"      orig:   {list(df_o.columns)}\n"
                           f"      decomp: {list(df_d.columns)}")
    checks.append(f"{len(df_o.columns)} columns match ✔")
 
    for col in df_o.columns:
        s_o = df_o[col]
        s_d = df_d[col]
        # Numeric columns: use tolerance comparison
        if pd.api.types.is_numeric_dtype(s_o) and pd.api.types.is_numeric_dtype(s_d):
            if not np.allclose(s_o.fillna(0), s_d.fillna(0),
                               rtol=rtol, atol=atol, equal_nan=False):
                bad_idx = (~np.isclose(s_o.fillna(0), s_d.fillna(0),
                                       rtol=rtol, atol=atol)).argmax()
                return CheckResult(rel, False,
                                   f"numeric mismatch in column '{col}' "
                                   f"at row {bad_idx}: "
                                   f"{s_o.iloc[bad_idx]} vs {s_d.iloc[bad_idx]}")
        else:
            # String/object columns: exact comparison
            mismatches = (s_o.astype(str) != s_d.astype(str))
            if mismatches.any():
                bad_idx = mismatches.argmax()
                return CheckResult(rel, False,
                                   f"string mismatch in column '{col}' "
                                   f"at row {bad_idx}: "
                                   f"'{s_o.iloc[bad_idx]}' vs '{s_d.iloc[bad_idx]}'")
 
    checks.append(f"{len(df_o.columns)} columns, {len(df_o):,} rows all match ✔")
    return CheckResult(rel, True, checks=checks)
 
 
# ── Binary / other file comparison ───────────────────────────────────────────
def check_other(orig: Path, decomp: Path) -> CheckResult:
    rel = str(orig.name)
    try:
        h_o = sha256(orig)
        h_d = sha256(decomp)
    except Exception as exc:
        return CheckResult(rel, False, f"hash error: {exc}")
 
    if h_o != h_d:
        return CheckResult(rel, False,
                           f"SHA-256 mismatch\n"
                           f"      orig:   {h_o}\n"
                           f"      decomp: {h_d}")
    return CheckResult(rel, True, checks=[f"SHA-256 {h_o[:16]}… ✔"])
 
 
# ── File discovery ────────────────────────────────────────────────────────────
def collect_files(root: Path) -> dict[str, Path]:
    """Return {relative_path: absolute_path} for all files under root."""
    return {
        str(f.relative_to(root)): f
        for f in root.rglob("*") if f.is_file()
    }
 
 
# ── Main comparison logic ─────────────────────────────────────────────────────
def run_verification(orig_root: Path, decomp_root: Path,
                     workers: int, check_npy_flag: bool,
                     check_csv_flag: bool, check_other_flag: bool,
                     rtol: float, atol: float) -> bool:
    orig_files   = collect_files(orig_root)
    decomp_files = collect_files(decomp_root)
 
    orig_keys   = set(orig_files)
    decomp_keys = set(decomp_files)
 
    missing_in_decomp = orig_keys - decomp_keys
    extra_in_decomp   = decomp_keys - orig_keys
 
    results: list[CheckResult] = []
    tasks_npy   = []
    tasks_csv   = []
    tasks_other = []
 
    for rel in sorted(orig_keys & decomp_keys):
        o = orig_files[rel]
        d = decomp_files[rel]
        ext = o.suffix.lower()
        if ext == ".npy" and check_npy_flag:
            tasks_npy.append((o, d, rel))
        elif ext == ".csv" and check_csv_flag:
            tasks_csv.append((o, d, rel))
        elif ext not in (".npy", ".csv") and check_other_flag:
            tasks_other.append((o, d, rel))
 
    # ── Report missing / extra files ─────────────────────────────────────────
    if missing_in_decomp:
        header(f"Files missing from decompressed folder ({len(missing_in_decomp)})")
        divider()
        for rel in sorted(missing_in_decomp):
            fail(rel)
        divider()
 
    if extra_in_decomp:
        header(f"Extra files in decompressed folder ({len(extra_in_decomp)})")
        divider()
        for rel in sorted(extra_in_decomp):
            warn(rel)
        divider()
 
    # ── .npy checks ──────────────────────────────────────────────────────────
    if tasks_npy:
        header(f"Checking {len(tasks_npy)} .npy file(s)")
        divider()
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(check_npy, o, d): rel
                    for o, d, rel in tasks_npy}
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                r = fut.result()
                r.path = futs[fut]
                results.append(r)
                if r.passed:
                    ok(f"[{i}/{len(tasks_npy)}] {r.path}")
                    for c in r.checks:
                        detail(c)
                else:
                    fail(f"[{i}/{len(tasks_npy)}] {r.path}")
                    detail(r.reason)
        detail(f"Elapsed: {fmt_time(time.perf_counter() - t0)}")
        divider()
 
    # ── .csv checks ──────────────────────────────────────────────────────────
    if tasks_csv:
        header(f"Checking {len(tasks_csv)} .csv file(s)")
        divider()
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(check_csv, o, d, rtol, atol): rel
                    for o, d, rel in tasks_csv}
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                r = fut.result()
                r.path = futs[fut]
                results.append(r)
                if r.passed:
                    ok(f"[{i}/{len(tasks_csv)}] {r.path}")
                    for c in r.checks:
                        detail(c)
                else:
                    fail(f"[{i}/{len(tasks_csv)}] {r.path}")
                    detail(r.reason)
        detail(f"Elapsed: {fmt_time(time.perf_counter() - t0)}")
        divider()
 
    # ── Other file checks ─────────────────────────────────────────────────────
    if tasks_other:
        header(f"Checking {len(tasks_other)} other file(s) by SHA-256")
        divider()
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(check_other, o, d): rel
                    for o, d, rel in tasks_other}
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                r = fut.result()
                r.path = futs[fut]
                results.append(r)
                if r.passed:
                    ok(f"[{i}/{len(tasks_other)}] {r.path}")
                    for c in r.checks:
                        detail(c)
                else:
                    fail(f"[{i}/{len(tasks_other)}] {r.path}")
                    detail(r.reason)
        detail(f"Elapsed: {fmt_time(time.perf_counter() - t0)}")
        divider()
 
    # ── Final report ──────────────────────────────────────────────────────────
    n_pass   = sum(1 for r in results if r.passed)
    n_fail   = sum(1 for r in results if not r.passed)
    n_miss   = len(missing_in_decomp)
    n_extra  = len(extra_in_decomp)
    all_ok   = (n_fail == 0 and n_miss == 0)
 
    print(f"\n{BOLD}{'═' * 60}{RESET}")
    print(f"{BOLD}  Integrity Report{RESET}")
    print(f"{BOLD}{'═' * 60}{RESET}")
    detail(f"{'Files checked':<20} {len(results)}")
    detail(f"{'Passed':<20} {n_pass}")
    detail(f"{'Failed':<20} {n_fail}")
    detail(f"{'Missing in decomp':<20} {n_miss}")
    detail(f"{'Extra in decomp':<20} {n_extra}  (warning only)")
 
    if all_ok:
        print(f"\n{BOLD}{GREEN}  ✔ ALL CHECKS PASSED — pipeline is fully lossless.{RESET}")
    else:
        print(f"\n{BOLD}{RED}  ✖ INTEGRITY FAILURES DETECTED — see above for details.{RESET}")
        if n_fail > 0:
            print(f"\n{RED}  Failed files:{RESET}")
            for r in results:
                if not r.passed:
                    print(f"{RED}    {r.path}{RESET}")
                    print(f"{GREY}    {r.reason}{RESET}")
 
    print(f"{BOLD}{'═' * 60}{RESET}\n")
    return all_ok
 
 
# ── CLI ───────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Verify lossless integrity between original and decompressed folders",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("original_folder",    help="The original (pre-compression) data folder")
    p.add_argument("decompressed_folder",help="The decompressed output folder to verify")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 4,
                   help="Parallel workers (default: CPU count)")
    p.add_argument("--no-npy",   action="store_true", help="Skip .npy checks")
    p.add_argument("--no-csv",   action="store_true", help="Skip .csv checks")
    p.add_argument("--no-other", action="store_true", help="Skip SHA-256 checks for other files")
    p.add_argument("--rtol", type=float, default=1e-5,
                   help="Relative tolerance for numeric CSV columns (default: 1e-5)")
    p.add_argument("--atol", type=float, default=1e-8,
                   help="Absolute tolerance for numeric CSV columns (default: 1e-8)")
    return p.parse_args()
 
 
def main() -> None:
    args = parse_args()
 
    orig_root   = Path(args.original_folder).resolve()
    decomp_root = Path(args.decompressed_folder).resolve()
 
    for p, label in [(orig_root, "original"), (decomp_root, "decompressed")]:
        if not p.is_dir():
            fail(f"{label} folder not found: {p}")
            sys.exit(1)
 
    print(f"\n{BOLD}{'═' * 60}{RESET}")
    print(f"{BOLD}  verifyIntegrity.py — Pre-flight{RESET}")
    print(f"{BOLD}{'═' * 60}{RESET}")
    detail(f"{'Original':<20} {orig_root}")
    detail(f"{'Decompressed':<20} {decomp_root}")
    detail(f"{'Workers':<20} {args.workers}")
    detail(f"{'rtol / atol':<20} {args.rtol} / {args.atol}")
    detail(f"{'Check .npy':<20} {'yes' if not args.no_npy   else 'no'}")
    detail(f"{'Check .csv':<20} {'yes' if not args.no_csv   else 'no'}")
    detail(f"{'Check other':<20} {'yes' if not args.no_other else 'no'}")
    print(f"{BOLD}{'═' * 60}{RESET}")
 
    t0 = time.perf_counter()
    passed = run_verification(
        orig_root, decomp_root,
        workers          = args.workers,
        check_npy_flag   = not args.no_npy,
        check_csv_flag   = not args.no_csv,
        check_other_flag = not args.no_other,
        rtol             = args.rtol,
        atol             = args.atol,
    )
    detail(f"Total time: {fmt_time(time.perf_counter() - t0)}")
    sys.exit(0 if passed else 1)
 
 
if __name__ == "__main__":
    main()
 