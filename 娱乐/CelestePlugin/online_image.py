# -*- encoding: utf-8 -*-
"""在线玩家列表图片渲染（1:1 复刻深色卡片布局，支持混合 Tier 与在线固定难度色）。"""

from __future__ import annotations

import io
import os
from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw, ImageFont


WIDTH = 760
MARGIN_X = 24
CARD_RIGHT = WIDTH - MARGIN_X  # 736
CARD_LEFT = MARGIN_X
STRIPE_W = 5
HEADER_H = 138
SUMMARY_H = 60
LIST_TOP = HEADER_H + SUMMARY_H  # 198
ROW_H = 124
FOOTER_H = 92
PAGE_SIZE = 10

BG_MAIN = '#101113'
BG_CARD = '#141517'
BORDER_OUTER = '#212225'
BORDER_ROW = '#232427'
COLOR_GOLD = '#e6c47b'
COLOR_WHITE = '#f0f2f4'
COLOR_TEXT = '#d4d6da'
COLOR_SUB = '#afb3b8'
COLOR_MUTED = '#90949a'
COLOR_TRACK = '#313337'
COLOR_GB = '#226699'
COLOR_PRAC_BORDER = '#606265'
COLOR_PUSH_BORDER = '#4e82e5'
COLOR_PUSH_TEXT = '#8fb7ff'
COLOR_DEFAULT_STRIPE = '#313337'

_FONT_CANDIDATES_BOLD = (
    r'C:\Windows\Fonts\msyhbd.ttc',
    r'C:\Windows\Fonts\msyh.ttc',
    r'C:\Windows\Fonts\simhei.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
    '/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
)
_FONT_CANDIDATES_REG = (
    r'C:\Windows\Fonts\msyh.ttc',
    r'C:\Windows\Fonts\simhei.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
)


@lru_cache(maxsize=32)
def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = _FONT_CANDIDATES_BOLD if bold else _FONT_CANDIDATES_REG
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


@lru_cache(maxsize=4)
def _load_berry_source(icon_path: str) -> Image.Image | None:
    if icon_path and os.path.isfile(icon_path):
        try:
            with Image.open(icon_path) as img:
                rgba = img.convert('RGBA')
                bbox = rgba.getbbox()
                return rgba.crop(bbox) if bbox else rgba
        except OSError:
            pass
    return None


@lru_cache(maxsize=16)
def _load_berry_resized(icon_path: str, width: int, height: int) -> Image.Image | None:
    """按目标尺寸缓存缩放后的金草莓图标，避免每张卡片重复 resize。"""
    src = _load_berry_source(icon_path)
    if src is None:
        return None
    return src.resize((width, height), Image.Resampling.NEAREST)


def _paste_berry(canvas: Image.Image, icon_path: str, x: int, y: int, width: int, height: int) -> bool:
    resized = _load_berry_resized(icon_path, width, height)
    if resized is None:
        return False
    canvas.paste(resized, (x, y), resized)
    return True


def _draw_crosshair(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, color: str, width: int = 2) -> None:
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=color, width=width)
    tick = max(3, radius // 2)
    draw.line((cx - radius - 2, cy, cx - radius + tick, cy), fill=color, width=width)
    draw.line((cx + radius - tick, cy, cx + radius + 2, cy), fill=color, width=width)
    draw.line((cx, cy - radius - 2, cx, cy - radius + tick), fill=color, width=width)
    draw.line((cx, cy + radius - tick, cx, cy + radius + 2), fill=color, width=width)
    dot = max(1, width)
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=color)


def _draw_push_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, color: str) -> None:
    pts = [
        (cx - radius + 2, cy - radius + 2),
        (cx + radius, cy),
        (cx - radius + 2, cy + radius - 2),
        (cx - radius // 3, cy),
    ]
    draw.polygon(pts, fill=color)


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    value = str(text or '').strip()
    if not value or max_width <= 0:
        return ''
    if _text_size(draw, value, font)[0] <= max_width:
        return value
    ellipsis = '...'
    ellipsis_w = _text_size(draw, ellipsis, font)[0]
    if ellipsis_w >= max_width:
        return ellipsis
    low, high = 0, len(value)
    while low < high:
        mid = (low + high + 1) // 2
        if _text_size(draw, value[:mid], font)[0] + ellipsis_w <= max_width:
            low = mid
        else:
            high = mid - 1
    return value[:low].rstrip() + ellipsis


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: str,
) -> None:
    x1, y1, x2, y2 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x1 + (x2 - x1 - tw) / 2 - bbox[0]
    ty = y1 + (y2 - y1 - th) / 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=fill)


def render_online_png(
    players: list[dict[str, Any]],
    *,
    include_gb: bool = False,
    page: int = 1,
    updated_at: str = '',
    notice: str = '',
    tier_colors: dict[str, str] | None = None,
    berry_icon_path: str = '',
) -> bytes:
    """把在线玩家列表渲染为 PNG 字节流。"""
    colors = tier_colors or {}
    total = len(players)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(1, page), pages)
    start = (page - 1) * PAGE_SIZE
    page_items = players[start : start + PAGE_SIZE]
    row_count = max(1, len(page_items))
    list_h = row_count * ROW_H
    total_h = LIST_TOP + list_h + FOOTER_H

    # 画布本身不透明，使用 RGB 减少 25% 像素缓冲与 PNG 编码开销。
    img = Image.new('RGB', (WIDTH, total_h), BG_MAIN)
    draw = ImageDraw.Draw(img)

    font_title_top = _load_font(26, bold=True)
    font_title_main = _load_font(31, bold=True)
    font_sum = _load_font(18, bold=False)
    font_sum_bold = _load_font(18, bold=True)
    font_time = _load_font(16, bold=False)
    font_badge = _load_font(16, bold=True)
    font_name = _load_font(23, bold=True)
    font_act = _load_font(16, bold=True)
    font_tier = _load_font(18, bold=True)
    font_path = _load_font(19, bold=False)
    font_chal_lbl = _load_font(16, bold=False)
    font_chal_val = _load_font(17, bold=False)
    font_prog = _load_font(15, bold=False)
    font_foot = _load_font(15, bold=False)

    # 1. Header
    has_berry = _paste_berry(img, berry_icon_path, 41, 29, 58, 71)
    title_x = 124 if has_berry else 41
    title_top = 'CN 金榜 + 外榜' if include_gb else 'CN 金榜'
    draw.text((title_x, 24), title_top, font=font_title_top, fill=COLOR_GOLD)
    draw.text((title_x, 65), '在线玩家', font=font_title_main, fill=COLOR_WHITE)
    draw.line((CARD_LEFT, HEADER_H - 1, CARD_RIGHT, HEADER_H - 1), fill=BORDER_OUTER, width=1)

    # 2. Summary row
    counts = {'带金': 0, '练习': 0, '推图': 0}
    for player in players:
        act = player.get('activity', '练习')
        if act in counts:
            counts[act] += 1

    sx = 37
    sum_cy = HEADER_H + SUMMARY_H // 2
    if _paste_berry(img, berry_icon_path, sx, sum_cy - 13, 20, 25):
        sx += 28
    gold_text = f'带金 {counts["带金"]} 人'
    draw.text((sx, sum_cy - 11), gold_text, font=font_sum_bold, fill=COLOR_GOLD)
    sx += _text_size(draw, gold_text, font_sum_bold)[0] + 40

    _draw_crosshair(draw, sx + 10, sum_cy, 10, COLOR_SUB, width=2)
    sx += 31
    prac_text = f'练习 {counts["练习"]} 人'
    draw.text((sx, sum_cy - 11), prac_text, font=font_sum, fill=COLOR_SUB)
    sx += _text_size(draw, prac_text, font_sum)[0] + 36

    if counts['推图'] > 0:
        _draw_push_icon(draw, sx + 9, sum_cy, 9, COLOR_PUSH_TEXT)
        sx += 27
        push_text = f'推图 {counts["推图"]} 人'
        draw.text((sx, sum_cy - 11), push_text, font=font_sum, fill=COLOR_PUSH_TEXT)

    right_parts = []
    if notice:
        right_parts.append(notice)
    if updated_at:
        right_parts.append(f'更新于 {updated_at}')
    if right_parts:
        right_note = ' · '.join(right_parts)
        rw = _text_size(draw, right_note, font_time)[0]
        draw.text((CARD_RIGHT - rw, sum_cy - 10), right_note, font=font_time, fill=COLOR_MUTED)

    # 3. Player Cards Container
    list_bottom = LIST_TOP + list_h
    draw.rectangle((CARD_LEFT, LIST_TOP, CARD_RIGHT, list_bottom), fill=BG_CARD, outline=BORDER_OUTER, width=1)

    if not page_items:
        _draw_centered_text(
            draw,
            (CARD_LEFT, LIST_TOP, CARD_RIGHT, list_bottom),
            '当前暂无在线玩家',
            font_path,
            COLOR_SUB,
        )
    else:
        for index, player in enumerate(page_items):
            y0 = LIST_TOP + index * ROW_H
            row_bg = BG_CARD if index % 2 == 0 else BG_MAIN
            draw.rectangle((CARD_LEFT + 1, y0, CARD_RIGHT - 1, y0 + ROW_H - 1), fill=row_bg)

            tier_label = str(player.get('tier') or '').strip()
            tier_key = str(player.get('tier_key') or '').strip().lower()
            if not tier_label:
                tier_label = '未定档'
                if not tier_key:
                    tier_key = 'undetermined'
            tier_color = colors.get(tier_key, '') if tier_key else ''
            if not tier_color:
                tier_color = colors.get('undetermined', '#d8d8d8') if tier_key == 'undetermined' else COLOR_MUTED

            # 左侧难度色条
            stripe_color = tier_color
            draw.rectangle((CARD_LEFT, y0, CARD_LEFT + STRIPE_W - 1, y0 + ROW_H - 1), fill=stripe_color)

            # 右上角 Tier 标签（自右向左自适应宽度，常规 ohT0 / T20 对齐 145px）
            tier_right = CARD_RIGHT - 20
            tier_min_left = tier_right - 145
            tier_left = tier_min_left
            if tier_label:
                tw = _text_size(draw, tier_label, font_tier)[0]
                tier_w = max(145, tw + 28)
                tier_left = tier_right - tier_w
                draw.rounded_rectangle(
                    (tier_left, y0 + 13, tier_right, y0 + 43),
                    radius=6,
                    fill=row_bg,
                    outline=tier_color,
                    width=2,
                )
                _draw_centered_text(draw, (tier_left, y0 + 13, tier_right, y0 + 43), tier_label, font_tier, tier_color)

            # 活动胶囊（带金 / 练习 / 推图）
            act_w = 106
            act_x2 = min(tier_min_left - 34, tier_left - 16)
            act_x1 = act_x2 - act_w
            act_box = (act_x1, y0 + 12, act_x2, y0 + 44)
            activity = player.get('activity', '练习')
            if activity == '带金':
                draw.rounded_rectangle(act_box, radius=16, fill=COLOR_GOLD)
                if _paste_berry(img, berry_icon_path, act_x1 + 17, y0 + 17, 18, 22):
                    _draw_centered_text(draw, (act_x1 + 36, y0 + 12, act_x2 - 8, y0 + 44), '带金', font_act, BG_MAIN)
                else:
                    _draw_centered_text(draw, act_box, '带金', font_act, BG_MAIN)
            elif activity == '推图':
                draw.rounded_rectangle(act_box, radius=16, fill=row_bg, outline=COLOR_PUSH_BORDER, width=1)
                _draw_push_icon(draw, act_x1 + 24, y0 + 28, 7, COLOR_PUSH_TEXT)
                _draw_centered_text(draw, (act_x1 + 37, y0 + 12, act_x2 - 8, y0 + 44), '推图', font_act, COLOR_PUSH_TEXT)
            else:
                draw.rounded_rectangle(act_box, radius=16, fill=row_bg, outline=COLOR_PRAC_BORDER, width=1)
                _draw_crosshair(draw, act_x1 + 24, y0 + 28, 8, COLOR_SUB, width=2)
                _draw_centered_text(draw, (act_x1 + 37, y0 + 12, act_x2 - 8, y0 + 44), '练习', font_act, COLOR_SUB)

            # 来源徽章（CN / GB）
            source = str(player.get('source') or 'CN').upper()
            src_box = (50, y0 + 14, 104, y0 + 40)
            if source == 'GB':
                draw.rounded_rectangle(src_box, radius=5, fill=COLOR_GB)
                _draw_centered_text(draw, src_box, 'GB', font_badge, '#ffffff')
            else:
                draw.rounded_rectangle(src_box, radius=5, fill=COLOR_GOLD)
                _draw_centered_text(draw, src_box, 'CN', font_badge, BG_MAIN)

            # 玩家名
            name_max_w = max(80, act_x1 - 116 - 14)
            name_text = _truncate_text(draw, player.get('name', '未知玩家'), font_name, name_max_w)
            draw.text((116, y0 + 11), name_text, font=font_name, fill=COLOR_WHITE)

            # 右侧进度（当前 / 总数 + 进度条）
            prog_cur = player.get('progress_current')
            prog_tot = player.get('progress_total')
            has_progress = isinstance(prog_cur, int) and isinstance(prog_tot, int) and prog_tot > 0
            right_limit = min(tier_left, tier_min_left) - 18
            if has_progress:
                bar_x1, bar_x2 = tier_min_left, tier_right - 1
                prog_text = f'{prog_cur} / {prog_tot}'
                _draw_centered_text(draw, (bar_x1, y0 + 52, bar_x2, y0 + 74), prog_text, font_prog, COLOR_MUTED)
                bar_y1, bar_y2 = y0 + 82, y0 + 87
                draw.rounded_rectangle((bar_x1, bar_y1, bar_x2, bar_y2), radius=2, fill=COLOR_TRACK)
                ratio = min(1.0, max(0.0, prog_cur / prog_tot))
                fill_w = max(4, int(round((bar_x2 - bar_x1) * ratio))) if prog_cur > 0 else 0
                if fill_w > 0:
                    draw.rounded_rectangle((bar_x1, bar_y1, bar_x1 + fill_w, bar_y2), radius=2, fill=COLOR_MUTED)

            # 第二行：地图路径（用 › 连接）
            path_text = str(player.get('path') or '').replace(' > ', ' › ')
            if not path_text:
                path_text = '未知地图'
            path_truncated = _truncate_text(draw, path_text, font_path, max(120, right_limit - 50))
            draw.text((50, y0 + 50), path_truncated, font=font_path, fill=COLOR_TEXT)

            # 第三行：挑战 / 推测挑战 或 房间
            challenge = str(player.get('challenge') or '').strip()
            room = str(player.get('room') or '').strip()
            if challenge:
                chal_lbl = str(player.get('challenge_label') or ('推测挑战' if source == 'CN' else '挑战'))
                draw.text((50, y0 + 86), chal_lbl, font=font_chal_lbl, fill=COLOR_MUTED)
                chal_val = _truncate_text(draw, challenge, font_chal_val, max(100, right_limit - 162))
                draw.text((162, y0 + 85), chal_val, font=font_chal_val, fill=COLOR_TEXT)
            elif room:
                draw.text((50, y0 + 86), '房间', font=font_chal_lbl, fill=COLOR_MUTED)
                room_val = _truncate_text(draw, room, font_chal_val, max(100, right_limit - 162))
                draw.text((162, y0 + 85), room_val, font=font_chal_val, fill=COLOR_TEXT)

            # 行底分割线
            if index < len(page_items) - 1:
                draw.line((CARD_LEFT + STRIPE_W, y0 + ROW_H - 1, CARD_RIGHT - 1, y0 + ROW_H - 1), fill=BORDER_ROW, width=1)

    # 4. Footer
    y_foot = list_bottom + 20
    foot_left = '两站练习、带金玩家 · Tier 优先使用 CN 定档' if include_gb else '仅 CN 金榜在线玩家'
    draw.text((34, y_foot), foot_left, font=font_foot, fill=COLOR_MUTED)
    page_note = f'第 {page}/{pages} 页'
    pw = _text_size(draw, page_note, font_foot)[0]
    draw.text((CARD_RIGHT - 10 - pw, y_foot), page_note, font=font_foot, fill=COLOR_MUTED)

    cmd = '.clst online all' if include_gb else '.clst online'
    if pages > 1:
        next_page = page + 1 if page < pages else 1
        foot_tip = f'共 {total} 人 · 使用 {cmd} 页码 翻页，例如 {cmd} {next_page}'
    else:
        foot_tip = f'共 {total} 人 · 使用 {cmd} help 查看帮助'
    draw.text((34, y_foot + 30), foot_tip, font=font_foot, fill=COLOR_MUTED)

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()
