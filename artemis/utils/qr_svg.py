# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Zero-dependency ISO/IEC 18004 QR Code SVG generator (Versions 1–6, Byte mode, ECC-M).

Used by the Tablet Web UI to display an offline Android 11+ Wireless Debugging
pairing QR code (`WIFI:T:ADB;S:<service>;P:<password>;;`) without requiring any
external CDN or extra Python packages.
"""

from __future__ import annotations

# (version, total_codewords, ec_codewords_per_block, num_blocks, data_capacity_bytes, align_centers)
# All entries use ECC Level M (format indicator 0b00) and single/uniform blocks for simplicity & reliability.
_VERSION_SPECS: list[tuple[int, int, int, int, int, tuple[int, ...]]] = [
    (1, 26, 10, 1, 14, ()),
    (2, 44, 16, 1, 26, (6, 18)),
    (3, 70, 26, 1, 42, (6, 22)),
    (4, 100, 18, 2, 62, (6, 26)),
    (5, 134, 24, 2, 84, (6, 30)),
    (6, 172, 16, 4, 106, (6, 34)),
]

# GF(256) lookup tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _init_gf() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_init_gf()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        next_poly = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def _rs_remainder(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator_poly(ec_count)
    rem = [0] * ec_count
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor != 0:
            for i in range(ec_count):
                rem[i] ^= _gf_mul(gen[i + 1], factor)
    return rem


def _encode_data_codewords(payload_bytes: bytes, data_codewords_len: int) -> list[int]:
    """Encode payload in Byte mode (0100) for Versions 1–6 (8-bit char count)."""
    bits: list[int] = []

    def _push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Mode indicator: Byte (0100)
    _push(0b0100, 4)
    # Character count indicator (8 bits for versions 1..9)
    _push(len(payload_bytes), 8)
    for b in payload_bytes:
        _push(b, 8)

    capacity_bits = data_codewords_len * 8
    # Terminator (up to 4 zero bits)
    term_len = min(4, capacity_bits - len(bits))
    _push(0, term_len)
    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = [
        int("".join(str(b) for b in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(codewords) < data_codewords_len:
        codewords.append(pad_bytes[idx % 2])
        idx += 1
    return codewords


def _interleave_blocks(
    data_cw: list[int], num_blocks: int, ec_per_block: int
) -> list[int]:
    block_size = len(data_cw) // num_blocks
    data_blocks = [
        data_cw[i * block_size : (i + 1) * block_size] for i in range(num_blocks)
    ]
    ec_blocks = [_rs_remainder(block, ec_per_block) for block in data_blocks]

    out: list[int] = []
    for col in range(block_size):
        for block in data_blocks:
            out.append(block[col])
    for col in range(ec_per_block):
        for ec in ec_blocks:
            out.append(ec[col])
    return out


def _format_bits(ecc_bits: int, mask_pattern: int) -> int:
    """Compute 15-bit BCH format info for ECC level + mask pattern."""
    data = (ecc_bits << 3) | mask_pattern
    rem = data << 10
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= 0x537 << shift
    return ((data << 10) | rem) ^ 0x5412


def _mask_condition(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty_score(matrix: list[list[bool]]) -> int:
    n = len(matrix)
    score = 0
    # Rule 1: adjacent modules in row/col
    for r in range(n):
        run = 1
        for c in range(1, n):
            if matrix[r][c] == matrix[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if matrix[r][c] == matrix[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    # Rule 2: 2x2 blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = matrix[r][c]
            if v == matrix[r][c + 1] == matrix[r + 1][c] == matrix[r + 1][c + 1]:
                score += 3
    # Rule 4: balance of dark modules
    dark = sum(1 for row in matrix for cell in row if cell)
    pct = (dark * 100) / (n * n)
    score += int(abs(pct - 50) // 5) * 10
    return score


def build_qr_matrix(text: str) -> list[list[bool]]:
    """Encode UTF-8 text into a boolean QR matrix (True = dark module)."""
    payload = text.encode("utf-8")
    spec = None
    for candidate in _VERSION_SPECS:
        if len(payload) <= candidate[4]:
            spec = candidate
            break
    if spec is None:
        raise ValueError(f"QR payload too long ({len(payload)} bytes; max 106 bytes).")

    version, total_cw, ec_per_block, num_blocks, _max_bytes, align_centers = spec
    data_cw_len = total_cw - ec_per_block * num_blocks
    data_cw = _encode_data_codewords(payload, data_cw_len)
    all_cw = _interleave_blocks(data_cw, num_blocks, ec_per_block)

    size = 17 + 4 * version
    modules: list[list[bool]] = [[False] * size for _ in range(size)]
    is_function: list[list[bool]] = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = val
            is_function[r][c] = True

    # Finder patterns + 1-module white separators
    for fr, fc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    dark = (
                        dr in (0, 6)
                        or dc in (0, 6)
                        or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    _set_func(r, c, dark)
                else:
                    _set_func(r, c, False)

    # Alignment patterns
    for ar in align_centers:
        for ac in align_centers:
            if is_function[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    _set_func(ar + dr, ac + dc, dark)

    # Timing patterns
    for i in range(8, size - 8):
        if not is_function[6][i]:
            _set_func(6, i, i % 2 == 0)
        if not is_function[i][6]:
            _set_func(i, 6, i % 2 == 0)

    # Reserve format info areas + fixed dark module
    for i in range(9):
        if i != 6:
            _set_func(8, i, False)
            _set_func(i, 8, False)
    for i in range(8):
        _set_func(8, size - 1 - i, False)
        _set_func(size - 1 - i, 8, False)
    _set_func(size - 8, 8, True)

    # Place data + EC bits in standard upward/downward zigzag
    all_bits: list[bool] = []
    for cw in all_cw:
        for shift in range(7, -1, -1):
            all_bits.append(bool((cw >> shift) & 1))

    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_function[r][c]:
                    val = all_bits[bit_idx] if bit_idx < len(all_bits) else False
                    bit_idx += 1
                    modules[r][c] = val
        upward = not upward
        col -= 2

    def _apply_format(mat: list[list[bool]], mask_id: int) -> None:
        # ECC Level M -> 0b00
        fmt = _format_bits(0b00, mask_id)
        for i in range(6):
            mat[8][i] = bool((fmt >> (14 - i)) & 1)
        mat[8][7] = bool((fmt >> 8) & 1)
        mat[8][8] = bool((fmt >> 7) & 1)
        mat[7][8] = bool((fmt >> 6) & 1)
        for i in range(6):
            mat[5 - i][8] = bool((fmt >> (5 - i)) & 1)

        for i in range(8):
            mat[8][size - 1 - i] = bool((fmt >> i) & 1)
        for i in range(7):
            mat[size - 7 + i][8] = bool((fmt >> (14 - i)) & 1)

    best_mat = None
    best_score = 10**9
    for mask_id in range(8):
        cand = [row[:] for row in modules]
        for r in range(size):
            for c in range(size):
                if not is_function[r][c] and _mask_condition(mask_id, r, c):
                    cand[r][c] = not cand[r][c]
        _apply_format(cand, mask_id)
        sc = _penalty_score(cand)
        if sc < best_score:
            best_score = sc
            best_mat = cand

    assert best_mat is not None
    return best_mat


def make_qr_svg(text: str, *, border: int = 4) -> str:
    """Render text as a crisp, self-contained white-background SVG QR code."""
    mat = build_qr_matrix(text)
    size = len(mat)
    vb = size + 2 * border
    paths: list[str] = []
    for r in range(size):
        for c in range(size):
            if mat[r][c]:
                paths.append(f"M{c + border},{r + border}h1v1h-1z")
    d = "".join(paths)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" '
        f'shape-rendering="crispEdges" role="img" aria-label="QR Code ADB Wi-Fi">'
        f'<rect width="{vb}" height="{vb}" fill="#ffffff"/>'
        f'<path d="{d}" fill="#000000"/>'
        f"</svg>"
    )
