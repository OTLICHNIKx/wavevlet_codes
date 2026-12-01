import numpy as np
import pytest

from turbo.encoder import (
    QPP_INTERLEAVER_PARAMETERS,
    encode_rsc_terminated,
    encode_short_lte_turbo,
    short_lte_qpp_interleaver,
)
from turbo import ShortTurboCode


@pytest.mark.parametrize("k", (8, 16, 32))
def test_short_turbo_code_has_expected_rate_and_systematic_bits(k: int) -> None:
    message = np.arange(k, dtype=np.uint8) % 2

    codeword = encode_short_lte_turbo(message)

    assert codeword.shape == (2 * k,)
    assert np.array_equal(codeword[:k], message)
    assert np.all((codeword == 0) | (codeword == 1))


@pytest.mark.parametrize("k", (8, 16, 32))
def test_short_qpp_interleaver_is_a_permutation(k: int) -> None:
    permutation = short_lte_qpp_interleaver(k)

    assert np.array_equal(np.sort(permutation), np.arange(k))
    assert QPP_INTERLEAVER_PARAMETERS[k]  # Parameters are explicit and reproducible.


def test_rsc_example_and_termination() -> None:
    encoded = encode_rsc_terminated(np.array([1, 0, 0, 0, 0, 0, 0, 0]))

    assert encoded.parity_bits.tolist() == [1, 1, 1, 1, 0, 0, 1, 0]
    assert encoded.termination_input.tolist() == [0, 1, 1]
    assert encoded.final_state == (0, 0, 0)


@pytest.mark.parametrize("k", (8, 16, 32))
def test_turbo_encoder_is_binary_linear(k: int) -> None:
    basis_codewords = []
    for index in range(k):
        basis = np.zeros(k, dtype=np.uint8)
        basis[index] = 1
        basis_codewords.append(encode_short_lte_turbo(basis))
    generator_rows = np.asarray(basis_codewords, dtype=np.uint8)

    # Check every input for K=8 and deterministic samples for the larger blocks.
    values = range(1 << k) if k == 8 else (0, 1, 3, 0x55, 0xAA, (1 << k) - 1)
    for value in values:
        message = np.array([(value >> index) & 1 for index in range(k)], dtype=np.uint8)
        expected = (message @ generator_rows) % 2
        assert np.array_equal(encode_short_lte_turbo(message), expected)


@pytest.mark.parametrize(
    "message",
    (
        np.zeros(7, dtype=np.uint8),
        np.zeros(9, dtype=np.uint8),
        np.array([0, 1, 2, 0, 1, 0, 1, 0]),
        np.zeros((8, 1), dtype=np.uint8),
    ),
)
def test_encoder_rejects_unsupported_or_nonbinary_messages(message: np.ndarray) -> None:
    with pytest.raises(ValueError):
        encode_short_lte_turbo(message)


@pytest.mark.parametrize("k", (8, 16, 32))
def test_turbo_code_matrices_are_valid(k: int) -> None:
    code = ShortTurboCode(k)

    assert code.generator_matrix.shape == (k, 2 * k)
    assert code.parity_check_matrix.shape == (k, 2 * k)
    assert np.array_equal(code.generator_matrix[:, :k], np.eye(k, dtype=np.uint8))
    assert np.all((code.generator_matrix @ code.parity_check_matrix.T) % 2 == 0)


@pytest.mark.parametrize("k", (8, 16, 32))
def test_turbo_code_matrix_encoding_has_zero_syndrome(k: int) -> None:
    code = ShortTurboCode(k)
    message = (np.arange(k, dtype=np.uint8) * 7 + 3) % 2

    codeword = code.encode(message)

    assert np.array_equal(codeword, encode_short_lte_turbo(message))
    assert code.is_codeword(codeword)
    assert np.all(code.syndrome(codeword) == 0)

