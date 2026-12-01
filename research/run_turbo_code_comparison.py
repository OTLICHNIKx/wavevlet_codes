import argparse
from dataclasses import replace
from pathlib import Path

from research.config import (
    CodeResearchConfig,
    DecoderResearchConfig,
    _load_preset,
)
from research.plot_results import build_plots
from research.runner import run_research


def run_one(size, message_count):
    n, k = (16, 8) if size == "16_8" else (32, 16)
    base = _load_preset(f"FIVE_FAMILIES_20K_{size}")

    codes = list(base.codes)

    # Для (32,16) задаём одинаковые настройки Chase всем кодам.
    if size == "32_16":
        codes = [
            replace(
                code,
                chase_inner_decoder_max_error_weight=3,
                chase_unreliable_positions_count=4,
            )
            for code in codes
        ]

    codes.append(
        CodeResearchConfig(
            name=f"turbo_{n}_{k}",
            n=n,
            k=k,
            family="turbo",
            chase_inner_decoder_max_error_weight=3,
            chase_unreliable_positions_count=4,
        )
    )

    is_short = size == "16_8"
    decoders = DecoderResearchConfig(
        run_syndrome=False,
        run_hard_mld=False,
        run_soft_mld=is_short,
        run_chase=not is_short,
        chase_inner_decoder_max_error_weight=3,
        chase_unreliable_positions_count=4,
    )

    config = replace(
        base,
        message_count=message_count,
        codes=tuple(codes),
        decoders=decoders,
        results_dir=f"research_results/fair_turbo/{message_count}/{size}/awgn",
    )

    run_research(config)
    summary = Path(config.results_dir) / "summary.csv"
    build_plots(summary)
    print(f"Результаты: {summary}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--messages", type=int, choices=(1000, 100000), default=1000)
    parser.add_argument("--size", choices=("16_8", "32_16", "all"), default="all")
    args = parser.parse_args()

    sizes = ("16_8", "32_16") if args.size == "all" else (args.size,)
    for size in sizes:
        run_one(size, args.messages)


if __name__ == "__main__":
    main()