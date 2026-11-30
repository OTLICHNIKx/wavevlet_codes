"""Log-MAP iterative decoder for punctured short Turbo code."""

from __future__ import annotations

from time import perf_counter

import numpy as np

from .encoder import _rsc_step, short_lte_qpp_interleaver, encode_short_lte_turbo


def _trellis() -> tuple[np.ndarray, np.ndarray]:
    next_state = np.empty((8, 2), dtype=np.int8)
    parity = np.empty((8, 2), dtype=np.uint8)
    for state_index in range(8):
        state = (state_index >> 2, (state_index >> 1) & 1, state_index & 1)
        for bit in (0, 1):
            p, nxt = _rsc_step(bit, state)
            next_state[state_index, bit] = (nxt[0] << 2) | (nxt[1] << 1) | nxt[2]
            parity[state_index, bit] = p
    return next_state, parity


_NEXT_STATE, _PARITY = _trellis()


def _logmap_component(
    systematic_llr: np.ndarray,
    parity_llr: np.ndarray,
    apriori_llr: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    k = systematic_llr.size
    alpha = np.full((k + 1, 8), -np.inf, dtype=float)
    beta = np.full((k + 1, 8), -np.inf, dtype=float)
    alpha[0, 0] = 0.0
    beta[k, :] = 0.0
    branch = np.empty((k, 8, 2), dtype=float)

    for t in range(k):
        for state in range(8):
            for bit in (0, 1):
                sign = 1.0 - 2.0 * bit
                branch[t, state, bit] = 0.5 * (
                    sign * (systematic_llr[t] + apriori_llr[t])
                    + (1.0 - 2.0 * int(_PARITY[state, bit])) * parity_llr[t]
                )

    for t in range(k):
        for state in range(8):
            for bit in (0, 1):
                nxt = int(_NEXT_STATE[state, bit])
                alpha[t + 1, nxt] = np.logaddexp(
                    alpha[t + 1, nxt], alpha[t, state] + branch[t, state, bit]
                )
        alpha[t + 1] -= np.max(alpha[t + 1])

    for t in range(k - 1, -1, -1):
        for state in range(8):
            paths = [
                branch[t, state, bit] + beta[t + 1, int(_NEXT_STATE[state, bit])]
                for bit in (0, 1)
            ]
            beta[t, state] = np.logaddexp(paths[0], paths[1])
        beta[t] -= np.max(beta[t])

    posterior = np.empty(k, dtype=float)
    for t in range(k):
        by_bit = [[], []]
        for state in range(8):
            for bit in (0, 1):
                score = (
                    alpha[t, state]
                    + branch[t, state, bit]
                    + beta[t + 1, int(_NEXT_STATE[state, bit])]
                )
                by_bit[bit].append(score)
        posterior[t] = np.logaddexp.reduce(by_bit[0]) - np.logaddexp.reduce(by_bit[1])

    extrinsic = posterior - systematic_llr - apriori_llr
    return posterior, extrinsic


def _logmap_component_batch(
    systematic_llr: np.ndarray,
    parity_llr: np.ndarray,
    apriori_llr: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    batch_size, k = systematic_llr.shape
    alpha = np.full((batch_size, k + 1, 8), -np.inf, dtype=float)
    beta = np.full((batch_size, k + 1, 8), -np.inf, dtype=float)
    alpha[:, 0, 0] = 0.0
    beta[:, k, :] = 0.0
    branch = np.empty((batch_size, k, 8, 2), dtype=float)

    for t in range(k):
        for state in range(8):
            for bit in (0, 1):
                sign = 1.0 - 2.0 * bit
                branch[:, t, state, bit] = 0.5 * (
                    sign * (systematic_llr[:, t] + apriori_llr[:, t])
                    + (1.0 - 2.0 * int(_PARITY[state, bit])) * parity_llr[:, t]
                )

    for t in range(k):
        for state in range(8):
            source = alpha[:, t, state]
            for bit in (0, 1):
                nxt = int(_NEXT_STATE[state, bit])
                alpha[:, t + 1, nxt] = np.logaddexp(
                    alpha[:, t + 1, nxt], source + branch[:, t, state, bit]
                )
        alpha[:, t + 1, :] -= np.max(alpha[:, t + 1, :], axis=1, keepdims=True)

    for t in range(k - 1, -1, -1):
        for state in range(8):
            paths = [
                branch[:, t, state, bit]
                + beta[:, t + 1, int(_NEXT_STATE[state, bit])]
                for bit in (0, 1)
            ]
            beta[:, t, state] = np.logaddexp(paths[0], paths[1])
        beta[:, t, :] -= np.max(beta[:, t, :], axis=1, keepdims=True)

    posterior = np.empty((batch_size, k), dtype=float)
    for t in range(k):
        bit_scores = [[], []]
        for state in range(8):
            for bit in (0, 1):
                score = (
                    alpha[:, t, state]
                    + branch[:, t, state, bit]
                    + beta[:, t + 1, int(_NEXT_STATE[state, bit])]
                )
                bit_scores[bit].append(score)
        score_0 = np.logaddexp.reduce(np.stack(bit_scores[0], axis=1), axis=1)
        score_1 = np.logaddexp.reduce(np.stack(bit_scores[1], axis=1), axis=1)
        posterior[:, t] = score_0 - score_1

    return posterior, posterior - systematic_llr - apriori_llr


def decode_short_lte_turbo(
    received_llr: np.ndarray,
    information_length: int,
    iterations: int = 6,
) -> np.ndarray:
    llr = np.asarray(received_llr, dtype=float)
    if llr.ndim != 1 or llr.size != 2 * information_length:
        raise ValueError("received_llr must be a 1-D vector of length 2*K")
    if not np.all(np.isfinite(llr)):
        raise ValueError("received_llr must contain only finite values")
    if information_length not in (8, 16, 32):
        raise ValueError("information_length must be one of 8, 16, 32")
    if iterations <= 0:
        raise ValueError("iterations must be positive")

    k = information_length
    permutation = short_lte_qpp_interleaver(k)
    systematic = np.clip(llr[:k], -100.0, 100.0)
    transmitted_parity = np.clip(llr[k:], -100.0, 100.0)
    parity_1 = np.zeros(k, dtype=float)
    parity_2 = np.zeros(k, dtype=float)
    parity_1[::2] = transmitted_parity[::2]
    parity_2[1::2] = transmitted_parity[1::2]

    apriori_1 = np.zeros(k, dtype=float)
    posterior = systematic.copy()
    for _ in range(iterations):
        _, extrinsic_1 = _logmap_component(systematic, parity_1, apriori_1)
        apriori_2 = extrinsic_1[permutation]
        _, extrinsic_2 = _logmap_component(
            systematic[permutation], parity_2, apriori_2
        )
        extrinsic_2_original = np.empty(k, dtype=float)
        extrinsic_2_original[permutation] = extrinsic_2
        posterior = systematic + extrinsic_1 + extrinsic_2_original
        apriori_1 = extrinsic_2_original

    return (posterior < 0.0).astype(np.uint8)


def turbo_iterative_decode_batch(
    received_llr: np.ndarray,
    information_length: int,
    iterations: int = 6,
) -> tuple[np.ndarray, np.ndarray, float]:
    llrs = np.asarray(received_llr, dtype=float)
    if llrs.ndim != 2 or llrs.shape[1] != 2 * information_length:
        raise ValueError("received_llr must have shape (message_count, 2*K)")
    if information_length not in (8, 16, 32):
        raise ValueError("information_length must be one of 8, 16, 32")
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    start = perf_counter()
    batch_size = llrs.shape[0]
    k = information_length
    messages = np.empty((batch_size, k), dtype=np.uint8)
    chunk_size = 1024
    permutation = short_lte_qpp_interleaver(k)
    generator = np.vstack([
        encode_short_lte_turbo(np.eye(k, dtype=np.uint8)[i])
        for i in range(k)
    ])
    for start_index in range(0, batch_size, chunk_size):
        end_index = min(start_index + chunk_size, batch_size)
        part = np.clip(llrs[start_index:end_index], -100.0, 100.0)
        systematic = part[:, :k]
        transmitted_parity = part[:, k:]
        parity_1 = np.zeros_like(systematic)
        parity_2 = np.zeros_like(systematic)
        parity_1[:, ::2] = transmitted_parity[:, ::2]
        parity_2[:, 1::2] = transmitted_parity[:, 1::2]
        apriori_1 = np.zeros_like(systematic)
        posterior = systematic.copy()
        for _ in range(iterations):
            _, extrinsic_1 = _logmap_component_batch(
                systematic, parity_1, apriori_1
            )
            apriori_2 = extrinsic_1[:, permutation]
            _, extrinsic_2 = _logmap_component_batch(
                systematic[:, permutation], parity_2, apriori_2
            )
            extrinsic_2_original = np.empty_like(extrinsic_2)
            extrinsic_2_original[:, permutation] = extrinsic_2
            posterior = systematic + extrinsic_1 + extrinsic_2_original
            apriori_1 = extrinsic_2_original
        messages[start_index:end_index] = (posterior < 0.0).astype(np.uint8)
    words = ((messages.astype(np.int64) @ generator.astype(np.int64)) % 2).astype(np.uint8)
    return messages, words, perf_counter() - start
