from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent
INPUT_DIR = ROOT_DIR / "input"
OUTPUT_ROOT = ROOT_DIR / "output_figure"
CONFIG_PATH = ROOT_DIR / "plot_rules.json"


def find_csv_files(input_dir: Path) -> list[Path]:
    return sorted(input_dir.glob("*.csv"))


def load_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_metadata(csv_path: Path) -> dict[str, str]:
    metadata: dict[str, str] = {}
    with csv_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            if not raw_line.startswith("#"):
                break
            line = raw_line[1:].strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            metadata[key.strip()] = value.strip()
    return metadata


def load_summary(summary_path: Path | None) -> dict[str, str]:
    if summary_path is None or not summary_path.exists():
        return {}

    summary: dict[str, str] = {}
    with summary_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            summary[key.strip()] = value.strip()
    return summary


def load_csv(csv_path: Path) -> pd.DataFrame:
    return pd.read_csv(csv_path, comment="#")


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name).strip()
    return cleaned or "unnamed"


def split_column_tokens(column_name: str) -> list[str]:
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", column_name)
    return [token for token in re.split(r"[^A-Za-z0-9]+", normalized.lower()) if token]


def normalize_name_list(values: list[str]) -> set[str]:
    return {value.lower() for value in values}


def get_time_column_names(config: dict[str, Any]) -> set[str]:
    return {
        candidate["column"].lower()
        for candidate in config["time_axis"]["candidates"]
    }


def convert_time_series_to_seconds(series: pd.Series, kind: str, unit: str) -> pd.Series:
    if kind == "datetime":
        time_values = pd.to_datetime(series, errors="coerce")
        baseline = time_values.dropna().iloc[0]
        return (time_values - baseline).dt.total_seconds()

    numeric = pd.to_numeric(series, errors="coerce")
    unit_scale = {
        "s": 1.0,
        "ms": 1000.0,
        "us": 1_000_000.0,
        "ns": 1_000_000_000.0,
    }
    scale = unit_scale.get(unit, 1.0)

    if kind == "elapsed":
        return numeric / scale

    if kind == "timestamp":
        baseline = numeric.dropna().iloc[0]
        return (numeric - baseline) / scale

    raise ValueError(f"Unsupported time kind: {kind}")


def resolve_time_axis(df: pd.DataFrame, config: dict[str, Any]) -> tuple[pd.Series, str, str]:
    candidates = config["time_axis"]["candidates"]

    for candidate in candidates:
        column_name = candidate["column"]
        if column_name not in df.columns:
            continue

        time_values = convert_time_series_to_seconds(
            series=df[column_name],
            kind=candidate["kind"],
            unit=candidate.get("unit", "s"),
        )
        return time_values, candidate.get("label", "Elapsed Time (s)"), column_name

    configured_columns = ", ".join(candidate["column"] for candidate in candidates)
    raise ValueError(f"No supported time column found. Configured candidates: {configured_columns}")


def is_truthy_text_series(series: pd.Series) -> bool:
    non_null = series.dropna()
    if non_null.empty:
        return False

    lowered = {str(value).strip().lower() for value in non_null}
    return lowered.issubset({"true", "false"})


def is_integer_like(series: pd.Series) -> bool:
    non_null = series.dropna()
    if non_null.empty:
        return False

    return ((non_null - non_null.round()).abs() < 1e-9).all()


def classify_column(
    column_name: str,
    series: pd.Series,
    config: dict[str, Any],
) -> dict[str, Any]:
    rules = config["column_rules"]
    tokens = split_column_tokens(column_name)
    normalized_name = column_name.lower()
    time_column_names = get_time_column_names(config)
    force_plot_columns = normalize_name_list(rules.get("force_plot_columns", []))
    force_skip_columns = normalize_name_list(rules.get("force_skip_columns", []))
    state_keywords = {keyword.lower() for keyword in rules.get("state_keywords", [])}
    enum_keywords = {keyword.lower() for keyword in rules.get("enum_keywords", [])}
    binary_values = set(rules.get("binary_values", [0, 1]))

    numeric = pd.to_numeric(series, errors="coerce")
    non_null_numeric = numeric.dropna()
    non_null_original = series.dropna()
    unique_count = int(non_null_numeric.nunique()) if not non_null_numeric.empty else 0
    integer_like = is_integer_like(non_null_numeric)

    result = {
        "column": column_name,
        "should_plot": False,
        "reason": "",
        "detected_type": "",
        "non_null_count": int(non_null_original.shape[0]),
        "numeric_non_null_count": int(non_null_numeric.shape[0]),
        "unique_numeric_count": unique_count,
    }

    if normalized_name in time_column_names:
        result["reason"] = "time_axis_column"
        result["detected_type"] = "time"
        return result

    if normalized_name in force_skip_columns:
        result["reason"] = "force_skip"
        result["detected_type"] = "forced_skip"
        return result

    if non_null_original.empty:
        result["reason"] = "empty_column"
        result["detected_type"] = "empty"
        return result

    if normalized_name in force_plot_columns:
        if non_null_numeric.empty:
            result["reason"] = "force_plot_but_non_numeric"
            result["detected_type"] = "non_numeric"
            return result

        result["should_plot"] = True
        result["reason"] = "force_plot"
        result["detected_type"] = "forced_numeric"
        return result

    if any(keyword in tokens for keyword in state_keywords):
        result["reason"] = "state_keyword"
        result["detected_type"] = "state"
        return result

    if series.dtype == bool or (rules.get("skip_boolean_text", True) and is_truthy_text_series(series)):
        result["reason"] = "boolean_column"
        result["detected_type"] = "boolean"
        return result

    if non_null_numeric.empty:
        result["reason"] = "non_numeric_column"
        result["detected_type"] = "text"
        return result

    unique_values = set(non_null_numeric.unique().tolist())
    if rules.get("skip_binary_numeric", True) and unique_values.issubset(binary_values):
        result["reason"] = "binary_numeric_column"
        result["detected_type"] = "binary"
        return result

    if rules.get("skip_constant", True) and unique_count <= 1:
        result["reason"] = "constant_numeric_column"
        result["detected_type"] = "constant"
        return result

    if (
        rules.get("skip_low_cardinality_integer", True)
        and integer_like
        and unique_count <= int(rules.get("low_cardinality_unique_threshold", 8))
        and any(keyword in tokens for keyword in enum_keywords)
    ):
        result["reason"] = "low_cardinality_integer_enum"
        result["detected_type"] = "enum"
        return result

    result["should_plot"] = True
    result["reason"] = "numeric_series"
    result["detected_type"] = "numeric"
    return result


def get_display_name(column_name: str, config: dict[str, Any]) -> str:
    return config.get("display_names", {}).get(column_name, column_name)


def transform_numeric_series(column_name: str, series: pd.Series, config: dict[str, Any]) -> tuple[pd.Series, str]:
    numeric = pd.to_numeric(series, errors="coerce")
    transform = config.get("unit_transforms", {}).get(column_name, {})
    scale = float(transform.get("scale", 1.0))
    offset = float(transform.get("offset", 0.0))
    unit = transform.get("unit", "").strip()

    transformed = numeric * scale + offset
    label = transform.get("label") or get_display_name(column_name, config)
    if unit:
        label = f"{label} ({unit})"
    return transformed, label


def build_run_title(csv_path: Path, metadata: dict[str, str]) -> str:
    title_parts = [csv_path.stem]
    if metadata.get("experiment_note"):
        title_parts.append(metadata["experiment_note"])
    if metadata.get("network_scenario"):
        title_parts.append(metadata["network_scenario"])
    if metadata.get("high_power_enabled") == "true":
        title_parts.append("cpu_high_power")
    return " | ".join(title_parts)


def plot_column(
    output_dir: Path,
    time_values: pd.Series,
    time_label: str,
    column_name: str,
    series: pd.Series,
    config: dict[str, Any],
) -> bool:
    y_values, y_label = transform_numeric_series(column_name, series, config)
    valid_mask = time_values.notna() & y_values.notna()

    if not valid_mask.any():
        return False

    plot_style = config["plot_style"]
    figsize = plot_style.get("figsize", [10, 5])

    plt.figure(figsize=(figsize[0], figsize[1]), dpi=plot_style.get("dpi", 150))
    plt.plot(time_values[valid_mask], y_values[valid_mask], linewidth=plot_style.get("linewidth", 1.5))
    plt.xlabel(time_label)
    plt.ylabel(y_label)
    plt.title(f"{get_display_name(column_name, config)} vs Time")

    if plot_style.get("grid", True):
        plt.grid(True, linestyle="--", linewidth=0.5, alpha=0.6)

    plt.tight_layout()
    output_path = output_dir / f"{sanitize_filename(column_name)}.png"
    plt.savefig(output_path)
    plt.close()
    return True


def plot_quick_check_groups(
    output_dir: Path,
    csv_path: Path,
    metadata: dict[str, str],
    df: pd.DataFrame,
    time_values: pd.Series,
    time_label: str,
    config: dict[str, Any],
) -> list[str]:
    quick_dir = output_dir / "quick_check"
    quick_dir.mkdir(parents=True, exist_ok=True)

    generated_files: list[str] = []
    plot_style = config["plot_style"]
    groups = config.get("quick_check", {}).get("groups", [])
    run_title = build_run_title(csv_path, metadata)

    for group in groups:
        available_columns = [column for column in group.get("columns", []) if column in df.columns]
        if not available_columns:
            continue

        figure_height = max(3.0 * len(available_columns), 4.0)
        fig, axes = plt.subplots(
            len(available_columns),
            1,
            figsize=(plot_style.get("figsize", [10, 5])[0], figure_height),
            dpi=plot_style.get("dpi", 150),
            sharex=True,
        )
        if len(available_columns) == 1:
            axes = [axes]

        for axis, column_name in zip(axes, available_columns):
            y_values, y_label = transform_numeric_series(column_name, df[column_name], config)
            valid_mask = time_values.notna() & y_values.notna()
            axis.plot(
                time_values[valid_mask],
                y_values[valid_mask],
                linewidth=plot_style.get("linewidth", 1.5),
            )
            axis.set_ylabel(y_label)
            axis.set_title(get_display_name(column_name, config), fontsize=10)
            if plot_style.get("grid", True):
                axis.grid(True, linestyle="--", linewidth=0.5, alpha=0.6)

        axes[-1].set_xlabel(time_label)
        fig.suptitle(f"{group.get('title', group.get('name', 'Quick Check'))}\n{run_title}", fontsize=12)
        fig.tight_layout(rect=[0, 0, 1, 0.96])

        output_path = quick_dir / f"{sanitize_filename(group.get('name', 'quick_check'))}.png"
        fig.savefig(output_path)
        plt.close(fig)
        generated_files.append(str(output_path.relative_to(output_dir)))

    return generated_files


def last_valid_numeric(series: pd.Series) -> float | None:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return None
    return float(numeric.iloc[-1])


def nonzero_ratio(series: pd.Series) -> float | None:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return None
    return float((numeric != 0).mean())


def compute_range(series: pd.Series) -> float | None:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return None
    return float(numeric.max() - numeric.min())


def build_quick_report(
    output_dir: Path,
    csv_path: Path,
    metadata: dict[str, str],
    summary: dict[str, str],
    df: pd.DataFrame,
    time_values: pd.Series,
    config: dict[str, Any],
) -> None:
    rules = config.get("quick_check", {}).get("report_rules", {})
    min_rows = int(rules.get("min_rows", 20))
    brightness_tolerance = float(rules.get("brightness_tolerance", 15))
    download_ratio_warn = float(rules.get("download_delta_nonzero_ratio_warning", 0.05))
    rx_ratio_warn = float(rules.get("rx_rate_nonzero_ratio_warning", 0.05))

    issues: list[str] = []
    row_count = int(df.shape[0])
    time_non_null = time_values.dropna()
    duration_seconds = float(time_non_null.iloc[-1]) if not time_non_null.empty else 0.0
    monotonic = bool(time_non_null.diff().fillna(0).ge(0).all())

    if row_count < min_rows:
        issues.append(f"row count is low ({row_count} < {min_rows})")
    if not monotonic:
        issues.append("time axis is not monotonic")

    current_range = compute_range(df["Current_uA"]) if "Current_uA" in df.columns else None
    if current_range is not None and current_range < 5_000:
        issues.append("battery current variation is unexpectedly small")

    temp_range = compute_range(df["BatteryTemp_C"]) if "BatteryTemp_C" in df.columns else None

    target_brightness = metadata.get("target_brightness")
    brightness_mismatch_ratio: float | None = None
    if target_brightness and "Brightness" in df.columns:
        brightness = pd.to_numeric(df["Brightness"], errors="coerce")
        mismatch = (brightness - float(target_brightness)).abs() > brightness_tolerance
        valid = mismatch.dropna()
        if not valid.empty:
            brightness_mismatch_ratio = float(valid.mean())
            if brightness_mismatch_ratio > 0.2:
                issues.append("brightness often differs from target")

    network_enabled = metadata.get("network_load_enabled") == "true"
    final_download_total = (
        last_valid_numeric(df["NetTask_TotalDownloadBytes"])
        if "NetTask_TotalDownloadBytes" in df.columns
        else None
    )
    final_upload_total = (
        last_valid_numeric(df["NetTask_TotalUploadBytes"])
        if "NetTask_TotalUploadBytes" in df.columns
        else None
    )
    download_delta_ratio = (
        nonzero_ratio(df["NetTask_DownloadBytesDelta"])
        if "NetTask_DownloadBytesDelta" in df.columns
        else None
    )
    rx_rate_ratio = (
        nonzero_ratio(df["Rx_Rate_Bps"])
        if "Rx_Rate_Bps" in df.columns
        else None
    )

    if network_enabled and metadata.get("network_scenario") == "download_loop":
        if not final_download_total or final_download_total <= 0:
            issues.append("download task bytes stayed at zero")
        if download_delta_ratio is not None and download_delta_ratio < download_ratio_warn:
            issues.append("download byte delta is zero for too many samples")
        if rx_rate_ratio is not None and rx_rate_ratio < rx_ratio_warn:
            issues.append("RX rate is zero for too many samples")

    overall_status = "looks_ok" if not issues else "review_needed"

    lines = [
        f"source_file={csv_path.name}",
        f"overall_status={overall_status}",
        f"row_count={row_count}",
        f"duration_seconds={duration_seconds:.2f}",
        f"time_axis_monotonic={'yes' if monotonic else 'no'}",
        f"experiment_note={metadata.get('experiment_note', '')}",
        f"high_power_enabled={metadata.get('high_power_enabled', '')}",
        f"network_load_enabled={metadata.get('network_load_enabled', '')}",
        f"network_scenario={metadata.get('network_scenario', '')}",
        f"network_connection_mode={metadata.get('network_connection_mode', '')}",
        f"battery_current_range_uA={'' if current_range is None else f'{current_range:.0f}'}",
        f"battery_temp_range_C={'' if temp_range is None else f'{temp_range:.2f}'}",
        f"final_total_download_bytes={'' if final_download_total is None else f'{final_download_total:.0f}'}",
        f"final_total_upload_bytes={'' if final_upload_total is None else f'{final_upload_total:.0f}'}",
        f"download_delta_nonzero_ratio={'' if download_delta_ratio is None else f'{download_delta_ratio:.3f}'}",
        f"rx_rate_nonzero_ratio={'' if rx_rate_ratio is None else f'{rx_rate_ratio:.3f}'}",
        f"brightness_mismatch_ratio={'' if brightness_mismatch_ratio is None else f'{brightness_mismatch_ratio:.3f}'}",
    ]

    if summary:
        lines.append("")
        lines.append("[summary_file]")
        for key in sorted(summary):
            lines.append(f"{key}={summary[key]}")

    lines.append("")
    lines.append("[issues]")
    if issues:
        lines.extend(f"- {issue}" for issue in issues)
    else:
        lines.append("- no obvious issue detected")

    (output_dir / "_quick_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_metadata_report(
    output_dir: Path,
    metadata: dict[str, str],
    summary: dict[str, str],
) -> None:
    lines = ["[csv_metadata]"]
    for key in sorted(metadata):
        lines.append(f"{key}={metadata[key]}")

    if summary:
        lines.append("")
        lines.append("[summary_file]")
        for key in sorted(summary):
            lines.append(f"{key}={summary[key]}")

    (output_dir / "_metadata_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_comparison_pair(
    comparison_root: Path,
    first_csv: Path,
    second_csv: Path,
    config: dict[str, Any],
) -> None:
    first_df = load_csv(first_csv)
    second_df = load_csv(second_csv)
    first_time, time_label, _ = resolve_time_axis(first_df, config)
    second_time, _, _ = resolve_time_axis(second_df, config)

    pair_name = f"{sanitize_filename(first_csv.stem)}_vs_{sanitize_filename(second_csv.stem)}"
    pair_dir = comparison_root / pair_name
    pair_dir.mkdir(parents=True, exist_ok=True)

    generated: list[str] = []
    for column_name in config.get("quick_check", {}).get("comparison_columns", []):
        if column_name not in first_df.columns or column_name not in second_df.columns:
            continue

        first_series, y_label = transform_numeric_series(column_name, first_df[column_name], config)
        second_series, _ = transform_numeric_series(column_name, second_df[column_name], config)

        first_mask = first_time.notna() & first_series.notna()
        second_mask = second_time.notna() & second_series.notna()
        if not first_mask.any() or not second_mask.any():
            continue

        plt.figure(figsize=(10, 5), dpi=config["plot_style"].get("dpi", 150))
        plt.plot(first_time[first_mask], first_series[first_mask], label=first_csv.stem, linewidth=1.5)
        plt.plot(second_time[second_mask], second_series[second_mask], label=second_csv.stem, linewidth=1.5)
        plt.xlabel(time_label)
        plt.ylabel(y_label)
        plt.title(f"{get_display_name(column_name, config)} Comparison")
        if config["plot_style"].get("grid", True):
            plt.grid(True, linestyle="--", linewidth=0.5, alpha=0.6)
        plt.legend()
        plt.tight_layout()

        output_path = pair_dir / f"{sanitize_filename(column_name)}_comparison.png"
        plt.savefig(output_path)
        plt.close()
        generated.append(output_path.name)

    summary_lines = [
        f"first_file={first_csv.name}",
        f"second_file={second_csv.name}",
        f"generated_comparison_plots={len(generated)}",
        "plots=" + ", ".join(generated),
    ]
    (pair_dir / "_comparison_summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")


def process_csv(csv_path: Path, config: dict[str, Any]) -> None:
    metadata = load_metadata(csv_path)
    summary_path = csv_path.with_suffix(".summary.txt")
    summary = load_summary(summary_path if summary_path.exists() else None)
    df = load_csv(csv_path)
    time_values, time_label, time_column_name = resolve_time_axis(df, config)

    output_dir = OUTPUT_ROOT / csv_path.stem
    output_dir.mkdir(parents=True, exist_ok=True)
    full_columns_dir = output_dir / "full_columns"
    full_columns_dir.mkdir(parents=True, exist_ok=True)

    quick_check_files = plot_quick_check_groups(
        output_dir=output_dir,
        csv_path=csv_path,
        metadata=metadata,
        df=df,
        time_values=time_values,
        time_label=time_label,
        config=config,
    )

    plotted_columns: list[str] = []
    skipped_columns: list[str] = []
    schema_report: list[dict[str, Any]] = []

    for column_name in df.columns:
        series = df[column_name]
        classification = classify_column(column_name, series, config)

        if not classification["should_plot"]:
            skipped_columns.append(column_name)
            schema_report.append(classification)
            continue

        plotted = plot_column(full_columns_dir, time_values, time_label, column_name, series, config)
        if plotted:
            plotted_columns.append(column_name)
            classification["reason"] = "plotted"
        else:
            skipped_columns.append(column_name)
            classification["should_plot"] = False
            classification["reason"] = "no_valid_numeric_points"

        schema_report.append(classification)

    build_quick_report(output_dir, csv_path, metadata, summary, df, time_values, config)
    write_metadata_report(output_dir, metadata, summary)

    summary_lines = [
        f"source_file={csv_path.name}",
        f"output_dir={output_dir.name}",
        f"time_column={time_column_name}",
        f"quick_check_plot_count={len(quick_check_files)}",
        "quick_check_plots=" + ", ".join(quick_check_files),
        f"full_plot_count={len(plotted_columns)}",
        "full_plotted_columns=" + ", ".join(plotted_columns),
        f"skipped_count={len(skipped_columns)}",
        "skipped_columns=" + ", ".join(skipped_columns),
        f"config_file={CONFIG_PATH.name}",
    ]
    (output_dir / "_plot_summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    (output_dir / "_schema_report.json").write_text(
        json.dumps(schema_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        f"[OK] {csv_path.name} -> {output_dir} "
        f"({len(quick_check_files)} quick-check plots, {len(plotted_columns)} full plots)"
    )


def main() -> None:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Config file not found: {CONFIG_PATH}")

    config = load_config(CONFIG_PATH)
    csv_files = find_csv_files(INPUT_DIR)

    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {INPUT_DIR}")

    for csv_path in csv_files:
        process_csv(csv_path, config)

    if len(csv_files) >= 2:
        comparison_root = OUTPUT_ROOT / "_comparisons"
        comparison_root.mkdir(parents=True, exist_ok=True)
        recent_files = sorted(csv_files, key=lambda path: path.stat().st_mtime)[-2:]
        plot_comparison_pair(comparison_root, recent_files[0], recent_files[1], config)
        print(f"[OK] comparison generated for {recent_files[0].name} and {recent_files[1].name}")


if __name__ == "__main__":
    main()
