import numpy as np
import pytest

from turbo.decoder import (
    decode_short_lte_turbo,
    turbo_iterative_decode_batch,
)
from turbo.encoder import encode_short_lte_turbo


@pytest.mark.parametrize("k", [8, 16, 32])
def test_logmap_decodes_noise_free_codeword(k: int) -> None:
    message = np.random.default_rng(100 + k).integers(0, 2, k, dtype=np.uint8)
    codeword = encode_short_lte_turbo(message)
    llr = 12.0 * (1.0 - 2.0 * codeword.astype(float))

    decoded = decode_short_lte_turbo(llr, information_length=k, iterations=6)

    np.testing.assert_array_equal(decoded, message)


def test_batch_decoder_matches_single_frame_decoder() -> None:
    k = 16
    messages = np.random.default_rng(8).integers(0, 2, (5, k), dtype=np.uint8)
    words = np.vstack([encode_short_lte_turbo(message) for message in messages])
    llrs = 8.0 * (1.0 - 2.0 * words.astype(float))
    llrs[2, 4] *= -0.15

    decoded, decoded_words, _ = turbo_iterative_decode_batch(llrs, k, iterations=5)
    single = np.vstack([decode_short_lte_turbo(row, k, 5) for row in llrs])

    np.testing.assert_array_equal(decoded, single)
    np.testing.assert_array_equal(
        decoded_words,
        np.vstack([encode_short_lte_turbo(message) for message in decoded]),
    )


@pytest.mark.parametrize(
    "llr,k,iterations",
    [
        (np.zeros(16), 8, 6),
        (np.zeros(32), 16, 0),
    ],
)
def test_decoder_rejects_invalid_arguments(llr, k: int, iterations: int) -> None:
    with pytest.raises(ValueError):
        decode_short_lte_turbo(llr, k, iterations)
