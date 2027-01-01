"""Zero-dependency ISO/IEC 18004 QR Code (Byte mode, EC Level L, V1-V10) terminal renderer."""

from __future__ import annotations

# (version, total_data_codewords, ec_per_block, blocks[(count, data_cw)], align_coords)
_VERSION_SPECS: list[tuple[int, int, int, list[tuple[int, int]], list[int]]] = [
    (1, 19, 7, [(1, 19)], []),
    (2, 34, 10, [(1, 34)], [6, 18]),
    (3, 55, 15, [(1, 55)], [6, 22]),
    (4, 80, 20, [(1, 80)], [6, 26]),
    (5, 108, 26, [(1, 108)], [6, 30]),
    (6, 136, 18, [(2, 68)], [6, 34]),
    (7, 156, 20, [(2, 78)], [6, 22, 38]),
    (8, 194, 24, [(2, 97)], [6, 24, 42]),
    (9, 232, 30, [(2, 116)], [6, 26, 46]),
    (10, 274, 18, [(2, 68), (2, 69)], [6, 28, 50]),
]

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        root = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    rem = [0] * ec_len
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor != 0:
            for j in range(ec_len):
                rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


def _format_bits(mask: int) -> int:
    # EC Level L = 0b01
    data = (0b01 << 3) | mask
    rem = data << 10
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= 0x537 << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version: int) -> int:
    rem = version << 12
    for i in range(17, 11, -1):
        if rem & (1 << i):
            rem ^= 0x1F25 << (i - 12)
    return (version << 12) | rem


def _mask_fn(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def encode_qr_matrix(text: str) -> list[list[bool]]:
    """Encode UTF-8 text into a boolean QR code matrix (True = dark module)."""
    payload = text.encode("utf-8")
    selected = None
    for spec in _VERSION_SPECS:
        ver, total_data_cw, _, _, _ = spec
        len_bits = 8 if ver <= 9 else 16
        capacity = (total_data_cw * 8 - 4 - len_bits) // 8
        if len(payload) <= capacity:
            selected = spec
            break
    if selected is None:
        raise ValueError("Payload too long for terminal QR code (max 271 UTF-8 bytes).")

    version, total_data_cw, ec_len, block_groups, align_coords = selected
    size = 17 + 4 * version

    # 1. Build data bit stream (Byte mode = 0100)
    bits: list[int] = []

    def push_bits(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push_bits(0b0100, 4)
    push_bits(len(payload), 8 if version <= 9 else 16)
    for b in payload:
        push_bits(b, 8)

    total_data_bits = total_data_cw * 8
    terminator = min(4, total_data_bits - len(bits))
    push_bits(0, terminator)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = [
        sum(bits[i + j] << (7 - j) for j in range(8))
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < total_data_cw:
        codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    # 2. Split into RS blocks & interleave
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    offset = 0
    for count, block_cw in block_groups:
        for _ in range(count):
            blk = codewords[offset : offset + block_cw]
            offset += block_cw
            data_blocks.append(blk)
            ec_blocks.append(_rs_encode(blk, ec_len))

    final_bytes: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                final_bytes.append(blk[i])
    for i in range(ec_len):
        for eblk in ec_blocks:
            final_bytes.append(eblk[i])

    # 3. Initialize module grid & function mask
    grid = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, dark: bool) -> None:
        grid[r][c] = dark
        is_func[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    dark = (
                        0 <= dr <= 6
                        and 0 <= dc <= 6
                        and (
                            dr in (0, 6)
                            or dc in (0, 6)
                            or (2 <= dr <= 4 and 2 <= dc <= 4)
                        )
                    )
                    set_func(r, c, dark)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    # Alignment patterns
    for r_center in align_coords:
        for c_center in align_coords:
            if (r_center == 6 and c_center == 6) or (
                r_center == 6 and c_center == size - 7
            ) or (r_center == size - 7 and c_center == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    set_func(r_center + dr, c_center + dc, dark)

    # Dark module & reserve format info
    set_func(4 * version + 9, 8, True)
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
        is_func[size - 1 - i][8] = True

    # Version info for V7+
    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            dark = bool((vbits >> i) & 1)
            a, b = i // 3, size - 11 + (i % 3)
            set_func(a, b, dark)
            set_func(b, a, dark)

    # 4. Place data bits in zig-zag columns
    stream_bits: list[int] = []
    for byte in final_bytes:
        for shift in range(7, -1, -1):
            stream_bits.append((byte >> shift) & 1)

    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    grid[row][c] = bool(stream_bits[bit_idx]) if bit_idx < len(stream_bits) else False
                    bit_idx += 1
        upward = not upward
        col -= 2

    # 5. Apply mask 0 and write format info
    mask = 0
    for r in range(size):
        for c in range(size):
            if not is_func[r][c] and _mask_fn(mask, r, c):
                grid[r][c] = not grid[r][c]

    fbits = _format_bits(mask)
    for i in range(6):
        grid[8][i] = bool((fbits >> (14 - i)) & 1)
    grid[8][7] = bool((fbits >> 8) & 1)
    grid[8][8] = bool((fbits >> 7) & 1)
    grid[7][8] = bool((fbits >> 6) & 1)
    for i in range(6):
        grid[5 - i][8] = bool((fbits >> (5 - i)) & 1)

    for i in range(8):
        grid[8][size - 1 - i] = bool((fbits >> i) & 1)
    for i in range(7):
        grid[size - 7 + i][8] = bool((fbits >> (14 - i)) & 1)

    return grid


def render_qr_terminal(text: str, *, quiet_zone: int = 2) -> str:
    """Render a scannable compact Unicode half-block QR code for dark or light terminals."""
    matrix = encode_qr_matrix(text)
    size = len(matrix)
    padded_size = size + quiet_zone * 2
    padded = [[False] * padded_size for _ in range(padded_size)]
    for r in range(size):
        for c in range(size):
            padded[r + quiet_zone][c + quiet_zone] = matrix[r][c]

    # Inverted half-blocks render white quiet-zone with dark modules cleanly on dark terminals
    lines: list[str] = []
    for r in range(0, padded_size, 2):
        row_chars: list[str] = []
        for c in range(padded_size):
            top_light = not padded[r][c]
            bot_light = not padded[r + 1][c] if (r + 1) < padded_size else True
            if top_light and bot_light:
                row_chars.append("█")
            elif top_light:
                row_chars.append("▀")
            elif bot_light:
                row_chars.append("▄")
            else:
                row_chars.append(" ")
        lines.append("".join(row_chars))
    return "\n".join(lines)
