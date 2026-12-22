"""PRISM 稜鏡｜提案識別小幫手
從「一段訊息」→ ① 洞察 → ② 提案 → ③ 識別（風格卡＋生圖）→ ④ 簡報（PPTX 下載）

公開主機版：每位使用者在畫面填自己的 Gemini API 金鑰；伺服器不寫入檔案、不記錄金鑰。
本機執行：pip install -r requirements.txt && python app.py   （http://127.0.0.1:7870）
主機執行：設定環境變數 PORT 時自動監聽 0.0.0.0。
"""
import os, json, re, shutil, tempfile, threading
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
import gradio as gr
from google import genai
from google.genai import types
import prism_deck

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = open(os.path.join(HERE, "AGENTS.md"), encoding="utf-8").read()
DECK_LOCK = threading.Lock()  # 版型引擎的色票是模組層變數，同時多人輸出時要排隊


def connect(key, state):
    """用使用者自己的金鑰建立連線；模型名稱記在該使用者的 state，金鑰不存。"""
    key = (key or "").strip()
    if not key:
        raise gr.Error("請先在最上方填入你的 Gemini API 金鑰。")
    c = genai.Client(api_key=key)
    if not state.get("models"):
        try:
            state["models"] = pick_models(c)
        except Exception as e:
            raise api_error(e)
    return c


def api_error(e):
    code = getattr(e, "code", None)
    tip = {400: "金鑰無效，或請求內容不被接受。", 401: "金鑰無效。", 403: "這把金鑰沒有使用權限。", 404: "找不到模型。",
           429: "額度用完或呼叫太頻繁，請稍後再試。", 503: "Gemini 目前忙線，請稍後再試。"}.get(code, "請稍後再試。")
    return gr.Error(f"Gemini 呼叫失敗（{code or type(e).__name__}）：{tip}")


def pick_models(c):
    """自動挑選可用模型：文字用 Gemini Pro/Flash，圖像用名稱含 image 的模型。"""
    names = []
    for m in c.models.list():
        if "generateContent" in (getattr(m, "supported_actions", None) or []):
            names.append(m.name.replace("models/", ""))
    bad = ("tts", "live", "embedding", "audio", "native", "robotics", "computer", "learnlm", "gemma")
    text = [n for n in names if n.startswith("gemini") and "image" not in n and not any(b in n for b in bad)]
    img = [n for n in names if "image" in n and "gemini" in n]

    def rank(n):  # 新版本優先；pro > flash > lite；preview 稍後
        ver = re.findall(r"gemini-(\d+(?:\.\d+)?)", n); v = float(ver[0]) if ver else 0
        tier = 2 if "pro" in n else (1 if "flash" in n and "lite" not in n else 0)
        return (v, tier, "preview" not in n and "exp" not in n)
    if not text:
        raise gr.Error("這把金鑰沒有可用的 Gemini 文字模型。")
    pro_img = [n for n in img if "pro" in n]
    return {"text": sorted(text, key=rank)[-1], "image": sorted(pro_img or img, key=rank)[-1] if img else ""}


def img_part(path):
    mime = "image/png" if path.lower().endswith(".png") else ("image/webp" if path.lower().endswith(".webp") else "image/jpeg")
    return types.Part.from_bytes(data=open(path, "rb").read(), mime_type=mime)


def ask_json(key, state, prompt, temperature=0.6, images=None):
    c = connect(key, state)
    try:
        r = c.models.generate_content(
            model=state["models"]["text"], contents=[prompt] + [img_part(p) for p in (images or [])],
            config=types.GenerateContentConfig(system_instruction=RULES, temperature=temperature,
                                               response_mime_type="application/json"))
    except Exception as e:
        raise api_error(e)
    t = re.sub(r"^```(?:json)?|```$", "", (r.text or "").strip()).strip()
    try:
        return json.loads(t)
    except ValueError:
        raise gr.Error("模型回傳的格式不完整，請再按一次。")


def run_dir(state):
    """圖片與簡報放在該使用者的暫存資料夾，閒置一小時後刪除。"""
    if not state.get("dir"):
        state["dir"] = tempfile.mkdtemp(prefix="prism_")
    return state["dir"]


def cleanup(state):
    if (state or {}).get("dir"):
        shutil.rmtree(state["dir"], ignore_errors=True)


# ---------------- ① 洞察 ----------------
P1 = """依規則檔「階段 ① 問題定義」處理以下輸入，輸出 JSON：
{{"explicit":[{{"item":"","when":""}}],
 "subtext":[{{"quote":"原文逐字引用","meaning":"可能的言外之意","confidence":"高|中|低"}}],
 "wants":["對方最想拿到的答案（3-5 點）"],
 "my_position":"我的處境與可主動提供的價值（2-3 句）",
 "problem_card":{{"question":"一句話問題","audience":"","success":"","constraints":""}},
 "todo":["需要本人補充的事實"]}}
quote 必須是原文中真的出現的句子片段。

【訊息原文】
{msg}

【我的角色與處境】
{ctx}
"""


def md_insight(d):
    o = ["### 明說的事"] + [f"- {x.get('item','')}（{x.get('when','')}）" for x in d.get("explicit", [])]
    o += ["", "### 言外之意", "| 原文依據 | 可能的言外之意 | 信心 |", "|---|---|---|"]
    o += [f"| 「{x.get('quote','')}」 | {x.get('meaning','')} | {x.get('confidence','')} |" for x in d.get("subtext", [])]
    o += ["", "### 對方想拿到的答案"] + [f"{i+1}. {w}" for i, w in enumerate(d.get("wants", []))]
    pc = d.get("problem_card", {})
    o += ["", "### 問題定義卡", f"> **{pc.get('question','')}**", "",
          f"- 受眾：{pc.get('audience','')}", f"- 成功的樣子：{pc.get('success','')}", f"- 限制：{pc.get('constraints','')}"]
    if d.get("todo"):
        o += ["", "### 待本人補充"] + [f"- {t}" if "待本人填" in t else f"- 【待本人填】{t}" for t in d["todo"]]
    return "\n".join(o)


def verify_quotes(d, msg):
    bad = [x["quote"] for x in d.get("subtext", []) if x.get("quote") and x["quote"].strip("「」") not in msg]
    return ("\n\n⚠️ 以下引用在原文找不到，請人工確認：" + "、".join(bad)) if bad else "\n\n✅ 所有引用都能在原文中找到。"


# ---------------- 敏感資訊檢查（送往 Gemini 前執行） ----------------
SENSITIVE = [
    ("Email", r"[\w.+-]+@[\w-]+\.[\w.]+", "[Email]"),
    ("電話", r"(?:\+?886[-\s]?|0)9\d{2}[-\s]?\d{3}[-\s]?\d{3}|0\d{1,2}[-\s]?\d{6,8}", "[電話]"),
    ("身分證字號", r"\b[A-Z][12]\d{8}\b", "[身分證]"),
    ("金額", r"(?:NT\$|\$|新台幣)\s?[\d,]+(?:\.\d+)?\s?(?:萬|億|元)?|[\d,.]+\s?(?:萬|億)?元", "[金額]"),
    ("百分比", r"\d+(?:\.\d+)?\s?%", "[百分比]"),
    ("公司名稱", r"[\u4e00-\u9fffA-Za-z]{2,12}(?:股份有限公司|有限公司|公司|集團|科技|銀行)(?![\u4e00-\u9fff]{0,1}(?:內部|同仁))", "[公司]"),
]


# 自訂欄可輸入「類別關鍵字」啟用額外規則；其餘詞逐字遮罩
CATEGORY = {
    "人名": ("人名", r"[\u4e00-\u9fff]{1,3}(?:先生|小姐|經理|副理|主任|總監|協理|教授|老師|局長|處長|科長|執行長|董事長)", "[人名]"),
    "專案名稱": ("專案名稱", r"[「『][^」』]{2,30}[」』](?:專案|計畫|系統|標案|案)?", "[專案]"),
    "業主": ("業主／甲方", r"(?:(?![是為的與和及在向對])[\u4e00-\u9fff]){2,6}(?:縣政府|市政府|區公所|大學|國民小學|國小|國中|高中|醫院|署)", "[業主]"),
    "甲方": ("業主／甲方", r"(?:(?![是為的與和及在向對])[\u4e00-\u9fff]){2,6}(?:縣政府|市政府|區公所|大學|國民小學|國小|國中|高中|醫院|署)", "[業主]"),
    "預算金額": ("預算金額", r"\d[\d,.]*\s?(?:千萬|百萬|萬|億)(?:元)?", "[金額]"),
    "金額": ("預算金額", r"\d[\d,.]*\s?(?:千萬|百萬|萬|億)(?:元)?", "[金額]"),
}
BUILTIN_HINT = ("公司名", "公司", "一般常見")  # 已是內建規則，不當成逐字詞
ROLE = r"專案|產品|業務|系統|部門|資深|行銷|技術|工程|窗口"  # 職稱、職務用語不是人名也不是專案名


def _keep(name, m):
    if name == "專案名稱":  # 只看引號內：「資深專案經理」是職稱，「智慧校園平台」才是專案名
        inner = re.split(r"[」』]", m.lstrip("「『"))[0]
        return not re.search(r"(經理|工程師|顧問|主任|專員|窗口|總監)$", inner)
    if name == "人名":  # 「專案經理」「資深經理」這類職稱不當人名
        return not re.search(ROLE, m[:-2])
    return True


def _split_extra(extra):
    words, cats = [], []
    for w in [w.strip() for w in re.split(r"[,，、；;]|以及|和", extra or "") if w.strip()]:
        key = next((k for k in CATEGORY if k in w), None)
        if key:
            if CATEGORY[key] not in cats: cats.append(CATEGORY[key])
        elif not any(h in w for h in BUILTIN_HINT):
            words.append(w)
    return words, cats


def privacy_scan(text, extra=""):
    """回傳 [(類別, 命中字串)]；extra 可放逐字遮罩詞，或類別關鍵字（人名、專案名稱、業主／甲方、預算金額）。"""
    hits = []; words, cats = _split_extra(extra)
    for name, pat, _ in SENSITIVE + cats:
        for m in re.findall(pat, text or ""):
            m = m if isinstance(m, str) else m[0]
            if not _keep(name, m):
                continue
            if m.strip() and m.strip() not in [h[1] for h in hits]:
                hits.append((name, m.strip()))
    for w in words:
        if w in (text or ""):
            hits.append(("自訂", w))
    return hits


def privacy_mask(text, extra=""):
    words, cats = _split_extra(extra)
    for name, pat, tag in SENSITIVE + cats:
        text = re.sub(pat, lambda mo: tag if _keep(name, mo.group(0)) else mo.group(0), text or "")
    for w in words:
        text = text.replace(w, "[遮罩]")
    return text


def privacy_md(msg, ctx, extra):
    hits = privacy_scan((msg or "") + "\n" + (ctx or ""), extra)
    if not hits:
        cats = "、".join(dict.fromkeys(c[0] for c in _split_extra(extra)[1]))
        return "🛡️ 送出前檢查：未偵測到 Email、電話、金額、百分比、公司名稱" + (f"、{cats}" if cats else "") + "等敏感資訊。"
    items = "、".join(f"{n}「{w}」" for n, w in hits[:12])
    cats = "、".join(dict.fromkeys(c[0] for c in _split_extra(extra)[1]))
    on = f"（已啟用類別規則：{cats}）" if cats else ""
    return f"{on}⚠️ 送出前檢查：偵測到 {len(hits)} 項可能的敏感資訊——{items}。這段文字會送到外部 API；建議勾選「送出前自動遮罩」，或確認已取得使用許可。"


def step1(key, msg, ctx, mask, extra, state):
    if not (msg or "").strip():
        raise gr.Error("請先貼上要分析的訊息。")
    if mask:
        msg, ctx = privacy_mask(msg, extra), privacy_mask(ctx or "", extra)
    state = dict(state or {}); state["msg"] = msg; state["ctx"] = ctx; state["mask"] = bool(mask); state["extra"] = extra or ""
    d = ask_json(key, state, P1.format(msg=msg, ctx=ctx or "（未提供）"), 0.4)
    state["insight"] = d
    note = "\n\n🛡️ 已先遮罩敏感資訊，才送往 Gemini。" if mask else ""
    return md_insight(d) + verify_quotes(d, msg) + note, state


# ---------------- ② 提案 ----------------
P2 = """依規則檔「階段 ② 提案文字」，根據問題定義產出提案。只能使用【本人提供的事實】中的數字與名稱；沒有的就寫【待本人填：…】。
輸出 JSON：
{{"thesis":"一句話主張",
 "structure":"敘事骨架（例：回顧 → 對齊 → 觀察 → 提案 → 承諾 → 請求）",
 "slides":[{{"layout":"cards|bullets|timeline","kicker":"2-6 字小標","title":"≤18 字標題",
            "items":[{{"title":"","body":""}}],"bullets":[""],"notes":"這頁的口語講稿 60-120 字"}}],
 "qa":[{{"q":"","a":""}}]}}
規則：slides 共 {n} 頁（不含封面與結尾），一頁一重點；layout=cards 時填 items（3 個），bullets 時填 bullets（3-4 點），timeline 時 items 填 3 個階段。

【問題定義】
{insight}

【本人提供的事實】
{facts}
"""


def md_proposal(d):
    o = [f"### 一句話主張\n> **{d.get('thesis','')}**", f"\n**敘事骨架**：{d.get('structure','')}", "", "### 簡報大綱"]
    for i, s in enumerate(d.get("slides", []), 1):
        o.append(f"**P{i+1}｜{s.get('kicker','')}｜{s.get('title','')}**（{s.get('layout','')}）")
        for it in s.get("items", []) or []:
            o.append(f"- **{it.get('title','')}**：{it.get('body','')}")
        for b in s.get("bullets", []) or []:
            o.append(f"- {b}")
        o.append(f"<sub>🎤 {s.get('notes','')}</sub>\n")
    if d.get("qa"):
        o += ["### 可能被問的問題"] + [f"- **{x.get('q','')}** → {x.get('a','')}" for x in d["qa"]]
    return "\n".join(o)


def step2(key, facts, n, state):
    if not (state or {}).get("insight"):
        raise gr.Error("請先完成 ① 洞察。")
    state = dict(state)
    if state.get("mask"):
        facts = privacy_mask(facts or "", state.get("extra", ""))
    state["facts"] = facts
    d = ask_json(key, state, P2.format(insight=json.dumps(state["insight"], ensure_ascii=False), facts=facts or "（未提供）", n=int(n)), 0.6)
    state["proposal"] = d
    return md_proposal(d), state


# ---------------- ③ 識別 ----------------
P3 = """依規則檔「階段 ③ 識別系統」，為這份提案設計風格卡與生圖 prompt。
既有識別／參考：{ref}
想要的調性：{vibe}
提案主張：{thesis}
輸出 JSON：
{{"keywords":[{{"word":"","source":"","visual":""}}],
 "palette":[{{"name":"","hex":"#RRGGBB","role":"背景|卡片|主色|輔色|高光|點綴"}}],
 "rules":{{"stroke":"","composition":"","symbols":"","banned":""}},
 "prefix":"英文共同風格前綴，含色碼、光影、筆觸、禁用（no text, no logos...）",
 "logo":{{"provided":false,"shape":"","colors":["#RRGGBB"],"placement":"Logo 在圖像與簡報中的置入方式（位置、大小、留白）"}},
 "prompts":[{{"name":"封面主視覺","aspect":"16:9","scene":"英文場景描述"}},
            {{"name":"概念圖卡","aspect":"1:1","scene":""}},
            {{"name":"品牌符號","aspect":"1:1","scene":""}}]}}
palette 恰好 6 色，依序對應 背景、卡片、主色、輔色、高光、點綴。不得使用或模仿任何既有品牌的 logo、吉祥物。
{logo_rule}"""


def md_style(d):
    sw = "".join(f'<div style="display:inline-block;margin:4px 10px 4px 0;text-align:center"><div style="width:56px;height:56px;border-radius:12px;background:{p.get("hex")};box-shadow:0 0 16px {p.get("hex")}"></div><div style="font-size:11px">{p.get("hex")}<br>{p.get("role")}</div></div>' for p in d.get("palette", []))
    o = ["### 三個關鍵詞"] + [f"- **{k.get('word','')}**：{k.get('source','')} → {k.get('visual','')}" for k in d.get("keywords", [])]
    r = d.get("rules", {})
    o += ["", "### 色票", sw, "", "### 規則", f"- 筆觸：{r.get('stroke','')}", f"- 構圖：{r.get('composition','')}",
          f"- 符號：{r.get('symbols','')}", f"- 禁用：{r.get('banned','')}"]
    lg = d.get("logo") or {}
    if lg.get("provided"):
        o += ["", "### Logo 置入依據", f"- 形狀：{lg.get('shape','')}", f"- 色彩：{'、'.join(lg.get('colors', []))}", f"- 置入方式：{lg.get('placement','')}"]
    o += ["", "### 共同風格前綴", f"```\n{d.get('prefix','')}\n```"]
    return "\n".join(o)


LOGO_RULE = ("使用者上傳了自己的 Logo（附圖）。請：1) 在 logo 欄位描述它的形狀與主要色碼，provided 設為 true；"
             "2) 色票必須與 Logo 色彩相容（至少一色取自 Logo）；3) placement 說明置入方式；"
             "4) prefix 中把 no logos 改寫為 no other logos，並加入 keep the provided logo exactly as is。")


def step3(key, ref, vibe, logo, state):
    if not (state or {}).get("proposal"):
        raise gr.Error("請先完成 ② 提案。")
    state = dict(state); state["logo"] = logo if logo and os.path.exists(logo) else None
    d = ask_json(key, state, P3.format(ref=ref or "（無）", vibe=vibe or "（無）", thesis=state["proposal"].get("thesis", ""),
                           logo_rule=LOGO_RULE if state["logo"] else "未上傳 Logo：logo.provided 設為 false。"),
                 0.8, images=[state["logo"]] if state["logo"] else None)
    state["style"] = d
    return md_style(d), state


def gen_image(key, state, prompt, aspect, path, ref=None):
    c = connect(key, state)
    if not state["models"]["image"]:
        raise gr.Error("這把金鑰沒有可用的 Gemini 圖像模型。")
    cfg = dict(response_modalities=["IMAGE"])
    try:
        cfg["image_config"] = types.ImageConfig(aspect_ratio=aspect)
    except Exception:
        prompt += f" Aspect ratio {aspect}."
    contents = [prompt, img_part(ref)] if ref else prompt
    try:
        r = c.models.generate_content(model=state["models"]["image"], contents=contents, config=types.GenerateContentConfig(**cfg))
    except Exception as e:
        raise api_error(e)
    parts = (r.candidates[0].content.parts if r.candidates and r.candidates[0].content else None) or []
    for part in parts:
        if getattr(part, "inline_data", None) and part.inline_data.data:
            ext = ".png" if "png" in (part.inline_data.mime_type or "") else ".jpg"
            p = path + ext
            with open(p, "wb") as f:
                f.write(part.inline_data.data)
            return p
    raise gr.Error("圖像模型沒有回傳圖片，請再試一次。")


def step3_images(key, state, progress=gr.Progress()):
    if not (state or {}).get("style"):
        raise gr.Error("請先產生風格卡。")
    state = dict(state); st = state["style"]; out = []
    for i, pr in enumerate(st.get("prompts", [])[:3]):
        progress((i, 3), desc=f"生成 {pr.get('name')}")
        prompt = f"{st.get('prefix','')} Scene: {pr.get('scene','')}"
        if state.get("logo"):
            prompt += (" Product placement: integrate the attached logo naturally and legibly into the scene "
                       f"({(st.get('logo') or {}).get('placement','e.g. on a glowing glass panel or badge')}). "
                       "Keep the logo's shape and colors exactly as provided; do not redraw it into a different mark; no other logos.")
        p = gen_image(key, state, prompt, pr.get("aspect", "1:1"), os.path.join(run_dir(state), f"img{i+1}"), ref=state.get("logo"))
        out.append((p, pr.get("name", "")))
    state["images"] = out
    return out, state


# ---------------- ④ 簡報 ----------------
def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(h, to, t):
    a = [int(h[i:i + 2], 16) for i in (0, 2, 4)]; b = [int(to[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def apply_palette(style):
    """色票依序：背景、卡片、主色、輔色、高光、點綴。
    版型是白字＋深色光影設計；若色票背景是淺色（例如藍黃白），改用主色加深當底，
    淺色與黃色改當強調色，避免白字疊白底看不見。"""
    pal = [p.get("hex", "").lstrip("#").upper() for p in style.get("palette", [])]
    keys = ["space", "indigo", "violet", "blue", "cyan", "magenta"]
    if not (len(pal) >= 6 and all(re.fullmatch(r"[0-9A-F]{6}", h) for h in pal[:6])):
        return "default"
    bg, card, main, sub, hi, acc = pal[:6]
    if _lum(bg) > 0.5 or _lum(card) > 0.5:
        base = main if _lum(main) < 0.5 else sub
        m = {"space": _mix(base, "000000", 0.72), "indigo": _mix(base, "000000", 0.52),
             "violet": _mix(main, "FFFFFF", 0.35), "blue": _mix(main, "FFFFFF", 0.15), "cyan": hi, "magenta": acc}
        prism_deck.C.update(m); prism_deck.GRAD[:] = [m["blue"], m["violet"], acc]
        return "light→dark"
    prism_deck.C.update(dict(zip(keys, pal[:6])))
    prism_deck.GRAD[:] = [pal[3], pal[2], pal[5]]
    return "direct"


def step4(title, meta, state):
    if not (state or {}).get("proposal"):
        raise gr.Error("請先完成 ② 提案。")
    state = dict(state); pr = state["proposal"]; imgs = [p for p, _ in state.get("images", [])]
    with DECK_LOCK:
        base = dict(prism_deck.C); grad = list(prism_deck.GRAD)
        if state.get("style"):
            apply_palette(state["style"])
        try:
            slides = [{"type": "cover", "title": title or pr.get("thesis", ""), "subtitle": pr.get("thesis", ""),
                       "meta": meta, "image": imgs[0] if imgs else None, "notes": ""}]
            for i, s in enumerate(pr.get("slides", [])):
                lay = s.get("layout", "bullets")
                if lay == "cards":
                    slides.append({"type": "cards", "kicker": s.get("kicker", ""), "title": s.get("title", ""),
                                   "items": [(x.get("title", ""), x.get("body", "")) for x in s.get("items", [])], "notes": s.get("notes", "")})
                elif lay == "timeline":
                    slides.append({"type": "timeline", "kicker": s.get("kicker", ""), "title": s.get("title", ""),
                                   "steps": [(x.get("title", ""), x.get("body", "")) for x in s.get("items", [])], "notes": s.get("notes", "")})
                else:
                    img = imgs[1 + (i % 2)] if len(imgs) > 2 and i % 3 == 1 else None
                    slides.append({"type": "bullets", "kicker": s.get("kicker", ""), "title": s.get("title", ""),
                                   "bullets": s.get("bullets", []), "image": img, "notes": s.get("notes", "")})
            slides.append({"type": "closing", "title": "謝謝聆聽", "body": "\n".join(f"Q：{x.get('q','')}" for x in pr.get("qa", [])[:3]),
                           "punch": pr.get("thesis", "")})
            for f in os.listdir(prism_deck.ASSET):
                os.remove(os.path.join(prism_deck.ASSET, f))  # 依新色票重畫背景光影
            out = prism_deck.build_deck({"label": "PRISM 稜鏡｜" + (meta or ""), "slides": slides, "logo": state.get("logo")},
                                        os.path.join(run_dir(state), "PRISM_提案簡報.pptx"))
        finally:
            prism_deck.C.clear(); prism_deck.C.update(base); prism_deck.GRAD[:] = grad
            for f in os.listdir(prism_deck.ASSET):
                os.remove(os.path.join(prism_deck.ASSET, f))
    return out, f"✅ 已產生 {len(slides)} 頁簡報（講稿在備忘稿）。", state


# ---------------- 介面 ----------------
CSS = """
.gradio-container{background:radial-gradient(1200px 600px at 85% -10%,rgba(124,92,255,.35),transparent 60%),
 radial-gradient(900px 500px at -10% 110%,rgba(61,123,255,.30),transparent 60%),#0B0A1F !important;color:#E9E6FF}
#hero{padding:28px 8px 8px}
#hero h1{font-size:44px;margin:0;background:linear-gradient(90deg,#22D3EE,#7C5CFF 45%,#F042C8);-webkit-background-clip:text;color:transparent;letter-spacing:2px}
#hero p{color:#C9C3FF;margin:6px 0 0}
.beam{height:3px;border-radius:3px;background:linear-gradient(90deg,#3D7BFF,#7C5CFF,#F042C8);box-shadow:0 0 18px #7C5CFF;margin:14px 0 6px}
button.primary{background:linear-gradient(90deg,#3D7BFF,#7C5CFF,#F042C8) !important;border:none !important;box-shadow:0 0 22px rgba(124,92,255,.6) !important;color:#fff !important}
.block,.form{background:rgba(23,21,59,.72) !important;border:1px solid rgba(124,92,255,.35) !important;border-radius:16px !important}
.prose,.prose *{color:#E9E6FF}
.prose table th{background:linear-gradient(90deg,#3D7BFF,#7C5CFF)}
footer{display:none !important}
textarea,input[type=text],input[type=password],input[type=number]{background:rgba(11,10,31,.85) !important;color:#E9E6FF !important;border:1px solid rgba(124,92,255,.45) !important}
textarea::placeholder,input::placeholder{color:#8F88C9 !important}
button[role=tab]{color:#A9A2E8 !important}
button[role=tab][aria-selected=true]{color:#fff !important;text-shadow:0 0 12px #7C5CFF}
label span,.label-wrap span{color:#C9C3FF !important}
.prose pre,.prose code,pre,code{background:rgba(11,10,31,.9) !important;color:#9FF3FF !important;white-space:pre-wrap !important}
#gal,#gal *{background-color:rgba(11,10,31,.6) !important}
.progress-text,.eta-bar{color:#C9C3FF !important}
"""
LOGO = """<svg width="54" height="48" viewBox="0 0 54 48"><defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#3D7BFF"/><stop offset=".5" stop-color="#7C5CFF"/><stop offset="1" stop-color="#F042C8"/></linearGradient><filter id="f"><feGaussianBlur stdDeviation="1.6"/></filter></defs>
<line x1="0" y1="34" x2="20" y2="26" stroke="#fff" stroke-width="2" filter="url(#f)"/><line x1="0" y1="34" x2="20" y2="26" stroke="#fff" stroke-width="1.2"/>
<polygon points="27,4 46,40 8,40" fill="rgba(23,21,59,.8)" stroke="url(#g)" stroke-width="2.4"/>
<line x1="34" y1="24" x2="54" y2="12" stroke="#22D3EE" stroke-width="2"/><line x1="35" y1="27" x2="54" y2="24" stroke="#7C5CFF" stroke-width="2"/><line x1="35" y1="30" x2="54" y2="36" stroke="#F042C8" stroke-width="2"/></svg>"""

DEMO_MSG = "（虛構範例）下個月要辦社區閱讀節，希望今年能吸引更多年輕家庭，不要只是把去年的活動再做一次……預算有限，請大家先提想法。"

with gr.Blocks(title="PRISM 稜鏡｜提案識別小幫手", delete_cache=(1800, 3600)) as demo:
    state = gr.State({}, time_to_live=3600, delete_callback=cleanup)
    gr.HTML(f'<div id="hero"><div style="display:flex;gap:14px;align-items:center">{LOGO}<h1>PRISM 稜鏡</h1></div>'
            f'<p>提案識別小幫手｜把一段訊息，折射成一整套提案：洞察 → 提案 → 識別 → 簡報</p><div class="beam"></div></div>')
    key = gr.Textbox(label="你的 Gemini API 金鑰（到 aistudio.google.com/apikey 取得；經本伺服器轉送給 Google，不儲存）", type="password", lines=1)
    with gr.Tab("① 洞察 Insight"):
        with gr.Row():
            with gr.Column(scale=1):
                msg = gr.Textbox(label="貼上訊息／公告／需求", lines=12, placeholder=DEMO_MSG)
                ctx = gr.Textbox(label="我的角色與處境", lines=3, placeholder="例：活動企劃，第一次負責這個活動，下週要向主管提案")
                extra = gr.Textbox(label="自訂遮罩詞（人名、客戶名，逗號分隔，選填）", lines=1)
                mask = gr.Checkbox(label="送出前自動遮罩敏感資訊", value=False)
                pv = gr.Markdown(elem_id="privacy")
                b1 = gr.Button("讀出言外之意 →", variant="primary")
            with gr.Column(scale=2):
                o1 = gr.Markdown()
    with gr.Tab("② 提案 Proposal"):
        with gr.Row():
            with gr.Column(scale=1):
                facts = gr.Textbox(label="本人提供的事實（AI 只能用這些數字與名稱）", lines=8,
                                   placeholder="例：今年參與 2 個專案；整理交付文件 30 份；教育訓練 4 場……")
                n = gr.Slider(4, 15, value=6, step=1, label="內容頁數（不含封面、結尾）")
                b2 = gr.Button("生成提案 →", variant="primary")
            with gr.Column(scale=2):
                o2 = gr.Markdown()
    with gr.Tab("③ 識別 Identity"):
        with gr.Row():
            with gr.Column(scale=1):
                ref = gr.Textbox(label="既有識別／參考（企業色、個人風格）", lines=3, placeholder="例：公司官網深藍＋電光藍；個人偏好簡潔")
                vibe = gr.Textbox(label="想要的調性", lines=2, value="紫藍霓虹、強烈光影與線條、前衛但可信")
                logo = gr.Image(label="上傳 Logo（置入性行銷依據，選填；請用你有權使用的 Logo）", type="filepath",
                                sources=["upload"], height=180, elem_id="logo")
                b3 = gr.Button("產生風格卡 →", variant="primary")
                b3i = gr.Button("依風格卡生成 3 張圖 ✦", variant="primary")
            with gr.Column(scale=2):
                o3 = gr.Markdown()
                gal = gr.Gallery(label="生成作品", columns=3, height=320, elem_id="gal")
    with gr.Tab("④ 簡報 Deck"):
        with gr.Row():
            with gr.Column(scale=1):
                title = gr.Textbox(label="簡報標題（空白則用一句話主張）")
                meta = gr.Textbox(label="署名／場合", placeholder="例：王小明｜企劃提案會議")
                b4 = gr.Button("輸出 PPTX ⬇", variant="primary")
            with gr.Column(scale=2):
                o4 = gr.Markdown(); f4 = gr.File(label="下載簡報")
    gr.Markdown("<sub>規則：事實只由本人提供｜推論附原文依據｜只置入使用者上傳的 Logo，不重製其他品牌｜費用計入你自己的 Gemini 帳號</sub>")

    for comp in (msg, ctx, extra):
        comp.change(privacy_md, [msg, ctx, extra], pv)
    b1.click(step1, [key, msg, ctx, mask, extra, state], [o1, state])
    b2.click(step2, [key, facts, n, state], [o2, state])
    b3.click(step3, [key, ref, vibe, logo, state], [o3, state])
    b3i.click(step3_images, [key, state], [gal, state])
    b4.click(step4, [title, meta, state], [f4, o4, state])

if __name__ == "__main__":
    port = os.getenv("PORT")
    demo.launch(server_name="0.0.0.0" if port else "127.0.0.1", server_port=int(port or 7870), css=CSS,
                theme=gr.themes.Base(primary_hue="violet", neutral_hue="slate"))
