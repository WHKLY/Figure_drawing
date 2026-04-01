# Config Guide

This project is now centered on fast experiment sanity checks rather than full post-processing.

The main config file is:

- `plot_rules.json`

The script reads that file to decide:

- which column should be used as the time axis
- which columns should be skipped as state-like fields
- which columns should always be plotted or skipped
- which grouped quick-check figures should be generated
- how column names should be displayed on figures
- how units should be converted for plotting
- which thresholds should be used for the quick report

## Run After Editing Config

After changing `plot_rules.json`, run:

```powershell
python .\generate_figures.py
```

Then inspect:

- `quick_check/`
- `_quick_report.txt`
- `_plot_summary.txt`
- `_schema_report.json`

## 1. Time Axis Configuration

Config section:

```json
"time_axis": {
  "candidates": [
    {
      "column": "ElapsedTime_S",
      "kind": "elapsed",
      "unit": "s",
      "label": "Elapsed Time (s)"
    }
  ]
}
```

Fields:

- `column`: CSV column name
- `kind`:
  - `elapsed`: already a relative time axis
  - `timestamp`: absolute timestamp that should be shifted to start at zero
  - `datetime`: datetime string column
- `unit`:
  - `s`, `ms`, `us`, `ns`
- `label`: x-axis label

Rule:

- the script checks candidates from top to bottom
- the first existing column is used

## 2. Force Plot and Force Skip

Config section:

```json
"force_plot_columns": [],
"force_skip_columns": []
```

Use:

- `force_plot_columns`: always plot this column if numeric
- `force_skip_columns`: always skip this column

Example:

```json
"force_plot_columns": ["ModeCode"],
"force_skip_columns": ["BatteryScale"]
```

## 3. State-Like Columns

Config section:

```json
"state_keywords": [
  "status",
  "health",
  "present",
  "screenon",
  "enabled",
  "readok",
  "setok",
  "note",
  "marker"
]
```

Rule:

- if a column name contains these keywords after tokenization, it is treated as a state-like field and skipped from full numeric plotting

This helps avoid producing low-value plots for status flags.

## 4. Low-Cardinality Integer Columns

Config section:

```json
"enum_keywords": [
  "status",
  "type",
  "health",
  "mode",
  "state",
  "stage",
  "level",
  "code",
  "flag",
  "marker"
],
"skip_low_cardinality_integer": true,
"low_cardinality_unique_threshold": 8
```

Rule:

A numeric integer-like column is skipped if:

- it has only a small number of unique values
- and its name looks like an enum/status/code field

## 5. Display Names

Config section:

```json
"display_names": {
  "Current_uA": "Battery Current",
  "BatteryTemp_C": "Battery Temperature"
}
```

Use this to improve figure labels without changing the CSV schema.

## 6. Unit Transforms

Config section:

```json
"unit_transforms": {
  "Current_uA": {
    "scale": 0.001,
    "unit": "mA"
  }
}
```

Supported fields:

- `scale`
- `offset`
- `unit`
- optional `label`

Examples in the default config include:

- `Current_uA` -> `mA`
- `CPU0_Freq_kHz` -> `MHz`
- `Rx_Rate_Bps` -> `KB/s`
- `NetTask_TotalDownloadBytes` -> `MB`
- `NetTask_DownloadBytesDelta` -> `KB/sample`

## 7. Quick-Check Groups

Config section:

```json
"quick_check": {
  "groups": [
    {
      "name": "battery_core",
      "title": "Battery Core Quick Check",
      "columns": [
        "BatteryPct_Float",
        "Current_uA",
        "BatteryTemp_C",
        "Voltage_mV"
      ]
    }
  ]
}
```

This controls the main grouped figures generated under `quick_check/`.

Recommended use:

- keep only a few high-value figures here
- treat this as the first thing you inspect after each experiment

## 8. Comparison Columns

Config section:

```json
"comparison_columns": [
  "Current_uA",
  "BatteryTemp_C",
  "Rx_Rate_Bps",
  "NetTask_TotalDownloadBytes",
  "NetTask_DownloadBytesDelta"
]
```

These are used when the script compares the two most recently modified CSV files in `input/`.

## 9. Quick Report Thresholds

Config section:

```json
"report_rules": {
  "min_rows": 20,
  "brightness_tolerance": 15,
  "download_delta_nonzero_ratio_warning": 0.05,
  "rx_rate_nonzero_ratio_warning": 0.05
}
```

These thresholds drive `_quick_report.txt`.

Examples:

- if row count is too small, the report flags the run
- if download delta is zero for too many samples, the report warns that download activity may not be behaving as expected
- if brightness often differs from target, the report warns you

## 10. Recommended Update Workflow

When new CSV schema changes appear:

1. Put the new CSV into `input/`
2. Run the script once without changing code
3. Read `_schema_report.json`
4. Adjust `plot_rules.json`
5. Run again
6. Only change `generate_figures.py` if config alone is not enough

That keeps the tool easier to maintain over time.
