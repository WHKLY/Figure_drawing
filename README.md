# Figure Drawing

Figure Drawing is a quick inspection tool for experiment CSV files.

Its main goal is not final publication-quality analysis. Instead, it is designed to help you answer one fast question during experiments:

- Does this run roughly behave as expected?

## What It Does

When you place one or more CSV files into `input/` and run the script, it will:

- generate a small set of high-value quick-check figures
- generate a `_quick_report.txt` file with basic sanity checks
- keep full per-column plots as a secondary output
- optionally generate lightweight comparison plots for the two most recent CSV files

## Input

The script looks for:

- `input/*.csv`
- optional matching `*.summary.txt`

It also reads `# key=value` metadata from the top of each CSV file.

## Main Outputs

For each CSV file, the script creates:

- `quick_check/`
  - a few grouped figures for rapid inspection
- `full_columns/`
  - one plot per plottable numeric column
- `_quick_report.txt`
  - quick sanity-check report
- `_metadata_report.txt`
  - CSV metadata and summary content
- `_plot_summary.txt`
  - overall plotting summary
- `_schema_report.json`
  - per-column classification details

## Quick-Check Figures

The default quick-check workflow generates these grouped figures:

- `battery_core`
  - battery percentage
  - battery current
  - battery temperature
  - battery voltage
- `network_overview`
  - RX rate
  - TX rate
  - task download delta
  - task download total
- `device_state`
  - brightness
  - target brightness
  - CPU frequency

These are intended to let you quickly see whether battery, network, and control conditions look reasonable.

## Quick Report

The `_quick_report.txt` file automatically checks things such as:

- row count
- time axis monotonicity
- battery current variation
- temperature variation
- final download byte total
- nonzero ratio of download delta
- nonzero ratio of RX rate
- brightness mismatch ratio

It ends with an overall status like:

- `looks_ok`
- `review_needed`

## Lightweight Comparison Mode

If there are at least two CSV files in `input/`, the script also compares the two most recently modified CSV files and writes comparison plots into:

- `output_figure/_comparisons/`

This is useful for quick checks such as:

- `normal` vs `weak`
- two repeated runs of the same experiment

## Environment

### Option 1: conda from `environment.yml`

```powershell
conda env create -f environment.yml
conda activate figure-drawing
```

### Option 2: create env manually and install requirements

```powershell
conda create -n figure-drawing python=3.11 -y
conda activate figure-drawing
pip install -r requirements.txt
```

## Run

```powershell
python .\generate_figures.py
```

## Typical Workflow

1. Copy the latest experiment CSV into `input/`
2. Copy the matching summary file if available
3. Run the script
4. Open `quick_check/` first
5. Read `_quick_report.txt`
6. Only inspect `full_columns/` if something looks wrong or needs more detail

## Configuration

Main config file:

- `plot_rules.json`

See also:

- `CONFIG_GUIDE.md`

## Notes

- The tool is intentionally optimized for fast experiment sanity checks.
- Full-column plotting is kept as a backup path, not the primary output.
- If a CSV schema changes later, update `plot_rules.json` before changing the script.
