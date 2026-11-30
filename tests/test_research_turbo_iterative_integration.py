import numpy as np

from research.code_factory import build_code_from_config
from research.config import CodeResearchConfig, DecoderResearchConfig
from research.runner import run_decoders_for_channel_output


def test_iterative_turbo_is_available_in_research_runner() -> None:
    code_config = CodeResearchConfig(
        name="turbo_16_8",
        n=16,
        k=8,
        family="turbo",
    )
    code = build_code_from_config(code_config)
    message = np.array([[1, 0, 1, 1, 0, 1, 0, 0]], dtype=np.uint8)
    codeword = (message @ code.generator_matrix) % 2
    llr = 20.0 * (1.0 - 2.0 * codeword.astype(float))
    received_words = (llr < 0).astype(np.uint8)
    decoder_config = DecoderResearchConfig(
        run_syndrome=False,
        run_hard_mld=False,
        run_soft_mld=False,
        run_chase=False,
        run_turbo_iterative=True,
        turbo_iterations=5,
    )

    results = run_decoders_for_channel_output(
        received_words=received_words,
        received_symbols=1.0 - 2.0 * codeword.astype(float),
        reliability=np.abs(llr),
        parity_check_matrix=code.parity_check_matrix,
        generator_matrix=code.generator_matrix,
        code_config=code_config,
        decoder_config=decoder_config,
        received_llr=llr,
    )

    assert len(results) == 1
    assert results[0].decoder_name == "turbo_iterative"
    np.testing.assert_array_equal(results[0].decoded_messages, message)
    np.testing.assert_array_equal(results[0].decoded_codewords, codeword)


def test_turbo_iteration_settings_round_trip_through_json_config() -> None:
    config = DecoderResearchConfig(run_turbo_iterative=True, turbo_iterations=9)

    restored = DecoderResearchConfig.from_json_dict(config.to_json_dict())

    assert restored.run_turbo_iterative is True
    assert restored.turbo_iterations == 9
