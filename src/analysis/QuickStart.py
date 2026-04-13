"""Simple wrapper for all analysis code"""

import os
import json
import glob
import shutil
from pathlib import Path
from datetime import datetime

from PIL import Image

from Comparison import Comparison
from Graphing import *

# -- DEFAULTS --

COMPARE_CONFIG_PATH = r'configs\comparison'
PLOT_CONFIG_PATH = r'configs\plotting'
EXPERIMENTS_PATH = r'experiments'

def loadComparisonConfig(path):
    with open(path, 'r') as f:
        config = json.load(f)
    return config

def loadPlottingConfig(path):
    with open(path, 'r') as f:
        config = json.load(f)
    return config

def createComparisonConfig():
    
    config = {
        "default_settings": {},
        "testing_settings": {}
    }
    
    # Default settings
    print("\n--- DEFAULT SETTINGS ---")
    config["default_settings"]["sigma"] = float(input("sigma (float): Width around center frequency to ignore in reduction: "))
    config["default_settings"]["baseline_deg"] = int(input("baseline_deg (int): Polynomial degree for baseline fitting: "))
    config["default_settings"]["baseline_window_size"] = int(input("baseline_window_size (int): Moving window size for baseline calculation: "))
    config["default_settings"]["bin_factor"] = int(input("bin_factor (int): Binning factor for data reduction: "))
    config["default_settings"]["offset_center_freq"] = input("use offset_center_freq (bool, Y/N): Center frequency offset: ").upper() == 'Y'
    config["default_settings"]["truncate_measurements"] = input("use truncate_measurements (bool, Y/N): Truncate measurements: ").upper() == 'Y'
    config["default_settings"]["clip_freq_ends"] = input("use clip_freq_ends (bool, Y/N): Clip frequency ends: ").upper() == 'Y'
    config["default_settings"]["normalize"] = input("normalize (bool, Y/N): Normalize data (Y reccomended): ").upper() == 'Y'
    
    # Testing settings
    print("\n--- TESTING SETTINGS ---")
    if config["default_settings"]["offset_center_freq"]:
        config["testing_settings"]["offset_center_freq"] = {
                "offset": float(input("offset_center_freq.offset (float, Hz): Offset value for center frequency: "))
            }
    else:
            config["testing_settings"]["offset_center_freq"] = {
                    "offset": None
                }
    
    if config["default_settings"]["truncate_measurements"]:
        config["testing_settings"]["truncate_measurements"] = {
            "start_index": int(input("truncate_measurements.start_index (int): Start index for truncation: ")),
            "end_index": int(input("truncate_measurements.end_index (int): End index for truncation: "))
    }
    else:
        config["testing_settings"]["truncate_measurements"] = {
            "start_index": None,
            "end_index": None
    }
    
    if config["default_settings"]["clip_freq_ends"]:
        config["testing_settings"]["clip_freq_ends"] = {
            "width": int(input("clip_freq_ends.width (int, Hz): Width for frequency clipping: "))
        }
    else:
        config["testing_settings"]["clip_freq_ends"] = {
            "width": None
        }
    
    # Save config
    filename = input("\nEnter config filename (without .json): ") + ".json"
    filepath = os.path.join(COMPARE_CONFIG_PATH, filename)
    with open(filepath, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"Config saved to {filepath}")

def createPlottingConfig():
    
    config = {
        "default_settings": {},
        "testing_settings": {}
    }
    
    # Default settings
    print("\n--- DEFAULT SETTINGS ---")
    config["default_settings"]["sigma"] = float(input("sigma (float): Width around center frequency to ignore in reduction: "))
    config["default_settings"]["baseline_deg"] = int(input("baseline_deg (int): Polynomial degree for baseline fitting: "))
    config["default_settings"]["baseline_window_size"] = int(input("baseline_window_size (int): Moving window size for baseline calculation: "))
    config["default_settings"]["bin_factor"] = int(input("bin_factor (int): Binning factor for data reduction: "))
    config["default_settings"]["offset_center_freq"] = input("use offset_center_freq (bool, Y/N): Center frequency offset: ").upper() == 'Y'
    config["default_settings"]["truncate_measurements"] = input("use truncate_measurements (bool, Y/N): Truncate measurements: ").upper() == 'Y'
    config["default_settings"]["clip_freq_ends"] = input("use clip_freq_ends (bool, Y/N): Clip frequency ends: ").upper() == 'Y'
    config["default_settings"]["plot_evolution"] = input("use plot_evolution (bool, Y/N): Plot evolution: ").upper() == 'Y'
    config["default_settings"]["change_title"] = input("use change_title (bool, Y/N): Change plot title: ").upper() == 'Y'
    
    # Testing settings
    print("\n--- TESTING SETTINGS ---")
    if config["default_settings"]["offset_center_freq"]:
        config["testing_settings"]["offset_center_freq"] = {
                "offset": float(input("offset_center_freq.offset (float, Hz): Offset value for center frequency: "))
            }
    else:
            config["testing_settings"]["offset_center_freq"] = {
                    "offset": None
                }
    
    if config["default_settings"]["truncate_measurements"]:
        config["testing_settings"]["truncate_measurements"] = {
            "start_index": int(input("truncate_measurements.start_index (int): Start index for truncation: ")),
            "end_index": int(input("truncate_measurements.end_index (int): End index for truncation: "))
        }
    else:
        config["testing_settings"]["truncate_measurements"] = {
            "start_index": None,
            "end_index": None
        }
    
    if config["default_settings"]["clip_freq_ends"]:
        config["testing_settings"]["clip_freq_ends"] = {
            "width": int(input("clip_freq_ends.width (int, Hz): Width for frequency clipping: "))
        }
    else:
        config["testing_settings"]["clip_freq_ends"] = {
            "width": None
        }
    
    if config["default_settings"]["plot_evolution"]:
        config["testing_settings"]["plot_evolution"] = {
            "step": int(input("plot_evolution.step (int): Step for evolution plotting: ")),
            "fps": int(input("plot_evolution.fps (int): Frames per second for evolution: ")),
            "ani_only" : bool(input("plot_evolution.ani_only (bool, Y/N): Save only animation (not indv. frames): ").upper() == 'Y')
        }
    else:
        config["testing_settings"]["plot_evolution"] = {
            "step": None,
            "fps": None
        }
    
    if config["default_settings"]["change_title"]:
        config["testing_settings"]["change_title"] = {
            "title": input("change_title.title (string): Custom plot title: ")
        }
    else:
        config["testing_settings"]["change_title"] = {
            "title": None
        }
    
    # Save config
    filename = input("\nEnter config filename (without .json): ") + ".json"
    filepath = os.path.join(PLOT_CONFIG_PATH, filename)
    with open(filepath, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"Config saved to {filepath}")

def comparison(config, paths):

    # Change paths to point to pointer file
    pointer_paths = []
    for path in config['paths']:
        pointer = os.path.join(path, 'experimental_data')
        pointer_paths.append(pointer)
    
    # add paths and savepath to config
    comp_save_path = os.path.join(paths[0], 'figures', 'comparisons', time.strftime("%Y%m%d-%H%M%S"))
    config['paths'] = paths
    config['save_path'] = comp_save_path

    # create comparison object
    comp = Comparison(config)
    comp.compare()

    # Add compared paths to config
    config['compared_paths'] = paths

    # Save comparison config used:
    with open(os.path.join(comp_save_path, 'comparison_config.json'), 'w') as f:
        json.dump(config, f, indent=2)

    print(f'Comparison complete, saved to {comp_save_path}.')

def plotting(config, path):
 
    # ── 1. Resolve settings from config ───────────────────────────────────────
    ds = config['default_settings']
    ts = config['testing_settings']
 
    sigma               = ds['sigma']
    baseline_deg        = ds['baseline_deg']
    baseline_window     = ds['baseline_window_size']
    bin_factor          = ds['bin_factor']
    use_offset          = ds['offset_center_freq']
    use_truncate        = ds['truncate_measurements']
    use_clip            = ds['clip_freq_ends']
    use_evolution       = ds['plot_evolution']
    use_custom_title    = ds['change_title']
 
    # ── 2. Load data ───────────────────────────────────────────────────────────
    data_path = os.path.join(path, 'data', 'experimental_data')
    powers, freqs, pressures, meta = loadData(data_path)
 
    center_freq = float(meta['Center Frequency (Hz)'])
 
    # ── 3. Optional: custom title ──────────────────────────────────────────────
    if use_custom_title and ts['change_title']['title']:
        meta['Experiment Description'] = ts['change_title']['title']
 
    # ── 4. Optional: center frequency offset ──────────────────────────────────
    if use_offset and ts['offset_center_freq']['offset'] is not None:
        center_freq += ts['offset_center_freq']['offset']
        meta['Center Frequency (Hz)'] = str(center_freq)
 
    # ── 5. Optional: clip frequency ends ──────────────────────────────────────
    if use_clip and ts['clip_freq_ends']['width'] is not None:
        width = ts['clip_freq_ends']['width']
        freq_mask = (freqs >= freqs.min() + width) & (freqs <= freqs.max() - width)
        freqs  = freqs[freq_mask]
        powers = powers[freq_mask, :]
 
    # ── 6. Optional: truncate measurements ────────────────────────────────────
    if use_truncate:
        start = ts['truncate_measurements']['start_index']
        end   = ts['truncate_measurements']['end_index']
        if start is not None and end is not None:
            powers     = powers[:, start:end]
            pressures  = pressures[start:end]
 
    # ── 7. Interpolate NaN pressures ──────────────────────────────────────────
    if np.isnan(pressures).any():
        from SignalSim import interpolatePressures
        pressures = interpolatePressures(
            pressures, int(powers.shape[1]), float(meta.get('Sweep Time (s)', 4))
        )
 
    # ── 8. Sigma-clip outlier sweeps ──────────────────────────────────────────
    powers, _ = cleanData(powers, freqs, center_freq, sigma,
                          deg=baseline_deg, n_sub=baseline_window)
 
    # ── 9. Baseline subtraction ───────────────────────────────────────────────
    powers = subtractBaseline(powers, freqs, center_freq, sigma,
                              baseline_deg, baseline_window)
 
    # ── 10. Frequency binning ─────────────────────────────────────────────────
    powers, freqs = binData(powers, freqs, n=bin_factor)
 
    # ── 11. Resolve output directory ──────────────────────────────────────────
    timestamp  = time.strftime('%Y%m%d-%H%M%S')
    out_dir    = Path(path) / 'figures' / 'plots' / timestamp
    out_dir.mkdir(parents=True, exist_ok=True)
 
    # ── 12. Standard plots ────────────────────────────────────────────────────
    title       = meta.get('Experiment Description', os.path.basename(path))
    end_pressure = np.round(pressures[-1], 4)
 
    plotNoiseVsTimeAndMeasurement(
        powers, freqs, meta, sigma,
        save_fig=True
    )
    # Move file to timestamped output dir (function writes to legacy hardcoded path)
    _move_if_exists(
        r'Codebase\Analysis\Figure Dump\noise_vs_time_measurement.png',
        out_dir / 'noise_vs_time_measurement.png'
    )
 
    plotSignal(
        powers, freqs, title, sigma, center_freq,
        end_pressure=end_pressure, sum_data=True,
        save_fig=True, path=str(out_dir / 'signal_plot.png')
    )
 
    plotBaseline(
        powers, freqs, center_freq, sigma,
        deg=baseline_deg, n_sub=baseline_window,
        save_fig=True
    )
    _move_if_exists(
        r'Codebase\Analysis\Figure Dump\baseline_fits.png',
        out_dir / 'baseline_fits.png'
    )
 
    # ── 13. Optional: evolution animation ────────────────────────────────────
    if use_evolution and ts['plot_evolution']['step'] is not None:
        step     = ts['plot_evolution']['step']
        fps      = ts['plot_evolution']['fps']
        ani_only = ts['plot_evolution'].get('ani_only', False)
 
        evo_dir = out_dir / 'evolution'
        evo_dir.mkdir(exist_ok=True)
 
        frame_paths = []
        for j in np.arange(0, powers.shape[1], step)[:-1]:
            end_idx    = j + step
            frame_path = str(evo_dir / f'evolution_plot_{end_idx}.png')
            plotSignal(
                powers[:, :end_idx], freqs,
                f"{title} — First {end_idx} Measurements",
                sigma, center_freq,
                end_pressure=np.round(pressures[end_idx - 1], 4),
                sum_data=True, save_fig=True, path=frame_path
            )
            frame_paths.append(frame_path)
 
        # Build animated GIF
        if frame_paths:
            delay_ms  = int(1000 / fps) if fps > 0 else 200
            images    = [Image.open(p) for p in frame_paths]
            gif_path  = str(evo_dir / 'evolution_animation.gif')
            images[0].save(
                gif_path,
                save_all=True,
                append_images=images[1:],
                duration=delay_ms,
                loop=0
            )
            print(f"Evolution animation saved to {gif_path}")
 
            if ani_only:
                for p in frame_paths:
                    os.remove(p)
                print("Individual evolution frames removed.")
 
    # ── 14. Write run info file ───────────────────────────────────────────────
    info_lines = [
        f"Run Timestamp: {datetime.now().isoformat(timespec='seconds')}",
        f"Data Path: {path}",
        "",
        "[Processing Settings]",
        f"sigma: {sigma}",
        f"baseline_deg: {baseline_deg}",
        f"baseline_window_size: {baseline_window}",
        f"bin_factor: {bin_factor}",
        f"offset_center_freq: {use_offset}",
    ]
    if use_offset:
        info_lines.append(f"  offset: {ts['offset_center_freq']['offset']}")
        info_lines.append(f"  center_freq_after_offset: {center_freq}")
    info_lines += [
        f"clip_freq_ends: {use_clip}",
    ]
    if use_clip:
        info_lines.append(f"  width: {ts['clip_freq_ends']['width']}")
    info_lines += [
        f"truncate_measurements: {use_truncate}",
    ]
    if use_truncate:
        info_lines.append(f"  start_index: {ts['truncate_measurements']['start_index']}")
        info_lines.append(f"  end_index: {ts['truncate_measurements']['end_index']}")
    info_lines += [
        f"plot_evolution: {use_evolution}",
        f"change_title: {use_custom_title}",
        "",
        "[Data Summary]",
        f"powers_shape: {powers.shape}",
        f"freqs_shape: {freqs.shape}",
        f"n_pressures: {len(pressures)}",
        f"center_frequency_Hz: {center_freq}",
        f"experiment_description: {meta.get('Experiment Description', 'N/A')}",
    ]
 
    (out_dir / 'Analysis_Run_Info.txt').write_text(
        "\n".join(info_lines), encoding='utf-8'
    )
 
    print(f"Plotting complete. Figures saved to {out_dir}")
 
 
# ── Helper ─────────────────────────────────────────────────────────────────────
 
def _move_if_exists(src, dst):
    """Move a file from src to dst if it exists (handles legacy hardcoded save paths)."""
    src = Path(src)
    if src.exists():
        shutil.move(str(src), str(dst))
 

if __name__ == "__main__":

    # Ask user basic questions
    dec1 = input("Comparison or plotting? (C/P): ").strip().upper()

    if dec1 == 'C':
        # Get config
        dec_conf = input("Create new config for comparison? (Y/N): ").strip().upper()
        if dec_conf == 'Y':
            createComparisonConfig()

        for i, file in enumerate(os.listdir(COMPARE_CONFIG_PATH)):
            if file.endswith(".json"):
                print(f"{i+1}: {file}")
        config_input = input("Enter the number of the config file to use (e.g. 1): ")
        try:
            config_file = os.listdir(COMPARE_CONFIG_PATH)[int(config_input)-1]
            config = loadComparisonConfig(os.path.join(COMPARE_CONFIG_PATH, config_file))
        except (IndexError, ValueError):
            print("Invalid input. Please enter a valid number corresponding to a config file.")
            exit(1)

        # Get filepaths
        for i, file in enumerate(os.listdir(EXPERIMENTS_PATH)):
            print(f'{i+1} : {file}')
        print("NOTE: Not all experiments are compatable for comparison due to structural differences in data (all post-CH3CN are compatable).")
        print("NOTE: Comparisons will be saved in 'comparisons' folder for the first inputted folder")
        dec_files = input("Enter the numbers of the experiment folders to compare, separated by commas (e.g. 1,13,32): ")
        paths = [os.path.join(EXPERIMENTS_PATH, os.listdir(EXPERIMENTS_PATH)[int(num)-1]) for num in dec_files.split(',')]

        print(f"Running comparison for {', '.join(paths)} with config {config_file}, output to {os.path.join(EXPERIMENTS_PATH, os.listdir(EXPERIMENTS_PATH)[int(dec_files.split(',')[0])-1], 'figures', 'comparisons')}...")
        
        # Run comparison
        comparison(config, paths)

    if dec1 == 'P':
        # Get config
        dec_conf = input("Create new config for plotting? (Y/N): ").strip().upper()
        if dec_conf == 'Y':
            createPlottingConfig()

        for i, file in enumerate(os.listdir(PLOT_CONFIG_PATH)):
            if file.endswith(".json"):
                print(f"{i+1}: {file}")
        config_input = input("Enter the number of the config file to use (e.g. 1): ")
        try:
            config_file = os.listdir(PLOT_CONFIG_PATH)[int(config_input)-1]
            config = loadPlottingConfig(os.path.join(PLOT_CONFIG_PATH, config_file))
        except (IndexError, ValueError):
            print("Invalid input. Please enter a valid number corresponding to a config file.")
            exit(1)

        # Get filepaths
        for i, file in enumerate(os.listdir(EXPERIMENTS_PATH)):
            print(f'{i+1} : {file}')
        print("NOTE: Not all experiments are compatable for plotting due to structural differences in data (all post-CH3CN are compatable).")
        dec_files = int(input("Enter the number of the experiment folder to plot: ")) - 1
        path = os.path.join(EXPERIMENTS_PATH, os.listdir(EXPERIMENTS_PATH)[dec_files])

        print(f"Running plot for {path} with config {config_file}, output to {os.path.join(path, 'figures', 'plots')}...")

        # Run plotting
        plotting(config, path)


    else:
        print("Invalid input. Please enter 'C' for comparison or 'P' for plotting.")
        exit(1)