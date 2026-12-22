"""PRISM 稜鏡｜紫藍霓虹簡報引擎。
App 生成的提案簡報、示範簡報、期末簡報都用這一支，確保品牌整體一致。

用法：build_deck(spec, out_path)
spec = {"label": 頁尾文字, "slides": [ {"type": "cover"|"section"|"bullets"|"cards"|"timeline"|"table"|"gallery"|"closing", ...} ]}
"""
import os, math, random
from lxml import etree
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.join(HERE, "assets")
os.makedirs(ASSET, exist_ok=True)

C = {
    "space": "0B0A1F", "indigo": "17153B", "violet": "7C5CFF", "blue": "3D7BFF",
    "cyan": "22D3EE", "magenta": "F042C8", "lilac": "C9C3FF", "white": "FFFFFF",
}
GRAD = ["3D7BFF", "7C5CFF", "F042C8"]
FONT = "PingFang TC"
IN = 914400
W_IN, H_IN = 13.333, 7.5


def rgb(h): return RGBColor.from_string(h)


# ---------- 背景光影（PIL 生成） ----------
def make_bg(kind="content"):
    path = os.path.join(ASSET, f"bg_{kind}_{C['space']}{C['violet']}{C['blue']}.png")  # 依色票快取
    if os.path.exists(path):
        return path
    from PIL import Image, ImageDraw, ImageFilter
    Wp, Hp = 1920, 1080
    t = lambda k: tuple(int(C[k][i:i + 2], 16) for i in (0, 2, 4))  # 背景跟著色票走
    V, M, B, CY = t("violet"), t("magenta"), t("blue"), t("cyan")
    base = Image.new("RGB", (Wp, Hp), "#" + C["space"])
    glow = Image.new("RGB", (Wp, Hp), (0, 0, 0))
    d = ImageDraw.Draw(glow)
    blobs = {
        "cover": [((1500, 250), 520, V), ((1750, 900), 420, M), ((350, 1000), 480, B)],
        "content": [((1800, 80), 420, V), ((100, 1050), 380, B)],
        "section": [((1400, 540), 600, V), ((1850, 200), 300, M)],
        "closing": [((960, 1100), 700, V), ((300, 100), 300, CY), ((1650, 150), 320, M)],
    }[kind]
    for (cx, cy), r, col in blobs:
        for k in range(30, 0, -1):
            rr = r * k / 30; a = (30 - k + 1) / 30
            c = tuple(int(v * a * 0.55) for v in col)
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=c)
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    import numpy as np
    img = Image.fromarray(np.clip(np.asarray(base, dtype="int16") + np.asarray(glow, dtype="int16"), 0, 255).astype("uint8"))
    # 透視網格地面
    g = Image.new("RGBA", (Wp, Hp), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
    hy = int(Hp * (0.62 if kind in ("cover", "closing") else 0.82))
    vx = Wp * (0.68 if kind == "cover" else 0.5)
    alpha = 46 if kind in ("cover", "closing") else 26
    for i in range(-14, 15):
        gd.line([(vx, hy), (vx + i * 260, Hp)], fill=V + (alpha,), width=1)
    y = hy; step = 8
    while y < Hp:
        gd.line([(0, y), (Wp, y)], fill=B + (alpha,), width=1); step *= 1.35; y += step
    img = Image.alpha_composite(img.convert("RGBA"), g)
    img.convert("RGB").save(path)
    return path


# ---------- XML 小工具：透明度、光暈、漸層 ----------
def _spPr(shape): return shape._element.spPr


def set_alpha(shape, alpha):
    sf = _spPr(shape).find(qn("a:solidFill"))
    if sf is not None and len(sf):
        a = etree.SubElement(sf[0], qn("a:alpha")); a.set("val", str(int(alpha * 100000)))


def add_glow(shape, color="7C5CFF", rad_pt=10, alpha=0.6):
    sp = _spPr(shape)
    eff = sp.find(qn("a:effectLst"))
    if eff is None:
        eff = etree.SubElement(sp, qn("a:effectLst"))
    gl = etree.SubElement(eff, qn("a:glow")); gl.set("rad", str(int(rad_pt * 12700)))
    c = etree.SubElement(gl, qn("a:srgbClr")); c.set("val", color)
    a = etree.SubElement(c, qn("a:alpha")); a.set("val", str(int(alpha * 100000)))


def grad_fill(shape, stops=GRAD, angle=0):
    shape.fill.gradient(); shape.fill.gradient_angle = angle
    gs = shape.fill.gradient_stops
    # python-pptx 預設 2 個 stop；直接重寫 gsLst
    gsLst = _spPr(shape).find(qn("a:gradFill")).find(qn("a:gsLst"))
    for e in list(gsLst): gsLst.remove(e)
    for i, h in enumerate(stops):
        g = etree.SubElement(gsLst, qn("a:gs")); g.set("pos", str(int(i * 100000 / (len(stops) - 1))))
        c = etree.SubElement(g, qn("a:srgbClr")); c.set("val", h)


# ---------- 基本元件 ----------
class Deck:
    def __init__(self, label="", logo=None):
        self.p = Presentation(); self.p.slide_width, self.p.slide_height = Emu(int(W_IN * IN)), Emu(int(H_IN * IN))
        self.label = label; self.logo = logo if logo and os.path.exists(logo) else None

    def slide(self, bg="content"):
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(C["space"])
        s.shapes.add_picture(make_bg(bg), 0, 0, width=self.p.slide_width, height=self.p.slide_height)
        return s

    @staticmethod
    def E(v): return Emu(int(v * IN))

    def text(self, s, x, y, w, h, t, size=18, color="white", bold=False, align=PP_ALIGN.LEFT, spacing=0.45, anchor=MSO_ANCHOR.TOP):
        tb = s.shapes.add_textbox(self.E(x), self.E(y), self.E(w), self.E(h))
        tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(0)
        lines = t if isinstance(t, list) else str(t).split("\n")
        for i, ln in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = align; para.space_after = Pt(size * spacing)
            r = para.add_run(); r.text = ln
            r.font.size = Pt(size); r.font.bold = bold; r.font.name = FONT
            r.font.color.rgb = rgb(C.get(color, color))
        return tb

    def rect(self, s, x, y, w, h, fill="indigo", shape=MSO_SHAPE.RECTANGLE, alpha=None, line=None, glow=None):
        r = s.shapes.add_shape(shape, self.E(x), self.E(y), self.E(w), self.E(h))
        r.shadow.inherit = False
        if fill == "grad":
            grad_fill(r)
        else:
            r.fill.solid(); r.fill.fore_color.rgb = rgb(C.get(fill, fill))
            if alpha is not None: set_alpha(r, alpha)
        if line:
            r.line.color.rgb = rgb(C.get(line, line)); r.line.width = Pt(1)
        else:
            r.line.fill.background()
        if glow: add_glow(r, C.get(glow, glow))
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            r.adjustments[0] = min(0.12, 0.25 / max(h, 0.1))
        return r

    def bar(self, s, x, y, w=0.9, h=0.07):
        return self.rect(s, x, y, w, h, "grad", glow="violet")

    def node(self, s, x, y, d, color="cyan"):
        n = self.rect(s, x - d / 2, y - d / 2, d, d, color, MSO_SHAPE.OVAL, glow=color); return n

    def beam(self, s, x1, y1, x2, y2, color="violet", w=0.035):
        L = math.hypot(x2 - x1, y2 - y1); ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        b = self.rect(s, cx - L / 2, cy - w / 2, L, w, "grad" if color == "grad" else color, glow="violet" if color == "grad" else color)
        b.rotation = ang
        return b

    def picture(self, s, path, x, y, w=None, h=None, frame=True):
        if not path or not os.path.exists(path):
            return None
        kw = {}
        if w: kw["width"] = self.E(w)
        if h: kw["height"] = self.E(h)
        pic = s.shapes.add_picture(path, self.E(x), self.E(y), **kw)
        if frame:
            ln = pic.line; ln.color.rgb = rgb(C["violet"]); ln.width = Pt(1)
            sp = pic._element.spPr; eff = etree.SubElement(sp, qn("a:effectLst"))
            gl = etree.SubElement(eff, qn("a:glow")); gl.set("rad", str(14 * 12700))
            c = etree.SubElement(gl, qn("a:srgbClr")); c.set("val", C["violet"])
            a = etree.SubElement(c, qn("a:alpha")); a.set("val", "35000")
        return pic

    def head(self, s, kicker, title):
        self.bar(s, 0.6, 0.62)
        self.text(s, 0.6, 0.8, 9, 0.35, kicker.upper() if kicker.isascii() else kicker, 12, "cyan", True)
        self.text(s, 0.6, 1.15, 12.1, 0.9, title, 30, "white", True)
        self.footer(s)

    def footer(self, s):
        self.prism_mark(s, 0.6, 7.0, 0.22)
        self.text(s, 0.92, 6.98, 9, 0.3, self.label, 10, "lilac")
        self.logo_mark(s, 0.32)

    def logo_mark(self, s, h, x=None, y=None):
        """使用者上傳的 Logo：預設放右下角（置入性行銷）。"""
        if not self.logo:
            return
        from PIL import Image
        iw, ih = Image.open(self.logo).size; w = h * iw / ih
        self.picture(s, self.logo, (W_IN - 0.6 - w) if x is None else x, (6.95 if y is None else y), h=h, frame=False)

    def prism_mark(self, s, x, y, size):
        t = self.rect(s, x, y, size, size * 0.88, "grad", MSO_SHAPE.ISOSCELES_TRIANGLE, glow="violet")
        return t

    def notes(self, s, t):
        if t: s.notes_slide.notes_text_frame.text = t

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True); self.p.save(path); return path


# ---------- 版型 ----------
def L_cover(D, sl):
    s = D.slide("cover")
    img = sl.get("image")
    if img and os.path.exists(img):
        D.picture(s, img, 0, 0, w=W_IN, frame=False)
        D.rect(s, 0, 0, 6.6, H_IN, "space", alpha=0.55)
    else:
        D.beam(s, 5.6, 6.4, 8.6, 3.9, "white", 0.03)
        tri = D.rect(s, 8.3, 2.9, 1.9, 1.7, "indigo", MSO_SHAPE.ISOSCELES_TRIANGLE, alpha=0.6, line="violet", glow="violet")
        for (c, y2) in (("cyan", 1.2), ("violet", 2.2), ("magenta", 3.3)):
            D.beam(s, 9.9, 3.9, 13.4, y2, c, 0.03)
    D.bar(s, 0.8, 2.1, 1.1, 0.08)
    D.text(s, 0.8, 2.35, 6.4, 2.0, sl.get("title", ""), 40, "white", True, spacing=0.2)
    D.text(s, 0.8, 4.45, 6.0, 1.1, sl.get("subtitle", ""), 17, "lilac")
    D.prism_mark(s, 0.8, 6.35, 0.3)
    D.text(s, 1.22, 6.37, 9, 0.4, sl.get("meta", ""), 12, "lilac")
    if D.logo:
        D.logo_mark(s, 0.42, x=3.6, y=6.32)
    D.notes(s, sl.get("notes")); return s


def L_section(D, sl):
    s = D.slide("section")
    D.text(s, 0.8, 2.0, 4, 1.3, sl.get("no", ""), 72, "violet", True)
    D.text(s, 0.8, 3.45, 9, 1.0, sl.get("title", ""), 34, "white", True)
    D.text(s, 0.8, 4.45, 9, 0.8, sl.get("subtitle", ""), 16, "lilac")
    D.footer(s); D.notes(s, sl.get("notes")); return s


def L_bullets(D, sl):
    s = D.slide("content"); D.head(s, sl.get("kicker", ""), sl.get("title", ""))
    if sl.get("wide_image") and os.path.exists(sl["wide_image"]):
        from PIL import Image
        y = 2.2
        for b in sl.get("bullets", [])[:3]:
            D.node(s, 0.75, y + 0.17, 0.12, "cyan"); D.text(s, 1.05, y, 11.6, 0.5, b, 17, "white"); y += 0.58
        iw, ih = Image.open(sl["wide_image"]).size; h = 6.75 - (y + 0.15); w = min(12.1, h * iw / ih); h = w * ih / iw
        D.picture(s, sl["wide_image"], 0.6 + (12.1 - w) / 2, y + 0.15, w=w)
        D.notes(s, sl.get("notes")); return s
    img = sl.get("image"); has = img and os.path.exists(img)
    tw = 7.0 if has else 12.0; y = 2.35
    for b in sl.get("bullets", [])[:6]:
        D.node(s, 0.75, y + 0.19, 0.13, "cyan")
        D.text(s, 1.05, y, tw - 0.5, 0.9, b, 18, "white")
        y += 0.82 if len(b) < 34 or not has else 1.1
    if has:
        from PIL import Image
        iw, ih = Image.open(img).size; boxw, boxh = 4.6, 4.3
        w = boxw if iw / ih >= boxw / boxh else boxh * iw / ih
        D.picture(s, img, 8.15 + (boxw - w) / 2, 2.2, w=w)
    D.notes(s, sl.get("notes")); return s


def L_cards(D, sl):
    s = D.slide("content"); D.head(s, sl.get("kicker", ""), sl.get("title", ""))
    items = sl.get("items", [])[:4]; n = max(1, len(items)); gap = 0.3
    cw = (12.1 - gap * (n - 1)) / n; accent = ["cyan", "violet", "magenta", "blue"]
    for i, it in enumerate(items):
        h, body = (it if isinstance(it, (list, tuple)) else (it.get("title", ""), it.get("body", "")))
        x = 0.6 + i * (cw + gap)
        D.rect(s, x, 2.3, cw, 4.3, "indigo", MSO_SHAPE.ROUNDED_RECTANGLE, alpha=0.78, line="3A3478")
        D.rect(s, x + 0.35, 2.62, 0.55, 0.06, accent[i % 4], glow=accent[i % 4])
        D.text(s, x + 0.35, 2.85, cw - 0.7, 0.9, h, 20, "white", True)
        D.text(s, x + 0.35, 3.75, cw - 0.7, 2.8, body, 15, "lilac")
    D.notes(s, sl.get("notes")); return s


def L_timeline(D, sl):
    s = D.slide("content"); D.head(s, sl.get("kicker", ""), sl.get("title", ""))
    steps = sl.get("steps", []); n = len(steps); x0, x1, yl = 2.2, 11.1, 3.3
    D.beam(s, x0, yl, x1, yl, "grad", 0.04)
    cols = ["cyan", "violet", "magenta", "blue"]
    for i, it in enumerate(steps):
        h, body = it if isinstance(it, (list, tuple)) else (it.get("title", ""), it.get("body", ""))
        x = x0 + i * (x1 - x0) / max(1, n - 1)
        D.node(s, x, yl, 0.36, cols[i % 4])
        long = len(h) > 10  # 長標題縮字並把內文往下移，避免換行後疊字
        D.text(s, x - 1.6, 3.8, 3.2, 0.8 if long else 0.5, h, 17 if long else 20, "white", True, PP_ALIGN.CENTER)
        D.text(s, x - 1.6, 4.75 if long else 4.4, 3.2, 2.2, body, 15, "lilac", False, PP_ALIGN.CENTER)
    D.notes(s, sl.get("notes")); return s


def L_table(D, sl):
    s = D.slide("content"); D.head(s, sl.get("kicker", ""), sl.get("title", ""))
    rows = sl.get("rows", []); colw = sl.get("colw") or [12.1 / len(rows[0])] * len(rows[0])
    rh = 0.5; y = 2.2
    for r, row in enumerate(rows):
        x = 0.6
        for c, val in enumerate(row):
            if r == 0:
                D.rect(s, x, y, colw[c] - 0.04, rh - 0.05, "grad")
            else:
                D.rect(s, x, y, colw[c] - 0.04, rh - 0.05, "indigo", alpha=0.75 if r % 2 else 0.5)
            D.text(s, x + 0.12, y + 0.1, colw[c] - 0.25, rh, val, 13, "white", r == 0)
            x += colw[c]
        y += rh
    if sl.get("footnote"):
        D.text(s, 0.6, y + 0.25, 12.1, 0.8, sl["footnote"], 16, "cyan", True)
    D.notes(s, sl.get("notes")); return s


def L_gallery(D, sl):
    s = D.slide("content"); D.head(s, sl.get("kicker", ""), sl.get("title", ""))
    sw = sl.get("swatches", [])
    for i, (hx, lab) in enumerate(sw[:6]):
        dark = sum(int(hx[k:k + 2], 16) for k in (0, 2, 4)) < 120
        D.rect(s, 0.6, 2.2 + i * 0.68, 0.5, 0.5, hx, MSO_SHAPE.ROUNDED_RECTANGLE, glow=None if dark else hx, line="lilac" if dark else None)
        D.text(s, 1.25, 2.2 + i * 0.68, 2.4, 0.6, [f"#{hx}", lab], 10, "lilac", spacing=0.1)
    imgs = [p for p in sl.get("images", []) if p and p[0] and os.path.exists(p[0])]
    from PIL import Image
    slots = [(3.9, 2.15), (8.35, 2.15), (3.9, 4.55), (8.35, 4.55)]
    for (path, lab), (x, y) in zip(imgs, slots):
        iw, ih = Image.open(path).size; h = 2.0; w = min(4.2, h * iw / ih)
        D.picture(s, path, x, y, w=w)
        D.text(s, x, y + 2.05, 4.2, 0.3, lab, 10, "lilac")
    D.notes(s, sl.get("notes")); return s


def L_closing(D, sl):
    s = D.slide("closing")
    D.text(s, 0.8, 1.0, 11.5, 0.9, sl.get("title", ""), 34, "white", True)
    cols = sl.get("columns")
    if cols:
        for i, (h, lines) in enumerate(cols[:2]):
            x = 0.8 + i * 6.1
            D.text(s, x, 2.1, 5.7, 0.5, h, 18, "cyan", True)
            D.text(s, x, 2.7, 5.7, 3.0, lines, 15, "lilac")
    else:
        D.text(s, 0.8, 2.2, 11, 2.8, sl.get("body", ""), 18, "lilac")
    if sl.get("punch"):
        D.bar(s, 0.8, 5.75, 1.0, 0.07)
        D.text(s, 0.8, 5.95, 11.5, 0.7, sl["punch"], 26, "white", True)
    D.prism_mark(s, 12.2, 6.75, 0.35)
    D.notes(s, sl.get("notes")); return s


LAYOUTS = {"cover": L_cover, "section": L_section, "bullets": L_bullets, "cards": L_cards,
           "timeline": L_timeline, "table": L_table, "gallery": L_gallery, "closing": L_closing}


def build_deck(spec, out):
    D = Deck(spec.get("label", "PRISM 稜鏡｜提案識別小幫手"), spec.get("logo"))
    for sl in spec["slides"]:
        LAYOUTS.get(sl.get("type", "bullets"), L_bullets)(D, sl)
    if spec.get("page_numbers"):
        n = len(D.p.slides)
        for i, s in enumerate(D.p.slides):
            if 0 < i < n - 1:
                D.text(s, W_IN - 1.7, 6.98, 1.1, 0.3, f"{i + 1:02d} / {n:02d}", 10, "lilac", align=PP_ALIGN.RIGHT)
    return D.save(out)


if __name__ == "__main__":
    demo = {"label": "PRISM 稜鏡｜模板 v3", "slides": [
        {"type": "cover", "title": "簡報標題\n放這裡", "subtitle": "副標題：一句話主張", "meta": "姓名｜單位｜日期"},
        {"type": "section", "no": "01", "title": "章節頁標題", "subtitle": "章節說明一行"},
        {"type": "bullets", "kicker": "KICKER", "title": "內容頁：一頁一個重點", "bullets": ["重點一", "重點二", "重點三"]},
        {"type": "cards", "kicker": "KICKER", "title": "三欄卡片頁", "items": [("洞察", "說明"), ("提案", "說明"), ("識別", "說明")]},
        {"type": "timeline", "kicker": "KICKER", "title": "時程頁", "steps": [("30 天", "說明"), ("60 天", "說明"), ("90 天", "說明")]},
        {"type": "closing", "title": "結尾頁", "body": "下一步", "punch": "把一段訊息，折射成一整套提案。"}]}
    print(build_deck(demo, os.path.join(HERE, "outputs", "PRISM_模板_v3.pptx")))
