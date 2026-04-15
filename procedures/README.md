# `procedures/` – Experimental Procedures

Step-by-step lab procedures for all experimental operations. These are the authoritative reference documents for conducting experiments in the Submillimetre Astronomy Laboratory. Always consult the relevant procedure before beginning any run.

---

## Procedures Index

| File | ID | Description |
|------|----|-------------|
| `P0_Shutdown_Protocol.md` | P0 | Safe shutdown of the full experimental setup |
| `P1_CH3CN_Detection.md` | P1 | Acetonitrile (CH₃CN) thermal emission detection |
| `P1I_CH3CN_Detection_Endcap.md` | P1I | CH₃CN detection — endcap variant of the chamber setup |
| `P2_CO_Detection.md` | P2 | Carbon Monoxide (CO) thermal emission detection |
| `P3_Vaccum_Stability.md` | P3 | Vacuum chamber stability and leak testing |
| `P4_Incident_Signal_Classification.md` | P4 | Classification and characterization of the incident RF beam |
| `P4_Gas_Cell_Refitting.md` | P5 | Refitting and cleaning of the gas cell. |


---

## Procedure Numbering

Procedures are numbered to reflect the logical sequence of operations:

- **P0** is the shutdown protocol and should be executed at the end of every session regardless of which experiment was run.
- **P1 / P1I / P2** are the primary detection experiments (gas-specific).
- **P3** is a diagnostic/setup procedure run to confirm chamber integrity before any gas is introduced.
- **P4** is a characterization procedure for the incident signal, useful when reconfiguring the RF chain or after any hardware change.
- **P5** is a cleaning procedure for the gas cell, useful when vacuum stability degrades.

---

## Usage Notes

- Procedures are written in Markdown and are meant to be read on screen during the experiment.
- Any deviation from a procedure — no matter how minor — must be documented in the corresponding `notes.md` of the experiment folder.
- Procedures are living documents. If a step is found to be incorrect or suboptimal, update the procedure and note the change with a date.
- The `Last Updated` and `Author` fields at the top of each procedure indicate the most recent revision. Check these before starting if any hardware changes have been made recently.

---

## Relationship to Experiments

When `end_protocol()` runs after a session, it asks for the **procedure number** used (e.g. `P2`). This is recorded in the experiment's `notes.md` for traceability. It is important to enter the correct procedure number so that the data can be correctly contextualized during analysis and write-up.