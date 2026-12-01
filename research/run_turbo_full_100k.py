"""Run the fixed-seed 100K comparison with the five existing families + Turbo.

From the repository root: python -m research.run_turbo_full_100k
Optional: --size 32_16 --channel awgn
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from research.config import CodeResearchConfig, _load_preset
from research.plot_results import build_plots
from research.runner import run_research, write_summary_csv
from research.turbo_experiment_utils import append_turbo_iterative_rows

SIZES = ("16_8", "32_16", "64_32")
CHANNELS = ("awgn", "rayleigh", "sinusoidal", "rayleigh_awgn")
SUFFIX = {"awgn": "", "rayleigh": "_RAYLEIGH", "sinusoidal": "_SINUSOIDAL", "rayleigh_awgn": "_RAYLEIGH_AWGN"}


def make_config(size: str, channel: str, messages: int):
    preset = _load_preset(f"FIVE_FAMILIES_20K_FULL_DECODERS_{size}{SUFFIX[channel]}")
    n, k = preset.codes[0].n, preset.codes[0].k
    ref = preset.codes[0]
    turbo = CodeResearchConfig(
        name=f"turbo_{n}_{k}", n=n, k=k, family="turbo",
        syndrome_max_error_weight=ref.syndrome_max_error_weight,
        chase_inner_decoder_max_error_weight=ref.chase_inner_decoder_max_error_weight,
        chase_unreliable_positions_count=ref.chase_unreliable_positions_count,
    )
    return replace(
        preset,
        message_count=messages,
        codes=(*preset.codes, turbo),
        results_dir=f"research_results/turbo_augmented_full_100k/{size}/{channel}",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=(*SIZES, "all"), default="all")
    parser.add_argument("--channel", choices=(*CHANNELS, "all"), default="all")
    parser.add_argument("--messages", type=int, default=100_000)
    args = parser.parse_args()
    if args.messages <= 0:
        parser.error("--messages must be positive")
    sizes = SIZES if args.size == "all" else (args.size,)
    channels = CHANNELS if args.channel == "all" else (args.channel,)
    for size in sizes:
        for channel in channels:
            config = make_config(size, channel, args.messages)
            print(f"\n=== fixed-seed: size={size}, channel={channel}, words={args.messages} ===", flush=True)
            rows = run_research(config)
            rows = append_turbo_iterative_rows(config, rows)
            summary = Path(config.results_dir) / "summary.csv"
            write_summary_csv(rows, str(summary))
            build_plots(summary)
            print(f"Results: {summary}", flush=True)


if __name__ == "__main__":
    main()
