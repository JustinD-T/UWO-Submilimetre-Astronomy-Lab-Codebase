"""
StartCommunication.py  –  High-Speed Headless Data Recorder
============================================================
Architecture
------------
                ┌─────────────────────────────────┐
                │   SPECTRUM THREAD (tight loop)   │
                │  initiate → wait OPC → read →    │
                │  push to spec_queue → initiate…  │
                └──────────────┬──────────────────┘
                               │ spec_queue
                ┌──────────────▼──────────────────┐
                │      MAIN / COORDINATOR THREAD   │
                │  pop spectrum result             │
                │  read pressure (inline, fast)    │
                │  compute metrics                 │
                │  push to write_queue             │
                │  print status line               │
                └──────────────┬──────────────────┘
                               │ write_queue
                ┌──────────────▼──────────────────┐
                │     BACKGROUND CSV WRITER        │
                │  format row → append → flush     │
                └─────────────────────────────────┘
                ┌─────────────────────────────────┐
                │     STDIN WATCHER THREAD         │
                │  blocks on input() →             │
                │  sets stop_event on Enter        │
                └─────────────────────────────────┘

Key design decisions
--------------------
* The spectrum thread NEVER sleeps intentionally.  As soon as get_amplitudes()
  returns (which already re-initiates the next sweep internally), it loops back
  and waits for OPC.  This keeps the analyzer integrating continuously.

* Pressure reads happen in the coordinator thread while the spectrum thread is
  busy waiting.  They are NOT run concurrently with the spectrum fetch because
  the pressure serial read is fast (~3 ms) and avoids the overhead of spawning
  futures every cycle.

* CSV writes are fully off the hot path.  The write_queue is unbounded so a
  slow disk never blocks the measurement loop.  The writer flushes + fsyncs
  every N rows so a crash leaves a valid file.

* If the pressure sensor dies mid-run, the coordinator catches the exception,
  flags pressure as failed, and continues recording spectrum data with empty
  pressure columns.

* The CSV format, column order, file prefix (HSReader_), and log folder are
  identical to the original implementation.

* Pressing Enter triggers a clean shutdown identical to Ctrl+C, after which
  end_protocol() is called automatically.
"""

from PressureSensor import PressureSensor
from SpectrumAnalyzer import SpectrumAnalyzer

import sys
import os
import csv
import time
import json
import threading
import argparse
from queue import Queue, Empty
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from analysis.Utilities import loadData

# --- DEFAULTS ---
BASE_DATA_FOLDER = r'data'
BASE_EXPERIMENTS_FOLDER = r'experiments'


# ──────────────────────────────────────────────────────────────────────────────
#  END PROTOCOL  –  fill this in later
# ──────────────────────────────────────────────────────────────────────────────

def end_protocol(log_file_path, config):
    """
    Called automatically after a clean shutdown (Enter key or Ctrl+C).
    Writes and sorts data files
    """

    print("[HSReader] Logging Stop Called.")

    # Check if to delete data
    delete_data = input("Do you want to delete the raw data files? (y/n): ").strip().lower() == 'y'
    if delete_data:
        print("Are you sure you want to delete all data from this run? This action cannot be undone.")
        confirm = input("Type 'DELETE' to confirm: ").strip() == 'DELETE'
        if confirm:
            try:
                os.remove(log_file_path)
                print("Raw data file deleted.")
                return
            except Exception as e:
                print(f"Error deleting raw data file: {e}")
    else:
        print("Keeping raw data file. Proceeding with post-processing and organization…")

    # Move files from temp_logs to data with timestamped subfolder

    # Get data from user
    user = input("Enter name or initials of experimenter: ").strip()
    exp_desc = input("Enter brief experiment description (eg. CH3CN_Det): ").strip()
    proc_num = input("Enter procedure name/number (eg. P1): ").strip()
    timestamp = time.strftime('%Y%m%d-%H%M%S', time.localtime())

    # Create new csv path with user and description
    print(f"Creating data folder for {user} and experiment '{exp_desc}' with timestamp {timestamp}…")

    # Make data substructure
    new_filename = f"{timestamp}_{user}_{exp_desc}.csv"
    data_folder = os.path.join(BASE_DATA_FOLDER, f"{timestamp}_{user}_{exp_desc}")
    data_subfolder = os.path.join(data_folder, f"data")
    os.makedirs(data_folder, exist_ok=True)
    os.makedirs(data_subfolder, exist_ok=True)

    # Copy log file to new location
    new_log_path = os.path.join(data_folder, new_filename)
    os.rename(log_file_path, new_log_path)

    # Generate pickled data in subfolder
    print("Generating pickled data in subfolder…")
    powers, spectral_axis, pressure, metadata = loadData(new_log_path, create_pickled=False)
    np.save(os.path.join(data_subfolder, 'powers.npy'), powers)
    np.save(os.path.join(data_subfolder, 'freqs.npy'), spectral_axis)
    np.save(os.path.join(data_subfolder, 'pressure.npy'), pressure)
    with open(os.path.join(data_subfolder, 'metadata.json'), 'w') as f:
        json.dump(metadata, f, indent=4)
    
    print(f"Generating experiment folder at {os.path.join(BASE_EXPERIMENTS_FOLDER, f'{timestamp}_{user}_{exp_desc}')}…")
    # Create experiment folder with symlink to data
    exp_folder = os.path.join(BASE_EXPERIMENTS_FOLDER, f"{timestamp}_{user}_{exp_desc}")
    os.makedirs(exp_folder, exist_ok=True)

    # Create subfolders
    exp_data_folder = os.path.join(exp_folder, 'data')
    os.makedirs(exp_data_folder, exist_ok=True)
    os.makedirs(os.path.join(exp_folder, 'figures'), exist_ok=True)
    os.makedirs(os.path.join(exp_folder, 'figures', 'plots'))
    os.makedirs(os.path.join(exp_folder, 'figures', 'comparisons'))

    # Write metadata, config, and link to data in exp_data folder
    with open(os.path.join(exp_data_folder, 'metadata.json'), 'w') as f:
        json.dump(metadata, f, indent=4)
    with open(os.path.join(exp_data_folder, 'config.json'), 'w') as f:
        json.dump(config, f, indent=4)
    os.symlink(os.path.relpath(data_subfolder, exp_data_folder), os.path.join(exp_data_folder, 'experimental_data'))    

    # Create empty md file for notes
    with open(os.path.join(exp_folder, 'notes.md'), 'w') as f:
        f.write(f"# Experiment Notes for {user} – {exp_desc}\n\n")
        f.write(f"**Timestamp:** {timestamp}\n\n")
        f.write(f"**Procedure:** {proc_num}\n\n")
        f.write(f"**Data Size:** {powers.shape[1]} measurements\n\n")
        f.write("## Procedural Deviations\n\n - \n\n ## Important Notes\n\n - \n\n ## Observations \n\n- \n\n ## Analysis\n\n- \n")

    print(f"Post-Processing complete, data organized in folder: {exp_folder}")
    print(f"IMPORTANT: Please complete the {os.path.join(exp_folder, 'notes.md')} file with any important details, observations, or deviations from the procedure for future reference!")

# ──────────────────────────────────────────────────────────────────────────────
#  Stdin watcher thread
#  Blocks on input() in its own daemon thread.  The moment the user presses
#  Enter, it sets stop_event so the main loop exits cleanly on its next tick.
# ──────────────────────────────────────────────────────────────────────────────

def _stdin_watcher_thread(stop_event):
    """Wait for Enter key, then signal the main loop to stop."""
    try:
        input()   # blocks until Enter
    except EOFError:
        pass      # stdin closed (e.g. piped input) – treat as Enter
    if not stop_event.is_set():
        print("\n[HSReader] Enter pressed – initiating clean shutdown…")
        stop_event.set()


# ──────────────────────────────────────────────────────────────────────────────
#  Spectrum acquisition thread
#  Runs a tight acquire→queue loop with no unnecessary delays.
# ──────────────────────────────────────────────────────────────────────────────

def _spectrum_thread(analyzer, out_queue, stop_event, err_callback):
    """
    Dedicated spectrum acquisition loop.

    get_amplitudes() blocks until OPC (the sweep that was pre-initiated is
    complete), grabs the data, then immediately re-initiates the next sweep
    before returning.  We call it in a tight loop so there is never a gap
    between sweeps unless something else is slow.
    """
    while not stop_event.is_set():
        try:
            result = analyzer.get_amplitudes()
            out_queue.put(result)
        except Exception as e:
            err_callback(f"[Spectrum Thread ERROR] {e}")
            time.sleep(0.05)


# ──────────────────────────────────────────────────────────────────────────────
#  Background CSV writer thread
# ──────────────────────────────────────────────────────────────────────────────

def _csv_writer_thread(file_path, fields, non_freq_fields, write_queue,
                       stop_event, flush_every, has_spectrum, has_pressure):
    """
    Pops items off write_queue and appends them to the open CSV.
    Never blocks the measurement loop.
    Flushes + fsyncs every `flush_every` rows so a crash leaves valid data.
    """
    row_count = 0
    with open(file_path, mode='a', newline='') as fh:
        writer = csv.writer(fh)

        while not stop_event.is_set() or not write_queue.empty():
            try:
                item = write_queue.get(timeout=0.5)
            except Empty:
                continue

            data_map = {
                'Timestamp':              item['timestamp'],
                'Elapsed Time (s)':       item['elapsed'],
                'Cycle Count':            item['cycle_ct'],
            }
            if has_spectrum:
                data_map['Effective Integration (%)'] = item['eff_int_pct']
            if has_pressure:
                data_map['Pressure']      = item['pressure']
                data_map['Pressure_Unit'] = item['pressure_unit']

            row = [data_map.get(f, '') for f in non_freq_fields]
            row.extend(item.get('amplitudes', []))

            writer.writerow(row)
            row_count += 1

            if row_count % flush_every == 0:
                fh.flush()
                os.fsync(fh.fileno())

            write_queue.task_done()

        fh.flush()
        os.fsync(fh.fileno())


# ──────────────────────────────────────────────────────────────────────────────
#  CommunicationMaster
# ──────────────────────────────────────────────────────────────────────────────

class CommunicationMaster:

    def __init__(self, config, logp):
        self.config = config

        self.logging_path     = logp
        self.logging_enabled  = True
        self.spectrum_enabled = True
        self.pressure_enabled = True
        self.verbose          = True

        self._stop_event = threading.Event()

        # ── Instrument initialisation ──────────────────────────────────────
        if self.pressure_enabled:
            try:
                self.pressure_sensor = PressureSensor(
                    config['pressure_sensor'], self._pressure_cb)
            except Exception as e:
                print(f"[WARN] Pressure Sensor init failed (continuing without): {e}")
                self.pressure_enabled = False

        if self.spectrum_enabled:
            try:
                self.spectrum_analyzer = SpectrumAnalyzer(
                    config['spectrum_analyzer'], self._spectrum_cb)
            except Exception as e:
                print(f"[WARN] Spectrum Analyzer init failed (continuing without): {e}")
                self.spectrum_enabled = False

        # ── Logging setup ──────────────────────────────────────────────────
        if self.logging_enabled:
            self._setup_logging()

    # ── Logging / CSV setup ───────────────────────────────────────────────────

    def _setup_logging(self):
        os.makedirs(self.logging_path, exist_ok=True)

        timestamp = time.strftime('%Y%m%d-%H%M%S', time.localtime())
        log_file_path = os.path.join(
            self.logging_path, f'HSReader_{timestamp}.csv')
        self.log_file_path = log_file_path

        spec_header_info = {}
        self.spec_sweep_time_ms = None
        spectral_axis = []

        if self.spectrum_enabled:
            spec_header_info      = self.spectrum_analyzer.get_instrument_data()
            self.spec_sweep_time_ms = float(
                spec_header_info.get(
                    'Sweep Time (s)',
                    self.config['spectrum_analyzer']['visa'].get('sweep_time', 100)
                )
            )
            spectral_axis = self.spectrum_analyzer.get_spectral_axis()

        init_CO_conc = 'N/A'
        init_ml      = 'N/A'
        CO_bool = input('CO or Acetonitrile? (C/A): ')
        if CO_bool.lower() == 'c':
            init_CO_conc = input(
                "Enter initial CO Concentration in ppm (or leave blank to skip): ")
        self.gas_correction = None
        if CO_bool.lower() == 'a':
            init_ml = input(
                "Enter Acetonitrile Volume in mL (or leave blank to skip): ")
            _gc_raw = input(
                "Enter Acetonitrile gas correction coefficient "
                "(e.g. 0.4 – leave blank to skip): ").strip()
            n_cycles = input('Number of acetonitrile chamber cycles (or leave blank to skip): ')
            if _gc_raw:
                try:
                    self.gas_correction = float(_gc_raw)
                    print(f"[INFO] Gas correction coefficient set to "
                          f"{self.gas_correction} "
                          f"(applied to terminal display only).")
                except ValueError:
                    print("[WARN] Invalid gas correction value – ignoring.")
        init_ac_gc  = self.gas_correction if self.gas_correction is not None else 'N/A'
        input_gain  = input(
            "Enter Effective Gain at Input in dB (or leave blank to skip): ")
        description = input("Enter experiment description (or leave blank): ")
        temp = input("Enter steady-state chamber temperature in C (or leave blank to skip): ")
        variac_voltage = input("Enter variac voltage setting (or leave blank to skip): ")

        fields = [
            'Timestamp',
            'Elapsed Time (s)',
            'Cycle Count',
        ]
        if self.pressure_enabled:
            fields.extend(['Pressure', 'Pressure_Unit'])
        if self.spectrum_enabled:
            fields.insert(3, 'Effective Integration (%)')

        self.non_freq_fields = fields.copy()

        if self.spectrum_enabled:
            fields.extend([f"{freq} Hz" for freq in spectral_axis])

        self.fields = fields

        header = f"""# Experiment Log ({timestamp})
#    Experiment Description: {description}
# Experiment Configuration:
#    logging_enabled: {self.logging_enabled}
#    spectrum_enabled: {self.spectrum_enabled}
#    pressure_enabled: {self.pressure_enabled}
#    visualization_enabled: False
#    visual_update_cycle_interval: N/A (headless mode)
#    Effective Gain at Input (Db) : {input_gain if input_gain != '' else 'N/A'}
#    initial_CO_concentration (ppm): {init_CO_conc if init_CO_conc != '' else 'N/A'}
#    initial_Acetonitrile_volume (mL): {init_ml if init_ml != '' else 'N/A'}
#    number of acetonitrile chamber cycles: {n_cycles if n_cycles != '' else 'N/A'}
#    acetonitrile_gas_correction_coefficient: {init_ac_gc} (NOTE: applied to terminal display only - raw N2-equivalent sensor values are saved)
#       Formula used for display: P_true = P_indicated / correction_factor
#    Steady-State Chamber Temperature (C) : {temp if temp != '' else 'N/A'}
#    Variac Voltage Setting: {variac_voltage if variac_voltage != '' else 'N/A'}
# Serial Configuration ({'ENABLED' if self.pressure_enabled else 'DISABLED'}):
#    Port: {self.config['pressure_sensor']['serial'].get('port', 'COM1')}
#    Baudrate: {self.config['pressure_sensor']['serial'].get('baudrate', 9600)}
#    Bytesize: {self.config['pressure_sensor']['serial'].get('bytesize', 8)}
#    Parity: {self.config['pressure_sensor']['serial'].get('parity', 'N')}
#    Stopbits: {self.config['pressure_sensor']['serial'].get('stopbits', 1)}
#    Timeout (ms): {float(self.config['pressure_sensor']['serial'].get('timeout', 3)) * 1000}
# Spectrum Analyzer Configuration ({'ENABLED' if self.spectrum_enabled else 'DISABLED'}):
#    Resource String: {self.config['spectrum_analyzer']['visa'].get('resource_string', 'N/A')}
#    VISA Backend: {self.config['spectrum_analyzer'].get('visa_backend') or self.config['spectrum_analyzer']['visa'].get('visa_backend', 'None Specified')}
#    Timeout (ms): {self.config['spectrum_analyzer']['visa'].get('timeout', 'N/A')}
#    Data Format: {self.config['spectrum_analyzer']['visa'].get('data_format', 'N/A')}
#    Byte Order: {self.config['spectrum_analyzer']['visa'].get('byte_order', 'N/A')}
#    Number of Points: {spec_header_info.get('Number of Points', 'N/A')}
#    Sweep Time (s): {spec_header_info.get('Sweep Time (s)', 'N/A')}
#    Span: {spec_header_info.get('Span', 'N/A')}
#    RBW (Hz): {spec_header_info.get('RBW (Hz)', 'N/A')}
#    VBW (Hz): {spec_header_info.get('VBW (Hz)', 'N/A')}
#    Attenuation (dB): {spec_header_info.get('Attenuation (dB)', 'N/A')}
#    Detector Type: {spec_header_info.get('Detector Type', 'N/A')}
#    Amplitude Space: {spec_header_info.get('Amplitude Space', 'N/A')}
#    Frequency Start (Hz): {spec_header_info.get('Frequency Start (Hz)', 'N/A')}
#    Frequency Stop (Hz): {spec_header_info.get('Frequency Stop (Hz)', 'N/A')}
#    Center Frequency (Hz): {spec_header_info.get('Center Frequency (Hz)', 'N/A')}
#    Reference Level ({spec_header_info.get('Power Unit', 'N/A')}): {spec_header_info.get('Reference Level (dBm)', 'N/A')}
#    Power Unit: {spec_header_info.get('Power Unit', 'N/A')}
# Data Columns:
#    Timestamp: Time of the log entry in ISO 8601 format (measured at start of logging cycle)
#    Elapsed Time (s): Time since the start of logging in seconds (measured at start of logging cycle)
#    Cycle Count: Count of measurement cycle
#    Pressure Sensor Readings (if enabled):
#       Pressure: Pressure reading from the sensor in specified units
#       Pressure_Unit: Unit of the pressure reading
#    Spectrum Analyzer Readings (if enabled):
#       Effective Integration (%): Percentage of a full cycle the Spectrum Analyzer is integrating signal over
#       *amplitudes will be headed as their frequency value in Hz in subsequent columns (eg. 2450000000.0 Hz)*
"""
        with open(log_file_path, mode='w', newline='') as fh:
            fh.write(header)
            csv.writer(fh).writerow(self.fields)

    # ── Main run ──────────────────────────────────────────────────────────────

    def run(self):
        stop_event  = self._stop_event
        spec_queue  = Queue(maxsize=4)
        write_queue = Queue()

        # ── Start stdin watcher ────────────────────────────────────────────
        stdin_thread = threading.Thread(
            target=_stdin_watcher_thread,
            args=(stop_event,),
            name='StdinWatcher', daemon=True
        )
        stdin_thread.start()

        # ── Start spectrum thread ──────────────────────────────────────────
        spec_thread = None
        if self.spectrum_enabled:
            spec_thread = threading.Thread(
                target=_spectrum_thread,
                args=(self.spectrum_analyzer, spec_queue, stop_event,
                      lambda msg: print(msg)),
                name='SpectrumAcq', daemon=True
            )
            spec_thread.start()

        # ── Start CSV writer thread ────────────────────────────────────────
        writer_stop   = threading.Event()
        writer_thread = None
        if self.logging_enabled:
            writer_thread = threading.Thread(
                target=_csv_writer_thread,
                args=(self.log_file_path, self.fields, self.non_freq_fields,
                      write_queue, writer_stop, 50,
                      self.spectrum_enabled, self.pressure_enabled),
                name='CSVWriter', daemon=True
            )
            writer_thread.start()

        start_time   = time.time()
        cycle_ct     = 0
        prev_elapsed = None
        pressure_ok  = self.pressure_enabled

        print("\n[HSReader] Recording started.  Press Enter or Ctrl+C to stop.\n")
        print(f"  {'Cycle':>7}  {'Elapsed':>10}  {'Pressure':>16}  "
              f"{'Eff %':>7}  {'Int Time':>12}")
        print("  " + "-" * 62)

        run_completed_normally = False
        try:
            while not stop_event.is_set():
                loop_start = time.time()
                elapsed    = loop_start - start_time

                # ── 1. Grab the next completed spectrum sweep ──────────────
                s_res = None
                if self.spectrum_enabled:
                    try:
                        s_res = spec_queue.get(timeout=25.0)
                        spec_queue.task_done()
                    except Empty:
                        print("[WARN] Spectrum queue timeout – skipping cycle "
                              f"{cycle_ct}, row will NOT be written.")
                        continue

                # ── 2. Read pressure (fast serial, inline) ─────────────────
                p_res = None
                if pressure_ok:
                    try:
                        p_res = self.pressure_sensor.get_reading()
                    except Exception as e:
                        print(f"[ERROR] Pressure Sensor failed: {e}  "
                              f"(continuing spectrum-only recording)")
                        pressure_ok = False
                        try:
                            self.pressure_sensor.disconnect()
                        except Exception:
                            pass

                # ── 3. Metrics ─────────────────────────────────────────────
                cycle_time_ms = (
                    (elapsed - prev_elapsed) * 1000
                    if prev_elapsed is not None else 0.0
                )

                eff_int_pct = 0.0
                if s_res and self.spec_sweep_time_ms and cycle_time_ms > 0:
                    eff_int_pct = min(
                        100.0,
                        (self.spec_sweep_time_ms / cycle_time_ms) * 100.0
                    )

                pressure_val  = p_res['pressure'] if p_res else float('nan')
                pressure_unit = p_res['unit']      if p_res else 'nan'

                # ── 4. Terminal status line ────────────────────────────────
                if p_res:
                    p_display_val = (pressure_val / self.gas_correction
                                     if self.gas_correction is not None
                                     else pressure_val)
                    gc_marker  = '*' if self.gas_correction is not None else ' '
                    p_display  = f"{p_display_val:.3e}{gc_marker}{pressure_unit}"
                else:
                    p_display  = "  --   "

                sweep_time_s = (self.spec_sweep_time_ms / 1000.0
                                if self.spec_sweep_time_ms else 0.0)
                int_time_s   = sweep_time_s * (cycle_ct + 1)
                int_display  = f"{int_time_s:.1f} s" if self.spectrum_enabled else "  N/A  "

                print(
                    f"  {cycle_ct:>7d}  "
                    f"{elapsed:>10.1f}s  "
                    f"{p_display:>16}  "
                    f"{eff_int_pct:>7.1f}  "
                    f"{int_display:>12}"
                )

                # ── 5. Queue CSV row ───────────────────────────────────────
                if self.logging_enabled:
                    write_queue.put({
                        'timestamp':    time.strftime('%Y-%m-%dT%H:%M:%S',
                                                      time.localtime(loop_start)),
                        'elapsed':      elapsed,
                        'cycle_ct':     cycle_ct,
                        'eff_int_pct':  eff_int_pct,
                        'pressure':     pressure_val,
                        'pressure_unit': pressure_unit,
                        'amplitudes':   list(s_res['Amplitudes']) if s_res else [],
                    })

                prev_elapsed = elapsed
                cycle_ct    += 1

            run_completed_normally = True   # exited via stop_event (Enter), not exception

        except KeyboardInterrupt:
            print("\n[HSReader] Ctrl+C – initiating clean shutdown…")
        finally:
            self._shutdown(stop_event, writer_stop, spec_thread,
                           writer_thread, write_queue)
            end_protocol(self.log_file_path, self.config)

    # ── Shutdown ──────────────────────────────────────────────────────────────

    def _shutdown(self, stop_event, writer_stop,
                  spec_thread, writer_thread, write_queue):
        print("[HSReader] Stopping threads…")
        stop_event.set()

        if spec_thread and spec_thread.is_alive():
            spec_thread.join(timeout=5)

        writer_stop.set()
        if writer_thread and writer_thread.is_alive():
            write_queue.join()
            writer_thread.join(timeout=10)

        if self.pressure_enabled:
            try:
                self.pressure_sensor.disconnect()
            except Exception:
                pass

        print("[HSReader] Shutdown complete.")

    # ── Instrument callbacks ──────────────────────────────────────────────────

    def _pressure_cb(self, log_type, message):
        if log_type == 'error':
            print(f"[Pressure Sensor ERROR] {message}")
        elif log_type == 'message' and self.verbose:
            print(f"[Pressure Sensor] {message}")

    def _spectrum_cb(self, log_type, message):
        if log_type == 'error':
            print(f"[Spectrum Analyzer ERROR] {message}")
        elif log_type == 'message' and self.verbose:
            print(f"[Spectrum Analyzer] {message}")


# ──────────────────────────────────────────────────────────────────────────────
#  Entry point
# ──────────────────────────────────────────────────────────────────────────────

def load_config(path):
    with open(path, 'r') as fh:
        return json.load(fh)

# --- NOTE ---
# Previous terminal entrypoint is depreciated, utilize the new QuickStart.py for future revisions

# if __name__ == '__main__':
#     parser = argparse.ArgumentParser(
#         description='HSReader – High-Speed Headless Spectrum + Pressure Recorder')
    
#     parser.add_argument('-logp',   type=str, default=None,
#                         help='Logging folder path')
#     parser.add_argument('-config', type=str,
#                         default=r'Codebase\Communications\Config_HS.json',
#                         help='Path to configuration file')

#     args = parser.parse_args()

#     try:
#         config = load_config(args.config)
#     except Exception as e:
#         print(f"FATAL: Could not load config: {e}")
#         raise SystemExit(1)

#     master = CommunicationMaster(config, args.logp)
#     master.run()