"use strict";
const $ = id => document.getElementById(id), API = "https://generativelanguage.googleapis.com/v1beta/", KEY = "prism_gemini_key";
const S = { images: [] };
let rules, busy = false;
const esc = v => String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const arr = v => Array.isArray(v) ? v : [], ul = (a, t = "ul") => `<${t}>${a.map(x => `<li>${x}</li>`).join("")}</${t}>`;

/* ---------- 金鑰：只放在瀏覽器 ---------- */
try { const k = localStorage.getItem(KEY); if (k) { $("key").value = k; $("remember").checked = true; $("keybox").open = false; } } catch (e) { /* 瀏覽器停用儲存 */ }
function keyChanged() {
  const k = $("key").value.trim(); S.models = null; $("keystate").textContent = k ? "已填入" : "尚未填入";
  try { if (k && $("remember").checked) localStorage.setItem(KEY, k); else localStorage.removeItem(KEY); } catch (e) { /* 同上 */ }
}
$("key").addEventListener("input", keyChanged); $("remember").addEventListener("change", keyChanged); keyChanged();

/* ---------- Gemini ---------- */
async function call(path, body) {
  const key = $("key").value.trim();
  if (!key) { $("keybox").open = true; $("key").focus(); throw new Error("請先填入你的 Gemini API 金鑰。"); }
  let r;
  try { r = await fetch(API + path, { method: body ? "POST" : "GET", headers: { "x-goog-api-key": key, ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) }); }
  catch (e) { throw new Error("連不到 Gemini，請檢查網路或金鑰的使用限制。"); }
  if (!r.ok) throw new Error(({ 400: "金鑰無效，或請求內容不被接受", 401: "金鑰無效", 403: "這把金鑰沒有權限，或限制了可使用的網站", 404: "找不到模型", 429: "額度用完或呼叫太頻繁，請稍後再試", 503: "Gemini 目前忙線，請稍後再試" }[r.status] || "Gemini 呼叫失敗") + `（${r.status}）。`);
  return r.json();
}
async function models() {
  if (S.models) return S.models;
  const names = []; let tok = "";
  do { const d = await call("models?pageSize=1000" + (tok && "&pageToken=" + encodeURIComponent(tok))); tok = d.nextPageToken || "";
    for (const m of arr(d.models)) if (arr(m.supportedGenerationMethods).includes("generateContent")) names.push(m.name.replace("models/", "")); } while (tok);
  const bad = /tts|live|embedding|audio|native|robotics|computer|learnlm|gemma/;
  const rank = n => parseFloat((n.match(/gemini-(\d+(?:\.\d+)?)/) || [0, 0])[1]) * 100 + (n.includes("pro") ? 2 : n.includes("flash") && !n.includes("lite") ? 1 : 0) * 10 + (/preview|exp/.test(n) ? 0 : 1);
  const best = a => a.sort((x, y) => rank(y) - rank(x))[0], img = names.filter(n => n.includes("gemini") && n.includes("image")), pro = img.filter(n => n.includes("pro"));
  const text = best(names.filter(n => n.startsWith("gemini") && !n.includes("image") && !bad.test(n)));
  if (!text) throw new Error("這把金鑰沒有可用的 Gemini 文字模型。");
  return S.models = { text, image: best(pro.length ? pro : img) };
}
const inline = u => { const m = u.match(/^data:([^;]+);base64,(.*)$/s); return { inlineData: { mimeType: m[1], data: m[2] } }; };
const parts = d => arr(d.candidates && d.candidates[0] && d.candidates[0].content && d.candidates[0].content.parts);
async function askJson(prompt, temperature, images = []) {
  if (!rules) { const r = await fetch("AGENTS.md"); if (!r.ok) throw new Error("規則檔載入失敗，請重新整理。"); rules = await r.text(); }
  const m = await models(), d = await call(`models/${m.text}:generateContent`, { systemInstruction: { parts: [{ text: rules }] }, contents: [{ role: "user", parts: [{ text: prompt }, ...images.map(inline)] }], generationConfig: { temperature, responseMimeType: "application/json" } });
  const t = parts(d).filter(p => !p.thought).map(p => p.text || "").join("").trim().replace(/^```(?:json)?|```$/g, "").trim();
  if (!t) throw new Error("Gemini 沒有回傳內容，可能被安全機制擋下，請調整文字再試。");
  try { return JSON.parse(t); } catch (e) { throw new Error("模型回傳的格式不完整，請再按一次。"); }
}
async function genImage(prompt, aspectRatio, ref) {
  const m = await models(); if (!m.image) throw new Error("這把金鑰沒有可用的 Gemini 圖像模型。");
  const d = await call(`models/${m.image}:generateContent`, { contents: [{ role: "user", parts: [{ text: prompt }, ...(ref ? [inline(ref)] : [])] }], generationConfig: { responseModalities: ["IMAGE"], imageConfig: { aspectRatio } } });
  const p = parts(d).find(p => p.inlineData && !p.thought); if (!p) throw new Error("圖像模型沒有回傳圖片，請再試一次。");
  return `data:${p.inlineData.mimeType};base64,${p.inlineData.data}`;
}

/* ---------- 介面 ---------- */
const tabs = [1, 2, 3, 4];
function show(n, focus) { for (const i of tabs) { const on = i === n; $("t" + i).setAttribute("aria-selected", on); $("t" + i).tabIndex = on ? 0 : -1; $("p" + i).hidden = !on; } if (focus) $("t" + n).focus(); if (!busy) status(""); }
for (const i of tabs) { $("t" + i).onclick = () => show(i); $("t" + i).onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) show((i - 1 + d + 4) % 4 + 1, true); }; }
function status(t, err) { $("status").textContent = t; $("status").hidden = !t; $("status").classList.toggle("err", !!err); }
function run(id, msg, fn) {
  $(id).onclick = async () => { if (busy) return; busy = true; document.querySelectorAll(".primary").forEach(b => b.disabled = true); status(msg);
    try { status(await fn() || ""); } catch (e) { status(e.message || "發生錯誤，請再試一次。", true); }
    busy = false; document.querySelectorAll(".primary").forEach(b => b.disabled = false); };
}
function privacy() {
  const h = Privacy.scan($("msg").value + "\n" + $("ctx").value, $("extra").value), p = $("privacy");
  p.className = "hint" + (h.length ? " warn" : "");
  p.textContent = !$("msg").value.trim() ? "" : h.length ? `偵測到 ${h.length} 項可能的敏感資訊：${h.slice(0, 12).map(([n, w]) => `${n}「${w}」`).join("、")}。${$("mask").checked ? "送出前會遮罩。" : "目前不會遮罩，會原文送到 Google。"}` : "未偵測到常見的敏感資訊。規則會有漏網之魚，請自己再看一次。";
}
for (const i of ["msg", "ctx", "extra", "mask"]) $(i).addEventListener("input", privacy);
$("n").oninput = () => $("nv").textContent = $("n").value;
$("sample").onclick = () => {
  $("msg").value = "各位夥伴好，下個月我們要辦社區閱讀節。去年的活動大家很用心，不過參加的多半是老朋友。今年希望能吸引更多年輕家庭，不要只是把去年的活動再做一次。\n\n預算和人力都有限，請大家先想想自己能負責什麼，下週開會時提出來一起討論。我也會把大家的想法整理後，再和理事會說明。";
  $("ctx").value = "活動企劃，第一次負責這個活動，下週要在會議上提案"; privacy();
};
const limit = 7e6;
$("logo").onchange = () => { const f = $("logo").files[0]; if (!f) return; if (!/^image\/(png|jpeg|webp)$/.test(f.type) || f.size > limit) { $("logo").value = ""; return status("Logo 請用 7 MB 以下的 PNG、JPG 或 WebP。", true); }
  const r = new FileReader(); r.onload = () => { S.logo = r.result; $("logoprev").src = r.result; $("logoprev").hidden = $("logoclear").hidden = false; }; r.readAsDataURL(f); };
$("logoclear").onclick = () => { S.logo = null; $("logo").value = ""; $("logoprev").hidden = $("logoclear").hidden = true; };

/* ---------- ① 洞察 ---------- */
run("b1", "正在讀訊息…", async () => {
  let msg = $("msg").value.trim(), ctx = $("ctx").value; const mask = $("mask").checked, extra = $("extra").value;
  if (!msg) throw new Error("請先貼上要分析的訊息。");
  if (mask) { msg = Privacy.mask(msg, extra); ctx = Privacy.mask(ctx, extra); }
  const d = await askJson(`依規則檔「階段 ① 問題定義」處理以下輸入，輸出 JSON：
{"explicit":[{"item":"","when":""}],
 "subtext":[{"quote":"原文逐字引用","meaning":"可能的言外之意","confidence":"高|中|低"}],
 "wants":["對方最想拿到的答案（3-5 點）"],
 "my_position":"我的處境與可主動提供的價值（2-3 句）",
 "problem_card":{"question":"一句話問題","audience":"","success":"","constraints":""},
 "todo":["需要本人補充的事實"]}
quote 必須是原文中真的出現的句子片段。

【訊息原文】
${msg}

【我的角色與處境】
${ctx || "（未提供）"}
`, 0.4);
  Object.assign(S, { insight: d, mask, extra, proposal: null, style: null, images: [] });
  $("o2").innerHTML = '<p class="empty">洞察已完成，可以生成提案了。</p>'; $("o3").innerHTML = '<p class="empty">先完成 ② 提案，再產生風格卡。</p>'; $("gal").innerHTML = "";
  const c = d.problem_card || {}, sub = arr(d.subtext), bad = sub.filter(x => x.quote && !msg.includes(x.quote.replace(/^[「」]+|[「」]+$/g, "")));
  $("o1").innerHTML = `<h2>問題定義卡</h2><p class="key">${esc(c.question)}</p>${ul([`受眾：${esc(c.audience)}`, `成功的樣子：${esc(c.success)}`, `限制：${esc(c.constraints)}`])}
<h2>言外之意</h2><div class="tw"><table><thead><tr><th>原文依據</th><th>可能的言外之意</th><th>信心</th></tr></thead><tbody>${sub.map(x => `<tr><td>「${esc(x.quote)}」</td><td>${esc(x.meaning)}</td><td>${esc(x.confidence)}</td></tr>`).join("")}</tbody></table></div>
<p class="${bad.length ? "warn" : "ok"}">${bad.length ? "以下引用在原文找不到，請人工確認：" + bad.map(x => esc(x.quote)).join("、") : "所有引用都能在原文中找到。"}</p>
<h2>明說的事</h2>${ul(arr(d.explicit).map(x => esc(x.item) + (x.when ? `（${esc(x.when)}）` : "")))}<h2>對方想拿到的答案</h2>${ul(arr(d.wants).map(esc), "ol")}
${arr(d.todo).length ? `<h2>待本人補充</h2>${ul(d.todo.map(esc))}` : ""}`;
  return mask ? "完成。敏感資訊已先在瀏覽器內遮罩，才送出。" : "完成。";
});

/* ---------- ② 提案 ---------- */
run("b2", "正在寫提案，大約需要半分鐘…", async () => {
  if (!S.insight) throw new Error("請先完成 ① 洞察。");
  let facts = $("facts").value; if (S.mask) facts = Privacy.mask(facts, S.extra);
  const d = await askJson(`依規則檔「階段 ② 提案文字」，根據問題定義產出提案。只能使用【本人提供的事實】中的數字與名稱；沒有的就寫【待本人填：…】。
輸出 JSON：
{"thesis":"一句話主張",
 "structure":"敘事骨架（例：回顧 → 對齊 → 觀察 → 提案 → 承諾 → 請求）",
 "slides":[{"layout":"cards|bullets|timeline","kicker":"2-6 字小標","title":"≤18 字標題",
            "items":[{"title":"","body":""}],"bullets":[""],"notes":"這頁的口語講稿 60-120 字"}],
 "qa":[{"q":"","a":""}]}
規則：slides 共 ${$("n").value} 頁（不含封面與結尾），一頁一重點；layout=cards 時填 items（3 個），bullets 時填 bullets（3-4 點），timeline 時 items 填 3 個階段。

【問題定義】
${JSON.stringify(S.insight)}

【本人提供的事實】
${facts || "（未提供）"}
`, 0.6);
  if (!arr(d.slides).length) throw new Error("模型沒有產出簡報大綱，請再按一次。");
  Object.assign(S, { proposal: d, style: null, images: [] });
  $("o3").innerHTML = '<p class="empty">提案已完成，可以產生風格卡了。</p>'; $("gal").innerHTML = "";
  $("o2").innerHTML = `<h2>一句話主張</h2><p class="key">${esc(d.thesis)}</p><p class="note">${esc(d.structure)}</p><h2>簡報大綱</h2>${d.slides.map((s, i) => `<h3>P${i + 2}　${esc(s.title)}</h3>${ul(s.layout !== "bullets" && arr(s.items).length ? s.items.map(o => `<b>${esc(o.title)}</b>：${esc(o.body)}`) : arr(s.bullets).filter(Boolean).map(esc))}<p class="note">講稿：${esc(s.notes)}</p>`).join("")}
${arr(d.qa).length ? `<h2>可能被問的問題</h2>${d.qa.map(x => `<h3>${esc(x.q)}</h3><p>${esc(x.a)}</p>`).join("")}` : ""}`;
  return "完成。";
});

/* ---------- ③ 識別 ---------- */
run("b3", "正在設計風格卡…", async () => {
  if (!S.proposal) throw new Error("請先完成 ② 提案。");
  const logo = S.logo, clean = t => S.mask ? Privacy.mask(t, S.extra) : t;
  const d = await askJson(`依規則檔「階段 ③ 識別系統」，為這份提案設計風格卡與生圖 prompt。
既有識別／參考：${clean($("ref").value) || "（無）"}
想要的調性：${clean($("vibe").value) || "（無）"}
提案主張：${S.proposal.thesis}
輸出 JSON：
{"keywords":[{"word":"","source":"","visual":""}],
 "palette":[{"name":"","hex":"#RRGGBB","role":"背景|卡片|主色|輔色|高光|點綴"}],
 "rules":{"stroke":"","composition":"","symbols":"","banned":""},
 "prefix":"英文共同風格前綴，含色碼、光影、筆觸、禁用（no text, no logos...）",
 "logo":{"provided":false,"shape":"","colors":["#RRGGBB"],"placement":"Logo 在圖像與簡報中的置入方式（位置、大小、留白）"},
 "prompts":[{"name":"封面主視覺","aspect":"16:9","scene":"英文場景描述"},
            {"name":"概念圖卡","aspect":"1:1","scene":""},
            {"name":"品牌符號","aspect":"1:1","scene":""}]}
palette 恰好 6 色，依序對應 背景、卡片、主色、輔色、高光、點綴。不得使用或模仿任何既有品牌的 logo、吉祥物。
${logo ? "使用者上傳了自己的 Logo（附圖）。請：1) 在 logo 欄位描述它的形狀與主要色碼，provided 設為 true；2) 色票必須與 Logo 色彩相容（至少一色取自 Logo）；3) placement 說明置入方式；4) prefix 中把 no logos 改寫為 no other logos，並加入 keep the provided logo exactly as is。" : "未上傳 Logo：logo.provided 設為 false。"}`, 0.8, logo ? [logo] : []);
  Object.assign(S, { style: d, styleLogo: logo, images: [] }); $("gal").innerHTML = "";
  const r = d.rules || {}, l = d.logo || {}, hex = h => /^#[0-9a-f]{6}$/i.test(h) ? h : "#000000";
  $("o3").innerHTML = `<h2>色票</h2><div class="sw">${arr(d.palette).map(p => `<div><i style="background:${hex(p.hex)}"></i>${esc(p.hex)}<br>${esc(p.role)}</div>`).join("")}</div>
<h2>三個關鍵詞</h2>${ul(arr(d.keywords).map(k => `<b>${esc(k.word)}</b>：${esc(k.source)} → ${esc(k.visual)}`))}<h2>規則</h2>${ul([`筆觸：${esc(r.stroke)}`, `構圖：${esc(r.composition)}`, `符號：${esc(r.symbols)}`, `禁用：${esc(r.banned)}`])}
${l.provided ? `<h2>Logo 置入依據</h2>${ul([`形狀：${esc(l.shape)}`, `色彩：${esc(arr(l.colors).join("、"))}`, `置入方式：${esc(l.placement)}`])}` : ""}<h2>共同風格前綴</h2><pre>${esc(d.prefix)}</pre>`;
  return "完成。";
});
run("b3i", "正在生成圖片…", async () => {
  const st = S.style, logo = S.styleLogo; if (!st) throw new Error("請先產生風格卡。");
  const list = arr(st.prompts).slice(0, 3), out = []; $("gal").innerHTML = "";
  for (const [i, p] of list.entries()) {
    status(`正在生成第 ${i + 1}／${list.length} 張：${p.name}`);
    const src = await genImage(`${st.prefix || ""} Scene: ${p.scene || ""}` + (logo ? ` Product placement: integrate the attached logo naturally and legibly into the scene (${(st.logo && st.logo.placement) || "e.g. on a badge"}). Keep the logo's shape and colors exactly as provided; do not redraw it into a different mark; no other logos.` : ""), ["16:9", "1:1", "4:3", "3:4", "9:16"].includes(p.aspect) ? p.aspect : "1:1", logo);
    out.push(src); const f = document.createElement("figure"), im = new Image(), c = document.createElement("figcaption"); im.src = src; im.alt = c.textContent = p.name || ""; f.append(im, c); $("gal").append(f);
  }
  S.images = out; return "3 張圖都完成了。";
});

/* ---------- ④ 簡報 ---------- */
run("b4", "正在組成簡報…", async () => {
  if (!S.proposal) throw new Error("請先完成 ② 提案。");
  if (typeof PptxGenJS === "undefined") throw new Error("簡報元件沒有載入，請檢查網路後重新整理。");
  const { pptx, count } = await Deck.build({ title: $("title").value.trim(), meta: $("meta").value.trim(), proposal: S.proposal, style: S.style, images: S.images, logo: S.style ? S.styleLogo : S.logo });
  await pptx.writeFile({ fileName: "PRISM_提案簡報.pptx" });
  $("o4").innerHTML = `<h2>已下載 ${count} 頁簡報</h2><p>每頁講稿在備忘稿。使用前請先把【待本人填】補上。</p>`; return "完成。";
});
