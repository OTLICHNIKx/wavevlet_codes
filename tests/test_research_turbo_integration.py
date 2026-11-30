import numpy as np
import pytest

from modulation.modulator import bpsk_modulate
from research.code_factory import build_code_from_config
from research.config import CodeResearchConfig, DecoderResearchConfig
from research.runner import run_decoders_for_channel_output


@pytest.mark.parametrize("n,k", ((16, 8), (32, 16), (64, 32)))
def test_turbo_code_builds_through_research_factory(n: int, k: int) -> None:
    config = CodeResearchConfig(
        name=f"turbo_{n}_{k}", n=n, k=k, family="turbo"
    )

    code = build_code_from_config(config)

    assert (code.n, code.k) == (n, k)
    assert code.generator_matrix.shape == (k, n)
    assert code.parity_check_matrix.shape == (n - k, n)


@pytest.mark.parametrize("n,k", ((16, 8), (32, 16), (64, 32)))
def test_all_existing_decoders_accept_turbo_code(n: int, k: int) -> None:
    code_config = CodeResearchConfig(
        name=f"turbo_{n}_{k}", n=n, k=k, family="turbo"
    )
    code = build_code_from_config(code_config)
    messages = np.zeros((2, k), dtype=np.uint8)
    messages[1, 0] = 1
    codewords = np.asarray([code.encode(message) for message in messages])
    symbols = np.asarray([bpsk_modulate(word) for word in codewords])
    received_words = codewords.copy()
    reliability = np.ones_like(symbols)

    results = run_decoders_for_channel_output(
        received_words=received_words,
        received_symbols=symbols,
        reliability=reliability,
        parity_check_matrix=code.parity_check_matrix,
        generator_matrix=code.generator_matrix,
        code_config=code_config,
        decoder_config=DecoderResearchConfig(
            syndrome_max_error_weight=0,
            chase_unreliable_positions_count=1,
            chase_inner_decoder_max_error_weight=0,
            run_syndrome=True,
            run_hard_mld=True,
            run_soft_mld=True,
            run_chase=True,
            max_k_for_mld=16,
        ),
    )

    for result in results:
        if result.decoder_name in {"hard_mld", "soft_mld"} and k > 16:
            assert result.skipped
            continue
        assert not result.skipped
        assert result.success_flags.all()
        assert np.array_equal(result.decoded_messages, messages)


@pytest.mark.parametrize("n,k", ((15, 8), (32, 8), (64, 16), (64, 33)))
def test_turbo_config_rejects_unsupported_dimensions(n: int, k: int) -> None:
    with pytest.raises(ValueError, match="turbo"):
        CodeResearchConfig(
            name="invalid_turbo", n=n, k=k, family="turbo"
        )
