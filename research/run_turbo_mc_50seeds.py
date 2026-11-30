"""Run the 50-seed Monte-Carlo comparison with five families + Turbo.

From the repository root: python -m research.run_turbo_mc_50seeds
Optional: --size 32_16 --channel awgn --seeds 2 --messages 100
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
from dataclasses import replace
from pathlib import Path

from research.config import CodeResearchConfig, _load_preset
from research.plot_results import build_plots
from research.runner import run_research, write_summary_csv
from research.turbo_experiment_utils import append_turbo_iterative_rows

SIZES = ("16_8", "32_16", "64_32")
CHANNELS = ("awgn", "rayleigh", "sinusoidal", "rayleigh_awgn")
SUFFIX = {"awgn": "", "rayleigh": "_RAYLEIGH", "sinusoidal": "_SINUSOIDAL", "rayleigh_awgn": "_RAYLEIGH_AWGN"}
METRICS = (
    "ber", "frame_error_rate", "failure_rate", "miscorrection_rate",
    "conditional_miscorrection_rate", "ambiguous_rate", "avg_time_ms",
)


def make_config(size: str, channel: str, seed: int, messages: int, result_dir: Path):
    preset = _load_preset(f"FIVE_FAMILIES_1K_FULL_DECODERS_{size}{SUFFIX[channel]}")
    n, k = preset.codes[0].n, preset.codes[0].k
    ref = preset.codes[0]
    turbo = CodeResearchConfig(
        name=f"turbo_{n}_{k}", n=n, k=k, family="turbo",
        syndrome_max_error_weight=ref.syndrome_max_error_weight,
        chase_inner_decoder_max_error_weight=ref.chase_inner_decoder_max_error_weight,
        chase_unreliable_positions_count=ref.chase_unreliable_positions_count,
    )
    # Use matched message and noise seeds across sizes/families/channels.
    return replace(
        preset, message_count=messages, message_seed=seed,
        noise_seed=10_000 + seed, codes=(*preset.codes, turbo),
        results_dir=str(result_dir),
    )


def summarize(values: list[float]) -> tuple[float, float, float, float]:
    mean = statistics.fmean(values)
    std = statistics.stdev(values) if len(values) > 1 else 0.0
    # Normal 95% interval; per-seed estimates are the Monte-Carlo samples.
    half = 1.96 * std / math.sqrt(len(values)) if len(values) > 1 else 0.0
    return mean, std, max(0.0, mean - half), mean + half


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=(*SIZES, "all"), default="all")
    parser.add_argument("--channel", choices=(*CHANNELS, "all"), default="all")
    parser.add_argument("--seeds", type=int, default=50)
    parser.add_argument("--messages", type=int, default=1_000)
    args = parser.parse_args()
    if args.seeds < 1 or args.messages < 1:
        parser.error("--seeds and --messages must be positive")
    root = Path("research_results/turbo_augmented_mc_50seeds")
    root.mkdir(parents=True, exist_ok=True)
    sizes = SIZES if args.size == "all" else (args.size,)
    channels = CHANNELS if args.channel == "all" else (args.channel,)

    for size in sizes:
        for channel in channels:
            print(f"\n=== Monte Carlo: size={size}, channel={channel}, seeds={args.seeds}, words/seed={args.messages} ===", flush=True)
            samples: dict[tuple[str, str, float], dict[str, list[float]]] = {}
            per_seed_rows: list[dict] = []
            for seed in range(args.seeds):
                seed_dir = root / size / channel / f"seed_{seed:02d}"
                config = make_config(size, channel, seed, args.messages, seed_dir)
                rows = run_research(config)
                rows = append_turbo_iterative_rows(config, rows)
                write_summary_csv(rows, str(seed_dir / "summary.csv"))
                for row in rows:
                    if row.get("skipped"):
                        continue
                    key = (row["code_name"], row["decoder"], float(row["ebn0_db"]))
                    bucket = samples.setdefault(key, {metric: [] for metric in METRICS})
                    for metric in METRICS:
                        value = row.get(metric)
                        if value not in (None, ""):
                            bucket[metric].append(float(value))
                    per_seed_rows.append({"seed": seed, **row})
                print(f"  seed {seed + 1}/{args.seeds} complete", flush=True)

            out_dir = root / size / channel
            out_dir.mkdir(parents=True, exist_ok=True)
            per_seed_path = out_dir / "per_seed.csv"
            if per_seed_rows:
                with per_seed_path.open("w", newline="", encoding="utf-8") as fh:
                    writer = csv.DictWriter(fh, fieldnames=list(per_seed_rows[0]))
                    writer.writeheader()
                    writer.writerows(per_seed_rows)

            aggregate_rows = []
            for (code, decoder, ebn0), metrics in sorted(samples.items()):
                for metric, values in metrics.items():
                    if not values:
                        continue
                    mean, std, low, high = summarize(values)
                    aggregate_rows.append({
                        "code_name": code, "decoder": decoder, "ebn0_db": ebn0,
                        "metric": metric, "mean": mean, "std": std,
                        "ci_low": low, "ci_high": high,
                        "seeds": len(values), "messages_per_seed": args.messages,
                    })
            aggregate_path = out_dir / "monte_carlo_summary.csv"
            with aggregate_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(aggregate_rows[0]))
                writer.writeheader()
                writer.writerows(aggregate_rows)

            # Canonical mean summary for the project's plotting helper.
            canonical = []
            n = int(size.split("_")[0])
            for (code, decoder, ebn0), metrics in sorted(samples.items()):
                if not metrics["ber"]:
                    continue
                canonical.append({
                    "code_name": code, "decoder": decoder, "ebn0_db": ebn0,
                    "ber": statistics.fmean(metrics["ber"]),
                    "frame_error_rate": statistics.fmean(metrics["frame_error_rate"]),
                    "failure_rate": statistics.fmean(metrics["failure_rate"]),
                    "avg_time_ms": statistics.fmean(metrics["avg_time_ms"]),
                    "message_count": args.messages,
                    "total_bits": args.messages * n,
                })
            canonical_path = out_dir / "summary.csv"
            with canonical_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(canonical[0]))
                writer.writeheader()
                writer.writerows(canonical)
            build_plots(canonical_path)
            print(f"  Aggregated CSV: {aggregate_path}", flush=True)
            print(f"  Per-seed CSV: {per_seed_path}", flush=True)


if __name__ == "__main__":
    main()
