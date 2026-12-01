"""Linear-code representation of the short LTE-inspired Turbo encoder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from codes.gf2 import gf2_matrix_rank, gf2_nullspace_basis, to_binary_vector

from .encoder import (
    SUPPORTED_INFORMATION_LENGTHS,
    encode_short_lte_turbo,
)


@dataclass
class ShortTurboCode:

    information_length: int
    name: str = "LTE-inspired short Turbo code"
    generator_matrix: np.ndarray = field(init=False, repr=False)
    parity_check_matrix: np.ndarray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.information_length not in SUPPORTED_INFORMATION_LENGTHS:
            supported = ", ".join(str(k) for k in SUPPORTED_INFORMATION_LENGTHS)
            raise ValueError(f"information_length must be one of: {supported}")

        k = self.information_length
        generator = np.empty((k, 2 * k), dtype=np.uint8)
        for bit_index in range(k):
            basis_message = np.zeros(k, dtype=np.uint8)
            basis_message[bit_index] = 1
            generator[bit_index] = encode_short_lte_turbo(basis_message)

        parity_check = gf2_nullspace_basis(generator)
        self._validate_matrices(generator, parity_check)
        self.generator_matrix = generator
        self.parity_check_matrix = parity_check

    @property
    def k(self) -> int:
        return self.information_length

    @property
    def n(self) -> int:
        return 2 * self.information_length

    @property
    def code_rate(self) -> float:
        return self.k / self.n

    def encode(self, message: Iterable[int]) -> np.ndarray:
        message_vector = to_binary_vector(message, name="message")
        if message_vector.size != self.k:
            raise ValueError(
                f"message length must be k={self.k}, got {message_vector.size}"
            )
        encoded = encode_short_lte_turbo(message_vector)
        via_matrix = (
            message_vector.astype(np.int64)
            @ self.generator_matrix.astype(np.int64)
        ) % 2
        if not np.array_equal(encoded, via_matrix.astype(np.uint8)):
            raise RuntimeError("Turbo encoder and generator matrix disagree")
        return encoded

    def syndrome(self, word: Iterable[int]) -> np.ndarray:
        word_vector = to_binary_vector(word, name="word")
        if word_vector.size != self.n:
            raise ValueError(f"word length must be n={self.n}, got {word_vector.size}")
        return (
            self.parity_check_matrix.astype(np.int64)
            @ word_vector.astype(np.int64)
        % 2).astype(np.uint8)

    def is_codeword(self, word: Iterable[int]) -> bool:
        return bool(np.all(self.syndrome(word) == 0))

    def _validate_matrices(
        self,
        generator: np.ndarray,
        parity_check: np.ndarray,
    ) -> None:
        if generator.shape != (self.k, self.n):
            raise ValueError(f"Invalid G shape: {generator.shape}")
        if parity_check.shape != (self.n - self.k, self.n):
            raise ValueError(f"Invalid H shape: {parity_check.shape}")
        if gf2_matrix_rank(generator) != self.k:
            raise ValueError("G does not have full row rank")
        if gf2_matrix_rank(parity_check) != self.n - self.k:
            raise ValueError("H does not have full row rank")
        product = (generator.astype(np.int64) @ parity_check.astype(np.int64).T) % 2
        if np.any(product):
            raise ValueError("G @ H.T must be zero over GF(2)")
