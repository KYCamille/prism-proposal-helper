"use strict";
/* PRISM 版型引擎（瀏覽器版）：版面座標對應 python/prism_deck.py */
const Deck = (() => {
  const W = 13.333, H = 7.5, FONT = "PingFang TC";
  const BASE = { space: "0B0A1F", indigo: "17153B", violet: "7C5CFF", blue: "3D7BFF", cyan: "22D3EE", magenta: "F042C8", lilac: "C9C3FF", white: "FFFFFF" };
  const ch = h => [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16));
  const lum = h => { const [r, g, b] = ch(h); return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
  const mix = (h, to, t) => ch(h).map((x, i) => Math.round(x + (ch(to)[i] - x) * t).toString(16).padStart(2, "0")).join("").toUpperCase();
  const rgba = (h, a) => `rgba(${ch(h)},${a})`;

  function palette(style) {
    const p = ((style && style.palette) || []).slice(0, 6).map(x => String(x.hex || "").replace("#", "").toUpperCase());
    if (p.length < 6 || !p.every(h => /^[0-9A-F]{6}$/.test(h))) return { ...BASE, grad: ["3D7BFF", "7C5CFF", "F042C8"] };
    const [bg, card, main, sub, hi, acc] = p;
    if (lum(bg) > 0.5 || lum(card) > 0.5) { // 淺色色票：主色加深當底，避免白字疊白底
      const b = lum(main) < 0.5 ? main : sub, blue = mix(main, "FFFFFF", 0.15), violet = mix(main, "FFFFFF", 0.35);
      return { ...BASE, space: mix(b, "000000", 0.72), indigo: mix(b, "000000", 0.52), violet, blue, cyan: hi, magenta: acc, grad: [blue, violet, acc] };
    }
    return { ...BASE, space: bg, indigo: card, violet: main, blue: sub, cyan: hi, magenta: acc, grad: [sub, main, acc] };
  }
  function canvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; }
  function background(C, kind, art) {
    const [c, g] = canvas(1600, 900), k = 1600 / 1920;
    g.fillStyle = "#" + C.space; g.fillRect(0, 0, 1600, 900);
    const blobs = { cover: [[1500, 250, 620, C.violet], [1750, 900, 520, C.magenta], [350, 1000, 580, C.blue]], content: [[1800, 80, 520, C.violet], [100, 1050, 480, C.blue]],
      closing: [[960, 1100, 800, C.violet], [300, 100, 400, C.cyan], [1650, 150, 420, C.magenta]] }[kind];
    g.globalCompositeOperation = "lighter";
    for (const [x, y, r, col] of blobs) {
      const q = g.createRadialGradient(x * k, y * k, 0, x * k, y * k, r * k);
      q.addColorStop(0, rgba(col, .5)); q.addColorStop(.5, rgba(col, .2)); q.addColorStop(1, rgba(col, 0));
      g.fillStyle = q; g.fillRect(0, 0, 1600, 900);
    }
    g.globalCompositeOperation = "source-over";
    const big = kind !== "content", hy = 900 * (big ? .62 : .82), vx = 1600 * (kind === "cover" ? .68 : .5), a = big ? .18 : .1;
    g.lineWidth = 1; g.strokeStyle = rgba(C.violet, a);
    for (let i = -14; i < 15; i++) { g.beginPath(); g.moveTo(vx, hy); g.lineTo(vx + i * 217, 900); g.stroke(); }
    g.strokeStyle = rgba(C.blue, a);
    for (let y = hy, s = 7; y < 900; s *= 1.35, y += s) { g.beginPath(); g.moveTo(0, y); g.lineTo(1600, y); g.stroke(); }
    if (art) {
      const L = (x1, y1, x2, y2, col) => { g.strokeStyle = g.shadowColor = "#" + col; g.shadowBlur = 24; g.lineWidth = 4; g.beginPath(); g.moveTo(x1 * 120, y1 * 120); g.lineTo(x2 * 120, y2 * 120); g.stroke(); };
      L(5.6, 6.4, 8.6, 3.9, "FFFFFF"); L(9.9, 3.9, 13.4, 1.2, C.cyan); L(9.9, 3.9, 13.4, 2.2, C.violet); L(9.9, 3.9, 13.4, 3.3, C.magenta);
      g.fillStyle = rgba(C.indigo, .85); g.strokeStyle = "#" + C.violet; g.beginPath(); g.moveTo(1110, 348); g.lineTo(1224, 552); g.lineTo(996, 552); g.closePath(); g.fill(); g.stroke();
    }
    return c.toDataURL("image/jpeg", .9);
  }
  function gradient(C, shape) {
    const tri = shape === "tri", [c, g] = canvas(tri ? 200 : 600, tri ? 176 : 40), q = g.createLinearGradient(0, 0, c.width, 0);
    C.grad.forEach((h, i) => q.addColorStop(i / 2, "#" + h)); g.fillStyle = q;
    if (tri) { g.beginPath(); g.moveTo(100, 0); g.lineTo(200, 176); g.lineTo(0, 176); g.fill(); } else g.fillRect(0, 0, 600, 40);
    return c.toDataURL("image/png");
  }
  const size = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i.naturalWidth / i.naturalHeight); i.onerror = () => no(new Error("圖片無法讀取")); i.src = src; });
  // 網頁版的 WebP 等格式統一轉成 PNG，PowerPoint 才能開
  const toPng = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => { const [c, g] = canvas(i.naturalWidth, i.naturalHeight); g.drawImage(i, 0, 0); ok(c.toDataURL("image/png")); }; i.onerror = () => no(new Error("圖片無法讀取")); i.src = src; });

  async function build({ title, meta, proposal: pr, style, images = [], logo }) {
    const C = palette(style), P = new PptxGenJS(); P.defineLayout({ name: "PRISM", width: W, height: H }); P.layout = "PRISM";
    P.title = title || pr.thesis || "提案簡報"; P.author = "";
    const bar = gradient(C), tri = gradient(C, "tri"), cache = {};
    const col = c => C[c] || c, label = "PRISM 稜鏡" + (meta ? "｜" + meta : "");
    const ratio = await Promise.all(images.map(size)); if (logo) logo = await toPng(logo); const lr = logo ? await size(logo) : 1;
    const slide = (kind, notes, art) => {
      const s = P.addSlide(); s.background = { color: C.space };
      s.addImage({ data: cache[kind + !!art] || (cache[kind + !!art] = background(C, kind, art)), x: 0, y: 0, w: W, h: H });
      if (notes) s.addNotes(String(notes)); return s;
    };
    const text = (s, x, y, w, h, t, fontSize, color, bold = false, align = "left") => s.addText(
      String(t == null ? "" : t).split("\n").map((l, i, a) => ({ text: l, options: { breakLine: i < a.length - 1 } })),
      { x, y, w, h, fontSize, color: col(color), bold, align, valign: "top", margin: 0, fontFace: FONT, paraSpaceAfter: fontSize * .35 });
    const node = (s, x, y, d, c) => s.addShape(P.ShapeType.ellipse, { x: x - d / 2, y: y - d / 2, w: d, h: d, fill: { color: col(c) }, shadow: { type: "outer", color: col(c), blur: 10, offset: 0, angle: 0, opacity: .7 } });
    const footer = s => { s.addImage({ data: tri, x: .6, y: 7, w: .22, h: .19 }); text(s, .92, 6.98, 9, .3, label, 10, "lilac"); if (logo) s.addImage({ data: logo, x: W - .6 - .32 * lr, y: 6.95, w: .32 * lr, h: .32 }); };
    const head = (k, t, n) => { const s = slide("content", n); s.addImage({ data: bar, x: .6, y: .62, w: .9, h: .07 }); text(s, .6, .8, 9, .35, k, 12, "cyan", true); text(s, .6, 1.15, 12.1, .9, t, 30, "white", true); footer(s); return s; };

    let s = slide("cover", "", !images[0]);
    if (images[0]) { s.addImage({ data: images[0], x: 0, y: 0, w: W, h: H, sizing: { type: "cover", w: W, h: H } }); s.addShape(P.ShapeType.rect, { x: 0, y: 0, w: 7.2, h: H, fill: { color: C.space, transparency: 18 } }); }
    s.addImage({ data: bar, x: .8, y: 2.1, w: 1.1, h: .08 });
    const tt = title || pr.thesis || "", ts = tt.length > 22 ? 28 : 40;
    text(s, .8, 2.35, 6.1, 2, tt, ts, "white", true); if (title) text(s, .8, 4.45, 6, 1.5, pr.thesis, 17, "lilac");
    s.addImage({ data: tri, x: .8, y: 6.35, w: .3, h: .26 }); text(s, 1.22, 6.37, 5, .4, meta, 12, "lilac");
    if (logo) s.addImage({ data: logo, x: .8, y: .8, w: .6 * lr, h: .6 });

    (pr.slides || []).forEach((d, i) => {
      const s = head(d.kicker, d.title, d.notes), acc = ["cyan", "violet", "magenta", "blue"], items = d.items || [];
      if (d.layout === "cards" && items.length) {
        const it = items.slice(0, 4), cw = (12.1 - .3 * (it.length - 1)) / it.length;
        it.forEach((o, j) => { const x = .6 + j * (cw + .3);
          s.addShape(P.ShapeType.roundRect, { x, y: 2.3, w: cw, h: 4.3, rectRadius: .12, fill: { color: C.indigo, transparency: 22 }, line: { color: C.violet, width: 1, transparency: 50 } });
          s.addShape(P.ShapeType.rect, { x: x + .35, y: 2.62, w: .55, h: .06, fill: { color: C[acc[j]] } });
          text(s, x + .35, 2.85, cw - .7, .9, o.title, 20, "white", true); text(s, x + .35, 3.75, cw - .7, 2.7, o.body, 15, "lilac"); });
      } else if (d.layout === "timeline" && items.length) {
        const it = items.slice(0, 4), gap = it.length > 1 ? 8.9 / (it.length - 1) : 0, bw = Math.min(3.2, gap ? gap - .2 : 3.2), long = it.some(o => String(o.title || "").length > 10);
        s.addImage({ data: bar, x: 2.2, y: 3.28, w: 8.9, h: .04 });
        it.forEach((o, j) => { const x = 2.2 + j * gap; node(s, x, 3.3, .36, acc[j]);
          text(s, x - bw / 2, 3.8, bw, long ? .8 : .5, o.title, long ? 17 : 20, "white", true, "center"); text(s, x - bw / 2, long ? 4.75 : 4.4, bw, 2.1, o.body, 15, "lilac", false, "center"); });
      } else {
        const list = (d.bullets && d.bullets.filter(Boolean).length ? d.bullets.filter(Boolean) : items.map(o => `${o.title}：${o.body}`)).slice(0, 5);
        const k = 1 + i % 2, has = i % 3 === 1 && images.length > 2, step = Math.min(1.1, 4.4 / Math.max(1, list.length));
        list.forEach((b, j) => { const y = 2.35 + j * step; node(s, .75, y + .17, .13, "cyan"); text(s, 1.05, y, has ? 6.5 : 11.5, step - .1, b, 18, "white"); });
        if (has) { const r = ratio[k], w = r >= 4.6 / 4.3 ? 4.6 : 4.3 * r; s.addImage({ data: images[k], x: 8.15 + (4.6 - w) / 2, y: 2.2, w, h: w / r }); }
      }
    });
    s = slide("closing"); text(s, .8, 1, 11.5, .9, "謝謝聆聽", 34, "white", true);
    text(s, .8, 2.2, 11, 2.8, (pr.qa || []).slice(0, 3).map(x => "Q：" + x.q).join("\n"), 18, "lilac");
    s.addImage({ data: bar, x: .8, y: 5.55, w: 1, h: .07 }); text(s, .8, 5.75, 11.5, 1.2, pr.thesis, 24, "white", true);
    return { pptx: P, count: (pr.slides || []).length + 2 };
  }
  return { build, palette };
})();
