"""Helpers for adding the native iterative Turbo decoder to experiments."""
from __future__ import annotations

import numpy as np

from channel import apply_channel_with_gain
from modulation.demodulator import bpsk_llr_with_gain
from research.code_factory import build_code_from_config
from research.config import ResearchConfig
from research.dataset import build_all_datasets, ebn0_db_to_sigma
from research.metrics import calculate_batch_metrics
from research.runner import (
    DecoderBatchResult,
    bpsk_modulate_batch,
    decoder_result_to_summary_row,
    encode_messages_batch,
)
from turbo.decoder import turbo_iterative_decode_batch


def append_turbo_iterative_rows(config: ResearchConfig, rows: list[dict]) -> list[dict]:
    """Run iterative Log-MAP on Turbo under the identical simulated channel."""
    turbo_configs = [item for item in config.codes if item.family == "turbo"]
    if not turbo_configs:
        return rows
    datasets = build_all_datasets(
        message_count=config.message_count,
        codes=tuple(turbo_configs),
        message_seed=config.message_seed,
        noise_seed=config.noise_seed,
    )
    for code_config in turbo_configs:
        dataset = datasets[code_config.name]
        code = build_code_from_config(code_config)
        messages = dataset.messages
        codewords = encode_messages_batch(messages, code.generator_matrix)
        transmitted = bpsk_modulate_batch(codewords)
        for ebn0_db in config.ebn0_db_values:
            sigma = ebn0_db_to_sigma(ebn0_db, code_config.k / code_config.n)
            received, gain = apply_channel_with_gain(
                config.channel_type,
                transmitted,
                dataset.base_noise,
                sigma,
                noise_seed=dataset.noise_seed + 2_000_000,
                channel_params=config.channel_params,
            )
            llr = bpsk_llr_with_gain(received, sigma, gain)
            decoded_messages, decoded_codewords, elapsed = turbo_iterative_decode_batch(
                llr, information_length=code_config.k, iterations=6
            )
            result = DecoderBatchResult(
                decoder_name="turbo_iterative",
                decoded_messages=decoded_messages,
                decoded_codewords=decoded_codewords,
                success_flags=np.ones(len(messages), dtype=bool),
                ambiguous_flags=np.zeros(len(messages), dtype=bool),
                total_time_sec=elapsed,
            )
            metrics = calculate_batch_metrics(
                original_messages=messages,
                decoded_messages=decoded_messages,
                success_flags=result.success_flags,
                ambiguous_flags=result.ambiguous_flags,
                total_time_sec=elapsed,
                original_codewords=codewords,
                decoded_codewords=decoded_codewords,
            )
            rows.append(
                decoder_result_to_summary_row(
                    code_config=code_config,
                    ebn0_db=ebn0_db,
                    sigma=sigma,
                    decoder_result=result,
                    metrics=metrics,
                    message_count=len(messages),
                )
            )
    return rows
