
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np


LTE_RSC_FEEDBACK_POLYNOMIAL = 0b1101 
LTE_RSC_PARITY_POLYNOMIAL = 0b1011  

SUPPORTED_INFORMATION_LENGTHS = (8, 16, 32)

QPP_INTERLEAVER_PARAMETERS: dict[int, tuple[int, int]] = {
    8: (1, 4),
    16: (15, 8),
    32: (9, 16),
}


@dataclass(frozen=True)
class RSCEncoding:

    parity_bits: np.ndarray
    termination_input: np.ndarray
    final_state: tuple[int, int, int]


def _binary_vector(bits: np.ndarray, *, name: str) -> np.ndarray:
    values = np.asarray(bits)
    if values.ndim != 1:
        raise ValueError(f"{name} must be a one-dimensional vector")
    if values.size == 0:
        raise ValueError(f"{name} must not be empty")
    if not np.all((values == 0) | (values == 1)):
        raise ValueError(f"{name} must contain only binary values")
    return values.astype(np.uint8, copy=False)


def _rsc_step(bit: int, state: tuple[int, int, int]) -> tuple[int, tuple[int, int, int]]:
    """Encode one input bit; state is (w[t-1], w[t-2], w[t-3])."""
    previous_1, previous_2, previous_3 = state
    recursive_bit = int(bit) ^ previous_2 ^ previous_3
    parity_bit = recursive_bit ^ previous_1 ^ previous_3
    next_state = (recursive_bit, previous_1, previous_2)
    return parity_bit, next_state


def encode_rsc_terminated(bits: np.ndarray) -> RSCEncoding:
    bits = _binary_vector(bits, name="bits")
    state = (0, 0, 0)
    parity = np.empty(bits.size, dtype=np.uint8)

    for index, bit in enumerate(bits):
        parity[index], state = _rsc_step(int(bit), state)

    valid_terminations: list[tuple[int, ...]] = []
    for suffix in product((0, 1), repeat=3):
        candidate_state = state
        for bit in suffix:
            _, candidate_state = _rsc_step(bit, candidate_state)
        if candidate_state == (0, 0, 0):
            valid_terminations.append(suffix)

    if len(valid_terminations) != 1:
        raise RuntimeError(
            "Expected one 3-bit termination sequence, found "
            f"{len(valid_terminations)}"
        )

    termination_input = np.asarray(valid_terminations[0], dtype=np.uint8)
    for bit in termination_input:
        _, state = _rsc_step(int(bit), state)

    return RSCEncoding(
        parity_bits=parity,
        termination_input=termination_input,
        final_state=state,
    )


def short_lte_qpp_interleaver(information_length: int) -> np.ndarray:

    try:
        f1, f2 = QPP_INTERLEAVER_PARAMETERS[information_length]
    except KeyError as exc:
        supported = ", ".join(str(k) for k in SUPPORTED_INFORMATION_LENGTHS)
        raise ValueError(
            f"information_length must be one of: {supported}"
        ) from exc

    indices = np.arange(information_length, dtype=np.int64)
    permutation = (f1 * indices + f2 * indices * indices) % information_length
    permutation = permutation.astype(np.int64)
    if not np.array_equal(np.sort(permutation), indices):
        raise RuntimeError(
            f"Configured QPP parameters do not form a permutation for K={information_length}"
        )
    return permutation


def encode_short_lte_turbo(message: np.ndarray) -> np.ndarray:

    message = _binary_vector(message, name="message")
    information_length = int(message.size)
    if information_length not in QPP_INTERLEAVER_PARAMETERS:
        supported = ", ".join(str(k) for k in SUPPORTED_INFORMATION_LENGTHS)
        raise ValueError(f"message length must be one of: {supported}")

    permutation = short_lte_qpp_interleaver(information_length)
    first = encode_rsc_terminated(message)
    second = encode_rsc_terminated(message[permutation])

    time_indices = np.arange(information_length)
    parity_bits = np.where(
        time_indices % 2 == 0,
        first.parity_bits,
        second.parity_bits,
    ).astype(np.uint8)
    return np.concatenate((message, parity_bits))
