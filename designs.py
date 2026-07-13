"""designs.py — うちのこレター 8テンプレートのレンダリング。

  letter    びんせん（罫線 + マスキングテープ写真）
  polaroid  ポラロイド（パステル背景 + 傾き）
  postcard  ポストカード裏面（切手=写真 + 消印）
  newspaper うちのこ新聞（見出し + 記事組み）
  award     ひょうしょうじょう（金枠 + 肉球印）
  bubble    まんが吹き出し（写真全面 + コミック）
  star      ほしぞらレター（月みたいな写真 + 星空）
  cafe      レトロ喫茶（クリーム看板 + 楕円写真）
"""
import datetime
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pilmoji import Pilmoji

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

_here = os.path.dirname(os.path.abspath(__file__))

FONT_PATHS = [
    os.path.join(_here, 'fonts', 'ZenMaruGothic-Bold.ttf'),
    os.path.join(_here, 'fonts', 'ZenMaruGothic-Medium.ttf'),
    '/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc',
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/System/Library/Fonts/AppleSDGothicNeo.ttc',
]

W = 1080


# ══════════════════════ 基本ユーティリティ ══════════════════════

def load_font(size):
    for path in FONT_PATHS:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def crop_square(img, size):
    w, h = img.size
    s = min(w, h)
    img = img.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
    return img.resize((size, size), Image.LANCZOS)


def crop_ratio(img, tw, th):
    w, h = img.size
    target = tw / th
    if w / h > target:
        nw = int(h * target)
        x = (w - nw) // 2
        img = img.crop((x, 0, x + nw, h))
    else:
        nh = int(w / target)
        y = (h - nh) // 2
        img = img.crop((0, y, w, y + nh))
    return img.resize((tw, th), Image.LANCZOS)


def composite(img, layer):
    return Image.alpha_composite(img.convert('RGBA'), layer).convert('RGB')


def new_layer(size=None):
    return Image.new('RGBA', size or (W, W), (0, 0, 0, 0))


def grain(img, sigma=24, alpha=0.05):
    noise = Image.effect_noise(img.size, sigma)
    return Image.blend(img, Image.merge('RGB', [noise] * 3), alpha=alpha)


def v_gradient(size, top, bottom):
    img = Image.new('RGB', size)
    d = ImageDraw.Draw(img)
    h = size[1]
    for y in range(h):
        t = y / h
        d.line([(0, y), (size[0], y)],
               fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return img


def text_w(font, s):
    bbox = font.getbbox(s)
    return bbox[2] - bbox[0]


def line_h(font):
    bbox = font.getbbox('あんぱんAg犬')
    return bbox[3] - bbox[1]


def wrap_text(font, text, max_w):
    lines, cur = [], ''
    for word in text.split(' '):
        sep = ' ' if cur else ''
        if text_w(font, cur + sep + word) <= max_w:
            cur += sep + word
        else:
            if cur:
                lines.append(cur)
                cur = ''
            for ch in word:
                if text_w(font, cur + ch) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
    if cur:
        lines.append(cur)
    # 簡易禁則処理: 行頭の句読点類は前の行末に送る
    PUNCT = '。、！？…」』）ーょゃゅっ'
    for i in range(1, len(lines)):
        while lines[i] and lines[i][0] in PUNCT:
            lines[i - 1] += lines[i][0]
            lines[i] = lines[i][1:]
    lines = [ln for ln in lines if ln]
    return lines or [text]


def fit_lines(text, max_w, base_size, max_lines, min_size=24):
    size = base_size
    while size > min_size:
        font = load_font(size)
        if len(wrap_text(font, text, max_w)) <= max_lines:
            return font, wrap_text(font, text, max_w)
        size -= 3
    font = load_font(min_size)
    return font, wrap_text(font, text, max_w)[:max_lines]


def draw_lines(img, lines, font, cx, y_top, fill, gap=14,
               align='center', x_left=0, shadow=None, shadow_off=(2, 2),
               outline=None, outline_w=2):
    lh = line_h(font) + gap
    with Pilmoji(img) as p:
        y = y_top
        for line in lines:
            lw = text_w(font, line)
            x = (cx - lw // 2) if align == 'center' else x_left
            if outline:
                for dx, dy in ((-outline_w, 0), (outline_w, 0), (0, -outline_w), (0, outline_w),
                               (-outline_w, -outline_w), (outline_w, outline_w),
                               (-outline_w, outline_w), (outline_w, -outline_w)):
                    p.text((x + dx, y + dy), line, font=font, fill=outline)
            if shadow:
                p.text((x + shadow_off[0], y + shadow_off[1]), line, font=font, fill=shadow)
            p.text((x, y), line, font=font, fill=fill)
            y += lh
    return y_top + lh * len(lines) - gap


def glow_lines(img, lines, font, cx, y_top, color, radii, gap=14):
    layer = new_layer(img.size)
    d = ImageDraw.Draw(layer)
    lh = line_h(font) + gap
    y = y_top
    for line in lines:
        d.text((cx - text_w(font, line) // 2, y), line, font=font, fill=(*color, 190))
        y += lh
    rgba = img.convert('RGBA')
    for r in radii:
        rgba = Image.alpha_composite(rgba, layer.filter(ImageFilter.GaussianBlur(r)))
    return rgba.convert('RGB')


def spaced_text(img, s, y, font, fill_rgba, spacing=6, cx=W // 2):
    layer = new_layer(img.size)
    d = ImageDraw.Draw(layer)
    widths = [max(text_w(font, ch), 1) for ch in s]
    total = sum(widths) + spacing * max(len(s) - 1, 0)
    x = cx - total // 2
    for ch, cw in zip(s, widths):
        d.text((x, y), ch, font=font, fill=fill_rgba)
        x += cw + spacing
    return composite(img, layer)


def paw(d, x, y, s, fill):
    """肉球マーク。(x,y)=中心, s=大きさ"""
    d.ellipse([x - s * 0.62, y - s * 0.1, x + s * 0.62, y + s * 0.85], fill=fill)  # パッド
    for i, (dx, dy) in enumerate(((-0.72, -0.45), (-0.26, -0.72), (0.26, -0.72), (0.72, -0.45))):
        r = s * 0.26
        d.ellipse([x + dx * s - r, y + dy * s - r, x + dx * s + r, y + dy * s + r], fill=fill)


# ══════════════════════ 1. LETTER — びんせん ══════════════════════

def render_letter(photo, letter, name):
    img = Image.new('RGB', (W, W), (252, 248, 238))
    img = grain(img, 18, 0.03)
    d = ImageDraw.Draw(img)
    d.rectangle([26, 26, W - 26, W - 26], outline=(206, 184, 150), width=2)
    d.rectangle([36, 36, W - 36, W - 36], outline=(226, 208, 178), width=1)

    # 写真 + マスキングテープ
    pic = crop_square(photo, 380)
    base = img.convert('RGBA')
    base.paste(pic, (350, 92))
    tape = new_layer((240, 70))
    ImageDraw.Draw(tape).rectangle([0, 0, 239, 69], fill=(255, 190, 120, 150))
    base.alpha_composite(tape.rotate(24, expand=True), (280, 52))
    base.alpha_composite(tape.rotate(-24, expand=True), (620, 52))
    img = base.convert('RGB')
    d = ImageDraw.Draw(img)
    d.rectangle([350, 92, 730, 472], outline=(220, 205, 180), width=1)

    img = spaced_text(img, 'Dear My Family', 512, load_font(28), (170, 140, 100, 255), spacing=3)

    # 罫線と本文
    font, lines = fit_lines(letter, 800, 42, 6, min_size=26)
    lh = max(line_h(font) + 22, 64)
    y0 = 596
    d = ImageDraw.Draw(img)
    for i in range(6):
        ry = y0 + i * lh + line_h(font) + 8
        if ry > W - 80:
            break
        d.line([(140, ry), (W - 140, ry)], fill=(216, 200, 172), width=1)
    with Pilmoji(img) as p:
        y = y0
        for line in lines:
            p.text((140, y), line, font=font, fill=(96, 72, 48))
            y += lh

    layer = new_layer()
    ld = ImageDraw.Draw(layer)
    paw(ld, 90, 100, 26, (236, 190, 150, 160))
    paw(ld, W - 92, W - 108, 26, (236, 190, 150, 160))
    return composite(img, layer)


# ══════════════════════ 2. POLAROID — ポラロイド ══════════════════════

def render_polaroid(photo, letter, name):
    img = v_gradient((W, W), (224, 240, 230), (255, 242, 224))
    deco = new_layer()
    dd = ImageDraw.Draw(deco)
    rng = random.Random(5)
    for _ in range(22):
        x, y = rng.randint(20, W - 20), rng.randint(20, W - 20)
        r = rng.randint(3, 8)
        dd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rng.randint(50, 100)))
    for _ in range(5):
        paw(dd, rng.randint(60, W - 60), rng.randint(60, W - 60),
            rng.randint(12, 20), (255, 176, 130, rng.randint(60, 110)))
    img = composite(img, deco)

    pw, ph = 780, 990
    pol = Image.new('RGBA', (pw, ph), (255, 255, 255, 255))
    pol.paste(crop_square(photo, 700), (40, 40))
    pd = ImageDraw.Draw(pol)
    pd.rectangle([40, 40, 740, 740], outline=(228, 222, 214, 255), width=1)
    font, lines = fit_lines(letter, 660, 40, 4, min_size=26)
    lh = line_h(font) + 10
    ty = 766 + max(0, (206 - (lh * len(lines) - 10)) // 2)
    with Pilmoji(pol) as p:
        y = ty
        for line in lines:
            lw = text_w(font, line)
            p.text(((pw - lw) // 2, y), line, font=font, fill=(120, 94, 66))
            y += lh
    paw(pd, 724, 776, 15, (255, 150, 150, 220))

    rot = pol.rotate(-2.5, expand=True, resample=Image.BICUBIC)
    shadow = Image.new('RGBA', rot.size, (0, 0, 0, 0))
    alpha = rot.split()[3].point(lambda a: min(a, 100))
    shadow.paste((90, 70, 40, 100), (0, 0), alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    base = img.convert('RGBA')
    ox, oy = (W - rot.width) // 2, (W - rot.height) // 2 + 4
    base.alpha_composite(shadow, (ox + 12, oy + 20))
    base.alpha_composite(rot, (ox, oy))
    return base.convert('RGB')


# ══════════════════════ 3. POSTCARD — ポストカード ══════════════════════

def render_postcard(photo, letter, name):
    img = Image.new('RGB', (W, W), (250, 247, 240))
    img = grain(img, 16, 0.03)
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, W - 30, W - 30], outline=(180, 170, 155), width=2)

    img = spaced_text(img, 'P O S T   C A R D', 66, load_font(34), (60, 70, 110, 255), spacing=8)
    d = ImageDraw.Draw(img)
    d.line([(360, 130), (720, 130)], fill=(60, 70, 110), width=2)

    # 切手（写真入り・目打ち風の縁）
    sx, sy, sw, sh = 790, 170, 200, 250
    stamp_pic = crop_ratio(photo, sw - 24, sh - 24)
    base = img.convert('RGBA')
    stamp = Image.new('RGBA', (sw, sh), (255, 255, 255, 255))
    stamp.paste(stamp_pic, (12, 12))
    ImageDraw.Draw(stamp).rectangle([12, 12, sw - 12, sh - 12], outline=(150, 140, 120, 255), width=1)
    base.alpha_composite(stamp, (sx, sy))
    d = ImageDraw.Draw(base)
    for i in range(0, sw + 1, 20):  # 目打ち（パンチ穴）
        d.ellipse([sx + i - 6, sy - 6, sx + i + 6, sy + 6], fill=(250, 247, 240, 255))
        d.ellipse([sx + i - 6, sy + sh - 6, sx + i + 6, sy + sh + 6], fill=(250, 247, 240, 255))
    for j in range(0, sh + 1, 20):
        d.ellipse([sx - 6, sy + j - 6, sx + 6, sy + j + 6], fill=(250, 247, 240, 255))
        d.ellipse([sx + sw - 6, sy + j - 6, sx + sw + 6, sy + j + 6], fill=(250, 247, 240, 255))
    img = base.convert('RGB')

    # 消印
    pm = new_layer()
    pd = ImageDraw.Draw(pm)
    pd.ellipse([700, 130, 850, 280], outline=(120, 110, 100, 200), width=3)
    pd.ellipse([716, 146, 834, 264], outline=(120, 110, 100, 140), width=1)
    f20 = load_font(20)
    pd.text((738, 180), 'UCHINOKO', font=f20, fill=(120, 110, 100, 210))
    pd.text((752, 208), 'POST', font=f20, fill=(120, 110, 100, 210))
    for k in range(3):
        pd.arc([600 - k * 30, 150, 900 - k * 30, 300], 200, 250, fill=(120, 110, 100, 130), width=2)
    img = composite(img, pm)

    # 本文（左側）
    font, lines = fit_lines(letter, 560, 38, 7)
    with Pilmoji(img) as p:
        y = 300
        for line in lines:
            p.text((100, y), line, font=font, fill=(70, 66, 60))
            y += line_h(font) + 16

    # 宛先欄（右下）
    d = ImageDraw.Draw(img)
    for i, ly in enumerate((760, 840, 920)):
        d.line([(620, ly), (W - 80, ly)], fill=(170, 160, 145), width=2)
    d.text((630, 706), 'To. だいすきな かぞくへ', font=load_font(32), fill=(90, 86, 78))
    layer = new_layer()
    paw(ImageDraw.Draw(layer), 96, W - 110, 24, (200, 120, 90, 150))
    return composite(img, layer)


# ══════════════════════ 4. NEWSPAPER — うちのこ新聞 ══════════════════════

def render_newspaper(photo, letter, name):
    img = Image.new('RGB', (W, W), (243, 240, 230))
    img = grain(img, 22, 0.05)
    ink = (32, 30, 28)
    d = ImageDraw.Draw(img)

    f_mast = load_font(78)
    t = 'うちのこ新聞'
    d.text(((W - text_w(f_mast, t)) // 2, 46), t, font=f_mast, fill=ink)
    d.line([(60, 150), (W - 60, 150)], fill=ink, width=4)
    d.line([(60, 160), (W - 60, 160)], fill=ink, width=1)
    f22 = load_font(22)
    today = datetime.date.today()
    wd = '月火水木金土日'[today.weekday()]
    sub = f'{today.year}年{today.month}月{today.day}日（{wd}）　特別号　発行：うちのこ通信社'
    d.text(((W - text_w(f22, sub)) // 2, 174), sub, font=f22, fill=(90, 86, 80))

    # 見出し
    headline = f'{name}さん、本日もかわいさ更新'
    f_head, head_lines = fit_lines(headline, 940, 56, 2)
    y = 226
    for line in head_lines:
        d.text(((W - text_w(f_head, line)) // 2, y), line, font=f_head, fill=ink)
        y += line_h(f_head) + 8
    d.line([(60, y + 8), (W - 60, y + 8)], fill=ink, width=2)

    # 写真（左・モノクロ風） + 記事（右）
    top = y + 34
    pic = crop_square(photo, 430)
    g = pic.convert('L')
    pic = Image.blend(g.convert('RGB'), pic, 0.25)
    img.paste(pic, (70, top))
    d = ImageDraw.Draw(img)
    d.rectangle([70, top, 500, top + 430], outline=ink, width=3)
    cap = '【写真】きょうのようす＝本紙特派員撮影'
    f20 = load_font(20)
    d.text((70, top + 442), cap, font=f20, fill=(90, 86, 80))

    body = f'　{name}さんから、かぞくへ宛てた心あたたまる手紙が届いた。全文は以下の通り。「{letter}」'
    font, lines = fit_lines(body, 460, 30, 14, min_size=22)
    with Pilmoji(img) as p:
        yy = top
        for line in lines:
            p.text((540, yy), line, font=font, fill=(50, 48, 44))
            yy += line_h(font) + 12

    d.line([(60, W - 74), (W - 60, W - 74)], fill=ink, width=2)
    foot = '毎日発行・購読料は なでなで1回'
    d.text(((W - text_w(f22, foot)) // 2, W - 58), foot, font=f22, fill=(90, 86, 80))
    return img


# ══════════════════════ 5. AWARD — ひょうしょうじょう ══════════════════════

def render_award(photo, letter, name):
    gold = (190, 150, 60)
    img = Image.new('RGB', (W, W), (252, 249, 240))
    img = grain(img, 16, 0.03)
    d = ImageDraw.Draw(img)
    d.rectangle([36, 36, W - 36, W - 36], outline=gold, width=6)
    d.rectangle([54, 54, W - 54, W - 54], outline=(216, 190, 130), width=2)
    for cx, cy in ((36, 36), (W - 36, 36), (36, W - 36), (W - 36, W - 36)):
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(252, 249, 240), outline=gold, width=3)

    f_title = load_font(76)
    t = 'ひょうしょうじょう'
    d.text(((W - text_w(f_title, t)) // 2, 92), t, font=f_title, fill=(120, 90, 30))
    f_name = load_font(50)
    t2 = f'{name} どの'
    d.text(((W - text_w(f_name, t2)) // 2, 226), t2, font=f_name, fill=(60, 50, 36))

    # 円形写真 + 金リング + リボン
    pr = 132
    pcx, pcy = W // 2, 452
    pic = crop_square(photo, pr * 2)
    mask = Image.new('L', (pr * 2, pr * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, pr * 2, pr * 2], fill=255)
    base = img.convert('RGBA')
    base.paste(pic, (pcx - pr, pcy - pr), mask)
    bd = ImageDraw.Draw(base)
    bd.ellipse([pcx - pr - 8, pcy - pr - 8, pcx + pr + 8, pcy + pr + 8], outline=(*gold, 255), width=6)
    bd.polygon([(pcx - 46, pcy + pr + 2), (pcx - 24, pcy + pr + 74), (pcx - 2, pcy + pr + 2)],
               fill=(196, 60, 60, 255))
    bd.polygon([(pcx + 46, pcy + pr + 2), (pcx + 24, pcy + pr + 74), (pcx + 2, pcy + pr + 2)],
               fill=(226, 90, 80, 255))
    img = base.convert('RGB')

    font, lines = fit_lines('あなたはかぞくに たくさんのしあわせを とどけてくれました。よってここに表彰します。　' + letter,
                            700, 32, 6, min_size=22)
    y_end = draw_lines(img, lines, font, W // 2, 646, fill=(70, 60, 44), gap=12)

    d = ImageDraw.Draw(img)
    f26 = load_font(26)
    today = datetime.date.today()
    t3 = f'{today.year}年{today.month}月{today.day}日　うちのこ表彰委員会'
    d.text(((W - text_w(f26, t3)) // 2, min(y_end + 30, W - 116)), t3, font=f26, fill=(90, 78, 58))
    seal = new_layer()
    sd = ImageDraw.Draw(seal)
    sd.ellipse([W - 188, W - 204, W - 104, W - 120], outline=(190, 40, 40, 220), width=4)
    paw(sd, W - 146, W - 176, 20, (190, 40, 40, 220))
    return composite(img, seal)


# ══════════════════════ 6. BUBBLE — まんが吹き出し ══════════════════════

def render_bubble(photo, letter, name):
    img = crop_square(photo, W)
    if HAS_NUMPY:
        arr = np.array(img).astype(float)
        arr = (arr - 128) * 1.08 + 132
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    # ハーフトーンドット（左上）
    dots = new_layer()
    dd = ImageDraw.Draw(dots)
    for gy in range(0, 300, 26):
        for gx in range(0, 300 - gy, 26):
            r = max(1, int(5 * (1 - (gx + gy) / 300)))
            dd.ellipse([gx + 30 - r, gy + 30 - r, gx + 30 + r, gy + 30 + r], fill=(20, 20, 20, 150))
    img = composite(img, dots)

    # 吹き出し
    bubble = new_layer()
    bd = ImageDraw.Draw(bubble)
    bx0, by0, bx1, by1 = 56, 560, W - 56, 992
    bd.rounded_rectangle([bx0, by0, bx1, by1], radius=44, fill=(255, 255, 255, 246),
                         outline=(20, 20, 20, 255), width=6)
    bd.polygon([(330, by0 + 6), (250, by0 - 110), (450, by0 + 6)], fill=(255, 255, 255, 246))
    bd.line([(330, by0), (250, by0 - 110)], fill=(20, 20, 20, 255), width=6)
    bd.line([(250, by0 - 110), (450, by0)], fill=(20, 20, 20, 255), width=6)
    img = composite(img, bubble)

    font, lines = fit_lines(letter, 840, 44, 5, min_size=26)
    lh = line_h(font) + 14
    ty = by0 + ((by1 - by0) - (lh * len(lines) - 14)) // 2
    draw_lines(img, lines, font, W // 2, ty, fill=(24, 24, 24), gap=14)

    # 集中線バースト + ひとこと
    burst = new_layer()
    sd = ImageDraw.Draw(burst)
    bcx, bcy = W - 170, 150
    pts = []
    for i in range(16):
        ang = math.pi * 2 * i / 16
        r = 92 if i % 2 == 0 else 58
        pts.append((bcx + r * math.cos(ang), bcy + r * math.sin(ang)))
    sd.polygon(pts, fill=(255, 224, 60, 240), outline=(20, 20, 20, 255))
    f30 = load_font(34)
    sd.text((bcx - text_w(f30, 'すき！') // 2, bcy - 22), 'すき！', font=f30, fill=(20, 20, 20, 255))
    return composite(img, burst)


# ══════════════════════ 7. STAR — ほしぞらレター ══════════════════════

def render_star(photo, letter, name):
    img = v_gradient((W, W), (12, 14, 40), (44, 30, 70))
    stars = new_layer()
    sd = ImageDraw.Draw(stars)
    rng = random.Random(21)
    for _ in range(170):
        x, y = rng.randint(0, W - 1), rng.randint(0, W - 1)
        r = rng.choices([0, 1, 2], weights=[7, 2, 1])[0]
        a = rng.randint(100, 255)
        if r == 0:
            sd.point((x, y), fill=(255, 255, 255, a))
        else:
            sd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 250, a))
    x0, y0 = 120, 180
    sd.line([(x0, y0), (x0 + 200, y0 + 34)], fill=(255, 255, 255, 150), width=1)
    img = composite(img, stars)

    # 月みたいな丸写真
    pr = 185
    pcx, pcy = W // 2, 316
    halo = new_layer()
    ImageDraw.Draw(halo).ellipse([pcx - pr - 20, pcy - pr - 20, pcx + pr + 20, pcy + pr + 20],
                                 outline=(255, 226, 150, 200), width=14)
    img = composite(img, halo.filter(ImageFilter.GaussianBlur(18)))
    pic = crop_square(photo, pr * 2)
    mask = Image.new('L', (pr * 2, pr * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, pr * 2, pr * 2], fill=255)
    base = img.convert('RGBA')
    base.paste(pic, (pcx - pr, pcy - pr), mask)
    bd = ImageDraw.Draw(base)
    bd.ellipse([pcx - pr - 4, pcy - pr - 4, pcx + pr + 4, pcy + pr + 4],
               outline=(255, 236, 180, 220), width=3)
    img = base.convert('RGB')

    # 星座風の飾り
    deco = new_layer()
    dd = ImageDraw.Draw(deco)
    pts = [(200, 560), (260, 520), (330, 556), (390, 512)]
    for i in range(len(pts) - 1):
        dd.line([pts[i], pts[i + 1]], fill=(200, 210, 255, 130), width=1)
    for (px, py) in pts:
        dd.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(255, 255, 255, 220))
    img = composite(img, deco)

    font, lines = fit_lines(letter, 820, 42, 5, min_size=28)
    img = glow_lines(img, lines, font, W // 2, 600, (150, 150, 255), [10, 22])
    draw_lines(img, lines, font, W // 2, 600, fill=(240, 240, 255), gap=16)

    img = spaced_text(img, 'おなじ そらの したで', W - 96, load_font(26), (210, 210, 240, 190), spacing=5)
    return img


# ══════════════════════ 8. CAFE — レトロ喫茶 ══════════════════════

def render_cafe(photo, letter, name):
    green = (26, 60, 46)
    cream = (247, 240, 224)
    brown = (92, 62, 36)
    img = Image.new('RGB', (W, W), green)
    img = grain(img, 20, 0.05)

    panel = new_layer()
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle([64, 64, W - 64, W - 64], radius=28, fill=(*cream, 255))
    # スカラップ（縁の半円飾り）
    for x in range(100, W - 100, 56):
        pd.ellipse([x, 46, x + 40, 86], fill=(*cream, 255))
        pd.ellipse([x, W - 86, x + 40, W - 46], fill=(*cream, 255))
    img = composite(img, panel)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([88, 88, W - 88, W - 88], radius=20, outline=(200, 170, 120), width=2)

    f_head = load_font(30)
    img = spaced_text(img, "CAFÉ  UCHINOKO", 116, f_head, (*brown, 255), spacing=6)
    f_sub = load_font(44)
    t = '— 本日のスペシャル —'
    d = ImageDraw.Draw(img)
    d.text(((W - text_w(f_sub, t)) // 2, 162), t, font=f_sub, fill=brown)

    # 楕円写真 + 二重リング
    ew, eh = 470, 520
    ex, ey = (W - ew) // 2, 228
    pic = crop_ratio(photo, ew, eh)
    mask = Image.new('L', (ew, eh), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, ew, eh], fill=255)
    base = img.convert('RGBA')
    base.paste(pic, (ex, ey), mask)
    bd = ImageDraw.Draw(base)
    bd.ellipse([ex - 6, ey - 6, ex + ew + 6, ey + eh + 6], outline=(146, 104, 60, 255), width=5)
    bd.ellipse([ex - 16, ey - 16, ex + ew + 16, ey + eh + 16], outline=(196, 164, 116, 180), width=2)
    img = base.convert('RGB')

    # ダイヤ飾り
    dv = new_layer()
    dd = ImageDraw.Draw(dv)
    yd = 796
    for i, dx in enumerate((-60, 0, 60)):
        s = 9 if i == 1 else 6
        dd.polygon([(W // 2 + dx, yd - s), (W // 2 + dx + s, yd), (W // 2 + dx, yd + s), (W // 2 + dx - s, yd)],
                   fill=(196, 150, 60, 220))
    img = composite(img, dv)

    font, lines = fit_lines(letter, 800, 34, 4, min_size=22)
    draw_lines(img, lines, font, W // 2, 822, fill=brown, gap=8)
    return img


# ══════════════════════ ディスパッチ ══════════════════════

TEMPLATES = {
    'letter': render_letter,
    'polaroid': render_polaroid,
    'postcard': render_postcard,
    'newspaper': render_newspaper,
    'award': render_award,
    'bubble': render_bubble,
    'star': render_star,
    'cafe': render_cafe,
}


def build_image(image_file, letter, name, template_name):
    photo = Image.open(image_file).convert('RGB')
    # 改行・連続空白はレイアウト崩れ（行の重なり）の原因になるため正規化する
    letter = ' '.join(letter.split())
    renderer = TEMPLATES.get(template_name, render_letter)
    return renderer(photo, letter, name)
