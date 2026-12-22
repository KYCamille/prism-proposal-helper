"use strict";
/* 敏感資訊檢查：完全在瀏覽器內執行，送往 Gemini 之前先遮罩 */
const Privacy = (() => {
  const SENSITIVE = [
    ["Email", /[\w.+-]+@[\w-]+\.[\w.]+/g, "[Email]"],
    ["電話", /(?:\+?886[-\s]?|0)9\d{2}[-\s]?\d{3}[-\s]?\d{3}|0\d{1,2}[-\s]?\d{6,8}/g, "[電話]"],
    ["身分證字號", /\b[A-Z][12]\d{8}\b/g, "[身分證]"],
    ["金額", /(?:NT\$|\$|新台幣)\s?[\d,]+(?:\.\d+)?\s?(?:萬|億|元)?|[\d,.]+\s?(?:萬|億)?元/g, "[金額]"],
    ["百分比", /\d+(?:\.\d+)?\s?%/g, "[百分比]"],
    ["公司名稱", /[\u4e00-\u9fffA-Za-z]{2,12}(?:股份有限公司|有限公司|公司|集團|科技|銀行)(?![\u4e00-\u9fff]?(?:內部|同仁))/g, "[公司]"]
  ];
  const OWNER = ["業主／甲方", /(?:(?![是為的與和及在向對])[\u4e00-\u9fff]){2,6}(?:縣政府|市政府|區公所|大學|國民小學|國小|國中|高中|醫院|署)/g, "[業主]"];
  const MONEY = ["預算金額", /\d[\d,.]*\s?(?:千萬|百萬|萬|億)(?:元)?/g, "[金額]"];
  const CATEGORY = [
    ["人名", ["人名", /[\u4e00-\u9fff]{1,3}(?:先生|小姐|經理|副理|主任|總監|協理|教授|老師|局長|處長|科長|執行長|董事長)/g, "[人名]"]],
    ["專案名稱", ["專案名稱", /[「『][^」』]{2,30}[」』](?:專案|計畫|系統|標案|案)?/g, "[專案]"]],
    ["業主", OWNER], ["甲方", OWNER], ["金額", MONEY]
  ];
  const keep = (name, m) => {
    if (name === "專案名稱") return !/(經理|工程師|顧問|主任|專員|窗口|總監)$/.test(m.slice(1).split(/[」』]/)[0]);
    if (name === "人名") return !/專案|產品|業務|系統|部門|資深|行銷|技術|工程|窗口/.test(m.slice(0, -2));
    return true;
  };
  function split(extra) {
    const words = [], cats = [];
    for (const w of (extra || "").split(/[,，、；;]|以及|和/).map(x => x.trim()).filter(Boolean)) {
      const c = CATEGORY.find(([k]) => w.includes(k));
      if (c) { if (!cats.includes(c[1])) cats.push(c[1]); }
      else if (!["公司", "一般常見"].some(h => w.includes(h))) words.push(w);
    }
    return { words, cats };
  }
  function scan(text, extra) {
    const { words, cats } = split(extra), hits = [];
    for (const [name, re] of [...SENSITIVE, ...cats])
      for (const m of text.match(re) || [])
        if (keep(name, m) && !hits.some(h => h[1] === m.trim())) hits.push([name, m.trim()]);
    for (const w of words) if (text.includes(w)) hits.push(["自訂", w]);
    return hits;
  }
  function mask(text, extra) {
    const { words, cats } = split(extra);
    for (const [name, re, tag] of [...SENSITIVE, ...cats]) text = text.replace(re, m => keep(name, m) ? tag : m);
    for (const w of words) text = text.split(w).join("[遮罩]");
    return text;
  }
  return { scan, mask };
})();
