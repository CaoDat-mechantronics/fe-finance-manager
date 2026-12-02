import { API_URL } from "./config.js";
const TOKEN_KEY = "expense_manager_token";
export const authStore = {
  get token() { return localStorage.getItem(TOKEN_KEY); },
  set token(value) { value ? localStorage.setItem(TOKEN_KEY, value) : localStorage.removeItem(TOKEN_KEY); },
};
export async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (authStore.token) headers.Authorization = `Bearer ${authStore.token}`;
  let response;
  try { response = await fetch(`${API_URL}${path}`, { ...options, headers, cache: "no-store" }); }
  catch (error) { throw new Error(navigator.onLine ? "Không thể kết nối máy chủ. Vui lòng thử lại." : "Mất kết nối Internet. Chưa thể xác nhận thao tác; kiểm tra lại dữ liệu khi có mạng.", { cause: error }); }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new CustomEvent("auth:expired"));
    throw new Error(data.detail || "Không thể kết nối máy chủ");
  }
  return data;
}
export const get = (path) => api(path);
export const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) });
export const patch = (path, body) => api(path, { method: "PATCH", body: body === undefined ? undefined : JSON.stringify(body) });
export const del = (path) => api(path, { method: "DELETE" });
