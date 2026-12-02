export const qs = (selector, parent = document) => parent.querySelector(selector);
export const qsa = (selector, parent = document) => [...parent.querySelectorAll(selector)];
export const todayISO = () => new Date().toLocaleDateString("en-CA");
export const toISO = (date) => {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};
export const escapeHTML = (value = "") => String(value).replace(/[&<>'"]/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));
export const formatMoney = (value, currency = "VND", compact = false) => {
  const number = Number(value || 0);
  if (compact && currency === "VND") {
    const abs = Math.abs(number), sign = number < 0 ? "−" : number > 0 ? "+" : "";
    if (abs >= 1e9) return `${sign}${(abs / 1e9).toFixed(abs >= 1e10 ? 0 : 1)}tỷ`;
    if (abs >= 1e6) return `${sign}${(abs / 1e6).toFixed(abs >= 1e7 ? 0 : 1)}tr`;
    if (abs >= 1e3) return `${sign}${(abs / 1e3).toFixed(abs >= 1e5 ? 0 : 1)}k`;
    return `${sign}${abs.toFixed(0)}`;
  }
  return new Intl.NumberFormat("vi-VN", { style: "currency", currency, maximumFractionDigits: currency === "VND" ? 0 : 2 }).format(number);
};
export const formatDailyBalance = (value, currency = "VND") => {
  const number = Number(value || 0);
  if (currency !== "VND") return formatMoney(number, currency);
  const sign = number < 0 ? "-" : "";
  return `${sign}${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 }).format(Math.abs(number))} ₫`;
};
export const parseThousandsInput = (value) => {
  const normalized = String(value ?? "").trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(?:\.\d+)?$/.test(normalized)) throw new Error("Số tiền không hợp lệ. Ví dụ: 100 = 100.000 ₫; 10,5 = 10.500 ₫.");
  const amount = Number(normalized) * 1000;
  if (!Number.isFinite(amount) || amount <= 0 || !Number.isInteger(amount)) throw new Error("Số tiền phải lớn hơn 0 và chính xác đến đơn vị đồng.");
  return amount;
};
export const formatDate = (value) => value ? new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(`${value}T00:00:00`)) : "—";
export function formJSON(form) {
  const data = Object.fromEntries(new FormData(form));
  for (const el of form.querySelectorAll("input[type=number]")) if (data[el.name] !== "") data[el.name] = Number(data[el.name]);
  for (const key of Object.keys(data)) if (data[key] === "") data[key] = null;
  return data;
}
export function monthRange(date) {
  const start = new Date(date.getFullYear(), date.getMonth(), 1);
  const end = new Date(date.getFullYear(), date.getMonth() + 1, 0);
  return [toISO(start), toISO(end)];
}
export function weekRange(date = new Date()) {
  const copy = new Date(date), day = copy.getDay() || 7;
  copy.setDate(copy.getDate() - day + 1);
  const end = new Date(copy); end.setDate(copy.getDate() + 6);
  return [toISO(copy), toISO(end)];
}
export function downloadCSV(filename, rows) {
  const csv = rows.map(row => row.map(cell => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
  const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = filename; link.click(); URL.revokeObjectURL(link.href);
}
