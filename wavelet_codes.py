"""
Устаревший путь импорта.

Основная реализация перенесена в:

    wavelet.code

Файл временно оставлен для совместимости со старыми скриптами.
Новый код должен импортировать объекты из пакета wavelet.
"""

from wavelet.code import (
    WaveletCode,
    build_cyclic_filter_matrix,
    build_detail_coefficients,
    build_inverse_wavelet_matrices,
    build_shift_matrix,
    build_wavelet_generator_matrix,
    build_wavelet_parity_check_matrix,
    check_wavelet_inverse_conditions,
    gf_inverse_matrix,
    gf_matmul,
    gf_rank,
    to_field_matrix,
    to_field_vector,
)

__all__ = [
    "WaveletCode",
    "build_cyclic_filter_matrix",
    "build_detail_coefficients",
    "build_inverse_wavelet_matrices",
    "build_shift_matrix",
    "build_wavelet_generator_matrix",
    "build_wavelet_parity_check_matrix",
    "check_wavelet_inverse_conditions",
    "gf_inverse_matrix",
    "gf_matmul",
    "gf_rank",
    "to_field_matrix",
    "to_field_vector",
]