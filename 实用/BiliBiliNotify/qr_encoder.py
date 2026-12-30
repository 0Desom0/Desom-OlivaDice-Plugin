"""纯 Python 标准库 QR 码编码器（ISO/IEC 18004，Byte 模式，Version 1–40）。

零第三方依赖，供 WebUI 扫码登录（SVG/PNG）与动态卡片页脚二维码共用。
"""

import base64

# ISO/IEC 18004 Table 12：2-bit 纠错等级标识位（用于 15-bit 格式信息）。
_EC_FORMAT_BITS = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}

# ISO/IEC 18004 Table 9：Version 1–40 各纠错等级的每块纠错码字数与总块数。
_EC_PER_BLOCK = {
    'L': (7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
          28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    'M': (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
          26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    'Q': (13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30,
          28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    'H': (17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28,
          30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
}
_NUM_BLOCKS = {
    'L': (1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
          8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    'M': (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
          17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    'Q': (1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20,
          23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    'H': (1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25,
          25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
}

# ISO/IEC 18004 Annex E：Version 1–40 对齐图形中心坐标。
_ALIGN_POSITIONS = (
    (),
    (6, 18), (6, 22), (6, 26), (6, 30), (6, 34),
    (6, 22, 38), (6, 24, 42), (6, 26, 46), (6, 28, 50), (6, 30, 54), (6, 32, 58), (6, 34, 62),
    (6, 26, 46, 66), (6, 26, 48, 70), (6, 26, 50, 74), (6, 30, 54, 78),
    (6, 30, 56, 82), (6, 30, 58, 86), (6, 34, 62, 90),
    (6, 28, 50, 72, 94), (6, 26, 50, 74, 98), (6, 30, 54, 78, 102), (6, 28, 54, 80, 106),
    (6, 32, 58, 84, 110), (6, 30, 58, 86, 114), (6, 34, 62, 90, 118),
    (6, 26, 50, 74, 98, 122), (6, 30, 54, 78, 102, 126), (6, 26, 52, 78, 104, 130),
    (6, 30, 56, 82, 108, 134), (6, 34, 60, 86, 112, 138), (6, 30, 58, 86, 114, 142),
    (6, 34, 62, 90, 118, 146),
    (6, 30, 54, 78, 102, 126, 150), (6, 24, 50, 76, 102, 128, 154), (6, 28, 54, 80, 106, 132, 158),
    (6, 32, 58, 84, 110, 136, 162), (6, 26, 54, 82, 110, 138, 166), (6, 30, 58, 86, 114, 142, 170),
)

_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: ((r // 2) + (c // 3)) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)

# GF(256) 查表，本原多项式 x^8 + x^4 + x^3 + x^2 + 1 (0x11D)。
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

_RS_DIVISOR_CACHE = {}


def _gf_mul(a, b):
    return 0 if a == 0 or b == 0 else _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_divisor(degree):
    divisor = _RS_DIVISOR_CACHE.get(degree)
    if divisor is not None:
        return divisor
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    divisor = tuple(poly[1:])
    _RS_DIVISOR_CACHE[degree] = divisor
    return divisor


def _rs_remainder(data, degree):
    divisor = _rs_divisor(degree)
    rem = [0] * degree
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor:
            for i, coef in enumerate(divisor):
                rem[i] ^= _gf_mul(coef, factor)
    return rem


def _raw_data_bits(version):
    total = (16 * version + 128) * version + 64
    if version >= 2:
        align_count = len(_ALIGN_POSITIONS[version - 1])
        total -= (25 * align_count - 10) * align_count - 55
        if version >= 7:
            total -= 36
    return total


def _data_codewords(version, ec_level):
    total_cw = _raw_data_bits(version) // 8
    return total_cw - _EC_PER_BLOCK[ec_level][version - 1] * _NUM_BLOCKS[ec_level][version - 1]


def _pick_version(payload_len, ec_level):
    for version in range(1, 41):
        count_bits = 8 if version <= 9 else 16
        needed_bits = 4 + count_bits + payload_len * 8
        if needed_bits <= _data_codewords(version, ec_level) * 8:
            return version
    raise ValueError('二维码内容超出容量上限')


def _encode_data_codewords(payload, version, ec_level):
    cap_cw = _data_codewords(version, ec_level)
    cap_bits = cap_cw * 8
    bits = []

    def append_bits(value, length):
        for shift in range(length - 1, -1, -1):
            bits.append((value >> shift) & 1)

    append_bits(0b0100, 4)  # Byte mode
    append_bits(len(payload), 8 if version <= 9 else 16)
    for byte in payload:
        append_bits(byte, 8)
    # 结束符最多 4 位 0，再补 0 对齐字节边界。
    append_bits(0, min(4, cap_bits - len(bits)))
    if len(bits) % 8:
        append_bits(0, 8 - len(bits) % 8)

    codewords = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i:i + 8]:
            val = (val << 1) | b
        codewords.append(val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < cap_cw:
        codewords.append(pad_bytes[pad_idx])
        pad_idx ^= 1
    return codewords


def _interleave_codewords(data_cw, version, ec_level):
    total_cw = _raw_data_bits(version) // 8
    ec_len = _EC_PER_BLOCK[ec_level][version - 1]
    num_blocks = _NUM_BLOCKS[ec_level][version - 1]
    num_short = num_blocks - (total_cw % num_blocks)
    short_data_len = total_cw // num_blocks - ec_len

    data_blocks = []
    ec_blocks = []
    offset = 0
    for i in range(num_blocks):
        length = short_data_len if i < num_short else short_data_len + 1
        block = data_cw[offset:offset + length]
        offset += length
        data_blocks.append(block)
        ec_blocks.append(_rs_remainder(block, ec_len))

    result = []
    max_data_len = short_data_len + (0 if num_short == num_blocks else 1)
    for col in range(max_data_len):
        for block in data_blocks:
            if col < len(block):
                result.append(block[col])
    for col in range(ec_len):
        for block in ec_blocks:
            result.append(block[col])
    return result


def _draw_function_patterns(version):
    size = 17 + 4 * version
    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r, c, dark):
        modules[r][c] = dark
        is_func[r][c] = True

    # 时序图形（第 6 行与第 6 列）
    for i in range(size):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    # 3 个定位图形（7x7）及 1 圈白色分隔区
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dy in range(-1, 8):
            r = top + dy
            if not 0 <= r < size:
                continue
            for dx in range(-1, 8):
                c = left + dx
                if not 0 <= c < size:
                    continue
                dist = max(abs(dy - 3), abs(dx - 3))
                set_func(r, c, dist in (0, 1, 3))

    # 对齐图形（5x5，避开 3 个定位图形角落）
    coords = _ALIGN_POSITIONS[version - 1]
    last = len(coords) - 1
    for i, cy in enumerate(coords):
        for j, cx in enumerate(coords):
            if (i == 0 and j == 0) or (i == 0 and j == last) or (i == last and j == 0):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    set_func(cy + dy, cx + dx, max(abs(dy), abs(dx)) != 1)

    # 预留格式信息位 + 固定暗模块
    for i in range(9):
        if i != 6:
            set_func(i, 8, False)
            set_func(8, i, False)
    for i in range(8):
        set_func(8, size - 1 - i, False)
    for i in range(7):
        set_func(size - 7 + i, 8, False)
    set_func(4 * version + 9, 8, True)

    # Version >= 7 写入 18-bit 版本信息（BCH(18, 6)，生成多项式 0x1F25）
    if version >= 7:
        rem = version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        vbits = (version << 12) | rem
        for i in range(18):
            dark = bool((vbits >> i) & 1)
            a = size - 11 + i % 3
            b = i // 3
            set_func(a, b, dark)
            set_func(b, a, dark)

    return modules, is_func


def _draw_format_bits(modules, ec_level, mask):
    size = len(modules)
    data = (_EC_FORMAT_BITS[ec_level] << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    bits = ((data << 10) | rem) ^ 0x5412

    # 副本 1：围绕左上定位图形
    for i in range(6):
        modules[i][8] = bool((bits >> i) & 1)
    modules[7][8] = bool((bits >> 6) & 1)
    modules[8][8] = bool((bits >> 7) & 1)
    modules[8][7] = bool((bits >> 8) & 1)
    for i in range(9, 15):
        modules[8][14 - i] = bool((bits >> i) & 1)

    # 副本 2：右上底边与左下右边
    for i in range(8):
        modules[8][size - 1 - i] = bool((bits >> i) & 1)
    for i in range(8, 15):
        modules[size - 15 + i][8] = bool((bits >> i) & 1)


def _draw_codewords(modules, is_func, codewords):
    size = len(modules)
    bit_index = 0
    total_bits = len(codewords) * 8
    upward = True
    right = size - 1
    while right >= 1:
        if right == 6:
            right -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (right, right - 1):
                if is_func[r][c]:
                    continue
                if bit_index < total_bits:
                    dark = bool((codewords[bit_index >> 3] >> (7 - (bit_index & 7))) & 1)
                else:
                    dark = False
                modules[r][c] = dark
                bit_index += 1
        upward = not upward
        right -= 2


def _penalty_score(modules):
    size = len(modules)
    score = 0

    # N1：同行/同列连续 5 个及以上同色模块
    for line in modules:
        run_color = line[0]
        run_len = 1
        for cell in line[1:]:
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += run_len - 2
                run_color = cell
                run_len = 1
        if run_len >= 5:
            score += run_len - 2

    for c in range(size):
        run_color = modules[0][c]
        run_len = 1
        for r in range(1, size):
            cell = modules[r][c]
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += run_len - 2
                run_color = cell
                run_len = 1
        if run_len >= 5:
            score += run_len - 2

    # N2：2x2 同色块
    for r in range(size - 1):
        row0 = modules[r]
        row1 = modules[r + 1]
        for c in range(size - 1):
            color = row0[c]
            if color == row0[c + 1] == row1[c] == row1[c + 1]:
                score += 3

    # N3：类定位图形 1:1:3:1:1 比例
    pat1 = (True, False, True, True, True, False, True, False, False, False, False)
    pat2 = (False, False, False, False, True, False, True, True, True, False, True)
    for r in range(size):
        row = tuple(modules[r])
        for c in range(size - 10):
            seg = row[c:c + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    for c in range(size):
        col = tuple(modules[r][c] for r in range(size))
        for r in range(size - 10):
            seg = col[r:r + 11]
            if seg == pat1 or seg == pat2:
                score += 40

    # N4：深色模块比例偏离 50%
    dark = sum(sum(1 for cell in row if cell) for row in modules)
    total = size * size
    k = abs(dark * 20 - total * 10) // total
    score += k * 10
    return score


def encode_matrix(text, *, ec_level='M', border=4):
    """将文本编码为带静区的二维布尔矩阵（True=深色模块，False=浅色背景）。"""
    if not isinstance(text, str) or not text:
        raise ValueError('二维码内容不能为空')
    level = str(ec_level or 'M').upper()
    if level not in _EC_FORMAT_BITS:
        raise ValueError(f'无效的纠错等级: {ec_level}')
    if border < 0:
        raise ValueError('静区宽度不能为负数')

    payload = text.encode('utf-8')
    version = _pick_version(len(payload), level)
    data_cw = _encode_data_codewords(payload, version, level)
    all_cw = _interleave_codewords(data_cw, version, level)

    base, is_func = _draw_function_patterns(version)
    _draw_codewords(base, is_func, all_cw)

    size = len(base)
    best_modules = None
    best_score = None
    for mask_idx, mask_fn in enumerate(_MASKS):
        cand = [
            [(not base[r][c]) if (not is_func[r][c] and mask_fn(r, c)) else base[r][c]
             for c in range(size)]
            for r in range(size)
        ]
        _draw_format_bits(cand, level, mask_idx)
        score = _penalty_score(cand)
        if best_score is None or score < best_score:
            best_score = score
            best_modules = cand

    if border == 0:
        return best_modules
    full_w = size + border * 2
    blank = [False] * full_w
    pad = [False] * border
    return [list(blank) for _ in range(border)] + [
        pad + row + pad for row in best_modules
    ] + [list(blank) for _ in range(border)]


def render_svg(text, *, ec_level='M', border=4, dark='#000000', light='#ffffff'):
    """渲染紧凑矢量 SVG 字符串（同行连续黑块合并为单条路径）。"""
    matrix = encode_matrix(text, ec_level=ec_level, border=border)
    size = len(matrix)
    segments = []
    for r, row in enumerate(matrix):
        c = 0
        while c < size:
            if not row[c]:
                c += 1
                continue
            start = c
            while c < size and row[c]:
                c += 1
            segments.append(f'M{start} {r}h{c - start}v1h{start - c}z')
    path = ''.join(segments)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="{light}"/>'
        f'<path d="{path}" fill="{dark}"/>'
        f'</svg>'
    )


def render_svg_data_uri(text, *, ec_level='M', border=4, dark='#000000', light='#ffffff'):
    svg = render_svg(text, ec_level=ec_level, border=border, dark=dark, light=light)
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')
