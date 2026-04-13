""" 
methods for taking in n measurements and comparing them
"""
from Utilities import *
from Graphing import *
from SignalSim import *

from datetime import timedelta

from matplotlib import pyplot as plt
import numpy as np

class Comparison:

    def __init__(self, paths=None, savepath=None, normalize=None, processing_settings=None, config=None):
        "Data is accessed by a dict with keys being a ref and values being meta, powers, etc"

        # Terminal use:
        if config is None:
            self.save_path = savepath
            self.processing_settings = processing_settings

            # Load in all data
            self.init_data(paths, normalize)

            print("Data Initialized:")
            print(f"{len(self.refs)} Experiments, References: {self.refs}")

            # Allow user to rename references
            new_refs = []
            for ref in self.refs:
                new = input(f"Rename '{ref}' to: ")
                new_refs.append(new)

            # Change keys in data dict to new refs
            self.data = {new_refs[i] : self.data[self.refs[i]] for i in range(len(self.refs))}
            self.refs = new_refs

            # Process data
            self.process_data()
        
        else:
            self.save_path = config['save_path']
            self.processing_settings = {
                'sigma' : config['sigma'],
                'deg' : config['baseline_deg'],
                'n_sub' : config['baseline_window_size'],
                'bin_factor' : config['bin_factor'],
                'OFFSET_CENTER' : None if config['offset_center_freq'] == False else config['offset_center_freq'],
                'TRUNCATE_ENDS' : None if config['clip_freq_ends'] == False else config['clip_freq_ends'],
                'SLICE_DATA' : None if config['truncate_measurements'] == False else (config['truncate_measurements']['start_index'], config['truncate_measurements']['end_index']),
                'ZERO_CENTER' : None
            }

            # Load in all data
            self.init_data(config['paths'], config['normalize'])

            print("Data Initialized:")
            print(f"{len(self.refs)} Experiments, References: {self.refs}")

            # Allow user to rename references
            new_refs = []
            for ref in self.refs:
                new = input(f"Rename '{ref}' to: ")
                new_refs.append(new)

            # Change keys in data dict to new refs
            self.data = {new_refs[i] : self.data[self.refs[i]] for i in range(len(self.refs))}
            self.refs = new_refs

            # Process data
            self.process_data()

    def compare(self):
        """Runs all comparisons and saves them to the given path"""

        if not os.path.exists(self.save_path):
            os.makedirs(self.save_path, exist_ok=True)

        self.comparePressures()
        self.compareSignals()
        # self.compareFitSubtraction()

    def init_data(self, paths, normalize):
        """Takes in a list of paths and initialzies them to the class"""
        
        refs = []
        data = {}
        for path in paths:
            powers, freqs, pressures, meta = loadData(path)
            refs.append(meta['Experiment Description'])
            data[meta['Experiment Description']] = {
                'powers' : powers,
                'freqs' : freqs,
                'pressures' : pressures,
                'meta' : meta
            }
        
        # Slice Data
        if self.processing_settings['SLICE_DATA'] is not None:
            start_idx, end_idx = self.processing_settings['SLICE_DATA']
            for i in range(len(refs)):
                print(f'{i+1} : {refs[i]}')
            slice_target = int(input(f'Insert ID number of measurement target to slice: ')) - 1
            data[refs[slice_target]]['powers'] = data[refs[slice_target]]['powers'][:, start_idx:end_idx]
            print(f"Sliced {refs[slice_target]} to measurements {start_idx} to {end_idx}, measurements remaining: {data[refs[slice_target]]['powers'].shape[1]}")

        if normalize:
            min_time = min([data[ref]['powers'].shape[1]*float(data[ref]['meta']['Sweep Time (s)']) for ref in refs])
            for ref in refs:
                n_meas = int(min_time / float(data[ref]['meta']['Sweep Time (s)']))
                data[ref]['powers'] = data[ref]['powers'][:, :n_meas]
                data[ref]['pressures'] = data[ref]['pressures'][:n_meas]
            self.min_time = min_time

            # Also normalize frequency bins
            n_pts = []
            for ref in refs:
                n_pts.append(data[ref]['freqs'].shape[0])
                min_pts = min(n_pts)
                corr_factor = np.array(n_pts) / min_pts
                binning_factors = np.array(np.floor(self.processing_settings['bin_factor'] * corr_factor), dtype=int)

            # Also balance gains
            gains = []
            for ref in refs:
                gain = float(data[ref]['meta']['Effective Gain at Input (Db)'])
                gains.append(gain)
            
            for i in range(len(refs)):
                gain_factor = 10 ** ((gains[i]) / 20)
                data[refs[i]]['powers'] /= gain_factor

        self.binning_factors = binning_factors if normalize else self.processing_settings['bin_factor']
        self.refs = refs
        self.data = data
        self.normalize = normalize
    
    def process_data(self):

        new_pows = {}
        new_freqs = {}
        
        # zero center
        if self.processing_settings['ZERO_CENTER']:
            for ref in self.refs:
                freqs = self.data[ref]['freqs']
                median_pow = np.mean(np.median(self.data[ref]['powers'], axis=0))
                # Get middle three points
                center_freq = float(self.data[ref]['meta']['Center Frequency (Hz)'])
                middle_idx = np.argmin(np.abs(freqs - center_freq))
                self.data[ref]['powers'][middle_idx-1:middle_idx+2, :] = median_pow
                # or set any points 20x median to zero
                self.data[ref]['powers'][self.data[ref]['powers'] > 10*median_pow] = median_pow

        # truncate ends
        if self.processing_settings['TRUNCATE_ENDS'] is not None:
            for ref in self.refs:
                freqs = self.data[ref]['freqs']
                freq_mask = (freqs >= freqs.min() + self.processing_settings['TRUNCATE_ENDS']) & (freqs <= freqs.max() - self.processing_settings['TRUNCATE_ENDS'])
                self.data[ref]['freqs'] = freqs[freq_mask]
                self.data[ref]['powers'] = self.data[ref]['powers'][freq_mask, :]

        # center offset
        c_off = self.processing_settings['OFFSET_CENTER'] if self.processing_settings['OFFSET_CENTER'] is not None else 0
            
        # Skip cleaning routine
        for ref in self.refs:

            # Subtract baseline
            freqs = self.data[ref]['freqs']
            pow = subtractBaseline(self.data[ref]['powers'], freqs, (max(freqs)+min(freqs))/2+c_off, self.processing_settings['sigma'], self.processing_settings['deg'], self.processing_settings['n_sub'])

            # bin data
            if self.normalize:
                pows, freqs = binData(pow, freqs, self.binning_factors[self.refs.index(ref)])
            else:
                pows, freqs = binData(pow, freqs, self.processing_settings['bin_factor'])
            new_pows[ref] = pows
            new_freqs[ref] = freqs
        
        # Set processed data to class
        for ref in self.refs:
            self.data[ref]['powers'] = new_pows[ref]
            self.data[ref]['freqs'] = new_freqs[ref]
        



    # --- COMPARISONS --- 

    def comparePressures(self):
        for exp in self.refs:
            pressures = self.data[exp]['pressures']
            time_axis = float(self.data[exp]['meta']['Sweep Time (s)']) * np.arange(1, pressures.shape[0]+1, 1)

            plt.plot(time_axis, pressures, label=exp)
        
        plt.xlabel("Time (s)")
        plt.ylabel("Pressure (mbar)")
        plt.title("Pressure Comparison")
        plt.yscale('log')
        plt.grid()
        plt.legend()
        plt.savefig(os.path.join(self.save_path, "Pressure_Comparison.png"), dpi=300)
        plt.close()

    def compareSignals(self, sum_data=False, use_fit_sub=False):
        fig, ax = plt.subplots(figsize=(10, 6), facecolor='black')
        ax.set_facecolor('black')

        for exp in self.refs:
            spectral_axis = self.data[exp]['freqs'] - float(self.data[exp]['meta']['Center Frequency (Hz)'])
            sigma = self.processing_settings['sigma']

            # Integrate or average across measurements
            if use_fit_sub is False:
                powers = self.data[exp]['powers']
                signal = powers.sum(axis=1) if sum_data else powers.mean(axis=1)
            else:
                signal = self.fit_subtracted_powers[exp]

            # Outside-central-region mask for noise statistics
            outside_mask = (spectral_axis < -sigma) | (spectral_axis > sigma)
            signal_mean = np.mean(signal[outside_mask])
            signal_std = np.std(signal[outside_mask])

            # Plot signal and its noise mean
            line = ax.plot(spectral_axis, signal, linewidth=1, label=exp)
            color = line[0].get_color()

            ax.axhline(signal_mean, color=color, linestyle='--', linewidth=0.8,
                    alpha=0.8, label=f'{exp} — noise mean')
            ax.axhline(signal_mean + 3 * signal_std, color=color, linestyle=':',
                    linewidth=0.8, alpha=0.7, label=f'{exp} — ±3σ')
            ax.axhline(signal_mean - 3 * signal_std, color=color, linestyle=':',
                    linewidth=0.8, alpha=0.7)

        # Central region band
        ax.axvspan(-self.processing_settings['sigma'], self.processing_settings['sigma'],
                color='green', alpha=0.15, label=r'$\pm \sigma_{signal}$ Region')
        ax.axhline(0, color='white', linestyle='--', linewidth=0.5, alpha=0.4)

        ax.set_xlabel('Frequency (Hz)', color='white')
        ax.set_ylabel('Power (W)', color='white')

        main_title = 'Fit-Subtracted Signal Comparison' if use_fit_sub else 'Integrated Signal Comparison'
        full_title = main_title

        if hasattr(self, 'min_time'):
            subtitle = f'Total Integration Time: {timedelta(seconds=self.min_time/1000)}'
            full_title = f"{main_title}\n{subtitle}"

        ax.set_title(full_title, color='white', fontsize=12, pad=15)

        for spine in ax.spines.values():
            spine.set_color('white')
        ax.tick_params(colors='white')
        ax.legend(facecolor='black', labelcolor='white', fontsize=7)

        fig.tight_layout()
        plt.show()
        plt.savefig(os.path.join(self.save_path, "Signal_Comparison.png") if not use_fit_sub else os.path.join(self.save_path, "Fit_Subtracted_Signal_Comparison.png"), facecolor='black', dpi=300)
        plt.close()

    def compareFitSubtraction(self):
        ref0 = self.refs[0]
        center_freq = float(self.data[ref0]['meta']['Center Frequency (Hz)'])
        ref0_mean = np.mean(self.data[ref0]['powers'], axis=1)
        coeffs, fitted_curve = getCurveFit(ref0_mean, self.data[ref0]['freqs'], center_freq)
        P0, f0, tau, beta = coeffs

        def eval_fit(freqs, f0_shift=0.0):
            delta = (freqs - (f0 + f0_shift)) * tau
            with np.errstate(invalid='ignore', divide='ignore'):
                val = np.where(np.abs(delta) < 1e-10, 1.0, np.sin(delta) / delta)
            return P0 * (val ** 2) + beta

        subtracted_powers = {}
        for ref in self.refs:
            freqs = self.data[ref]['freqs']
            signal = np.mean(self.data[ref]['powers'], axis=1)

            # Optimize horizontal shift for this ref
            def shift_cost(params):
                return np.sum((signal - eval_fit(freqs, f0_shift=params[0])) ** 2)

            res = minimize(shift_cost, x0=[0.0], method='Nelder-Mead',
                        options={'xatol': 1.0, 'fatol': 1e-60, 'maxiter': 10000})
            best_shift = res.x[0]
            print(f"{ref} — optimal f0 shift: {best_shift:.4e} Hz")

            subtracted_powers[ref] = signal - eval_fit(freqs, f0_shift=best_shift)

        self.fit_subtracted_powers = subtracted_powers
        self.compareSignals(sum_data=False, use_fit_sub=True)

        # Plot raw signals vs fit for first ref
        fig, ax = plt.subplots(figsize=(10, 6), facecolor='black')
        ax.set_facecolor('black')
        spectral_axis = self.data[ref0]['freqs'] - center_freq

        for ref in self.refs:
            ax.plot(spectral_axis, self.data[ref]['powers'].mean(axis=1), label=f'Raw Signal - {ref}', linewidth=1)
        ax.plot(spectral_axis, fitted_curve, label='Fitted Curve', color='magenta', linestyle='--', linewidth=1)

        ax.set_xlabel('Frequency (Hz)', color='white')
        ax.set_ylabel('Power (W)', color='white')
        ax.set_title(f'Sinc² Fit for {ref0}', color='white')
        for spine in ax.spines.values():
            spine.set_color('white')
        ax.tick_params(colors='white')
        ax.legend(facecolor='black', labelcolor='white')
        fig.tight_layout()
        plt.savefig(os.path.join(self.save_path, f"{ref0}_Fit_Subtraction.png"), facecolor='black', dpi=300)
        plt.close()

# NOTE --- Unsure if previous terminal use works in new setup, depreciated as of now.

# if __name__ == "__main__":
    
#     # Currently supports the following comparisons:
#         # Pressure vs Time
    
#     # To add:
#         # Noise Reduction Comparison

#     # Useful paths
#     # 1st Acetonitrile Test: "Local Experiments\Experiments\Detection Tests\Acetonitrol\Detection Test #1\HSReader_20260323-203050.csv"
#     # 2nd Acetonitrile Test, with plate: "Local Experiments\Experiments\Detection Tests\Acetonitrol\Acetonitrile Detection #2\HSReader_20260324-160217_pickled_data"

#     # Processing Settings
#         # Setting set to None will ignore, otherwise will use the value in setting (eg. truncate_signal != False, it should =n_meas_to_cut)
#     processing_settings = {
#         'sigma' : 2.5e6,
#         'deg' : 3,
#         'n_sub' : 1,
#         'bin_factor' : 15,
#         'OFFSET_CENTER' : None, 
#         'SIMULATE_SIGNAL' : None, #Unsupported currently
#         'INTERPOLATE_PRESSURES' : None, #Unsupported currently
#         'TRUNCATE_ENDS' : 1.5e6, #Hz from each end of spectrum, None to ignore,
#         'ZERO_CENTER' : False, #Sets three middle points to zero
#         'SLICE_DATA' : (740, None), #Tuple of (start_idx, end_idx) to slice data to, None to ignore
#     }

#     # Formal
#     from argparse import ArgumentParser
#     parser = ArgumentParser()
#     parser.add_argument('--paths', required=True, nargs='+', default=[r''])
#     parser.add_argument('--savepath', type=str, default=r'Codebase\Analysis\Comparison Results')
#     parser.add_argument('--normalize', action='store_true', default=True, help="Truncate all measuements to integrated time of experiemnt with least data")
#     args = parser.parse_args()

#     comp = Comparison(args.paths, args.savepath, args.normalize, processing_settings=processing_settings)
#     comp.compare()