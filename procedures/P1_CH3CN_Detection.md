# P1: CH3CN Detection Procedure

**Last Updated**: April 11th, 2026\
**Author**: Justin Domagala-Tang \
**Corresponding Contact**: jdomaga2@uwo.ca 

### Description
Procedure for detecting ambient-temperature CH3CN (Acetonitrile) in the gas cell.

### Procedure
1. Power all DC supplies, and their routes leading to RF instruments in the chain (add specific voltage/currents here later).
2. Plug in the vacuum gauge.
3. Turn on the spectrum analyzer and the frequency generators.
4. Set the frequency generators to the frequency defined in the lab notebook (add here later, alongside eqn), and 10Db amplitude. Also set "Frequency Reference" and "Amplitude Reference" on in their respective menu settings.
5. Switch RF to on, tune both gunn oscillators to their speficication sheets, adjusting tuning mic slightly to reach a lock on both PLLs.
6. Set spectrum analyzer to a central frequency at the IF of the generators, with a span of approx 20MhZ. Ensure that the center frequency of the incident signal is at the proper IF, thereby ensuring that the PLL locks are at the proper frequency. Then attenuate the incident signal and turn off it's frequency generator.
7. Ensure that the measurement side of the chamber's RF horn is propertly centered on the middle of the chamber, and the lens is one focal length from the horn (marked by tape).
8. Set the exhaust of the vacuum chamber to outside the window.
9. Open valve leading to the vacuum pump, and turn on until pressure is approx. 0.1 mbar.
    - It is important to 'cycle' all used valves. Air can be trapped in the ball valve, so constantly open/close during all vacuum operations. 
10. Close the vacuum pump valve and shut off the pump, remove the KF flange holding the auxillary chamber and remove.
11. Fill the auxillary chamber with a maximum of 10ml of acetonitrile, then re-connect.
12. Open auxillary chamber to evaporate the acetonitrile.
13. Close auxillary chamber, then re-pump down to approx. 0.13mbar.
14. Repeat steps 12-13 until the pressure does not rise when opening the auxillary chamber.
15. Pump down to the desired pressure (generally 0.05 mbar), then close all valves.
16. Run quickStart.py in communications, ensuring all spectrum analyzer settings are propertly set.
17. Press enter when done reading all data, then continue with P0.