import { setupSecurity, loginOptions, loadSecurity, loadAvatar } from "./security.js";
import { api, authStore, del, get, patch, post, restore, endSession } from "./api.js";
import { downloadCSV, escapeHTML, formatDailyBalance, formatDate, formatMoney, formJSON, monthRange, parseThousandsInput, qs, qsa, todayISO, toISO, weekRange } from "./utils.js";
const state = {
  user: null, groups: [], scope: "personal", groupId: null,
  month: new Date(), selectedDate: null, transactions: [], categories: [],
  savings: [], loans: [], goals: [], report: null, loanFilter: "all",
};
const currency = () => state.user?.currency || "VND";
const scopeQuery = () => state.scope === "group" && state.groupId ? `group_id=${state.groupId}` : "";
const scopeGroupId = () => state.scope === "group" ? state.groupId : null;
function toast(message, type = "success") {
  const node = document.createElement("div"); node.className = `toast ${type}`; node.textContent = message;
  qs("#toast-root").append(node); setTimeout(() => node.remove(), 3500);
}
function fail(error) { toast(error.message || "Có lỗi xảy ra", "error"); }
function setBusy(button, busy, text = "Đang xử lý...") {
  if (!button) return; if (!button.dataset.label) button.dataset.label = button.textContent;
  button.disabled = busy; button.textContent = busy ? text : button.dataset.label;
}
function applyTheme(theme = state.user?.theme || "light") {
  const dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.body.classList.toggle("dark", dark);
  document.querySelector('meta[name="theme-color"]').content = dark ? "#10191d" : "#0f766e";
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (state.user?.theme === "system") applyTheme(); });
function setAuthScreen(authenticated) {
  qs("#auth-screen").classList.toggle("hidden", authenticated);
  qs("#app-shell").classList.toggle("hidden", !authenticated);
}
let closing = false;
function logout(locked = false) {
  if(closing)return;closing=true;
  setAuthScreen(false); state.user=null;
  for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close();
  if(locked===true)sessionStorage.setItem('fm8_locked','1');
  endSession(); location.reload();
}
window.addEventListener("auth:expired", () => logout(true));
qsa(".auth-tab").forEach(button => button.addEventListener("click", () => {
  qsa(".auth-tab").forEach(x => x.classList.toggle("active", x === button));
  qs("#login-form").classList.toggle("hidden", button.dataset.authTab !== "login");
  qs("#register-form").classList.toggle("hidden", button.dataset.authTab !== "register");
}));
qs("#login-form").addEventListener("submit", async event => {
  event.preventDefault(); const button = qs("button[type=submit]", event.currentTarget); setBusy(button, true);
  try { const result = await post("/api/auth/login", {...formJSON(event.currentTarget),...loginOptions()}); authStore.accept(result); await enterApp(result.user); }
  catch (error) { fail(error); } finally { setBusy(button, false); }
});
qs("#register-form").addEventListener("submit", async event => {
  event.preventDefault(); const button = qs("button[type=submit]", event.currentTarget); setBusy(button, true);
  try { const result = await post("/api/auth/register", {...formJSON(event.currentTarget),...loginOptions()}); authStore.accept(result); await enterApp(result.user); toast("Tạo tài khoản thành công"); }
  catch (error) { fail(error); } finally { setBusy(button, false); }
});
qs("#demo-login").addEventListener("click", async () => {
  try { const result = await post("/api/auth/login", { email: "demo@example.com", password: "Demo@123",...loginOptions() }); authStore.accept(result); await enterApp(result.user); }
  catch (error) { fail(new Error("Chưa có dữ liệu demo. Hãy chạy: python seed.py")); }
});
qs("#logout-btn").addEventListener("click", () => logout());
async function enterApp(user) {
  state.user = user; applyTheme(); setAuthScreen(true);
  qs("#user-name").textContent = user.full_name; qs("#user-email").textContent = user.email;
  qs("#user-avatar").textContent = user.full_name.trim()[0].toUpperCase();
  sessionStorage.removeItem("fm8_locked"); qs("#login-form").reset(); qs("#register-form").reset();
  await loadGroups(); await loadCashflow(); loadAvatar().catch(()=>{});
}
async function loadGroups() {
  state.groups = await get("/api/groups"); state.memberCache = {};
  if (!state.groupId && state.groups.length) state.groupId = state.groups[0].id;
  if (state.groupId && !state.groups.some(group => group.id === state.groupId)) state.groupId = state.groups[0]?.id || null;
  const options = state.groups.map(group => `<option value="${group.id}">${escapeHTML(group.name)} (${group.member_count})</option>`).join("");
  qs("#group-picker").innerHTML = options || '<option value="">Chưa có nhóm</option>';
  if (state.groupId) qs("#group-picker").value = String(state.groupId);
  qs("#report-scope").innerHTML = '<option value="personal">Cá nhân</option>' + state.groups.map(g => `<option value="${g.id}">Nhóm: ${escapeHTML(g.name)}</option>`).join("");
}
const viewMeta = { manage: ["TỔNG QUAN TÀI CHÍNH", "Quản lý chi tiêu"], reports: ["PHÂN TÍCH DÒNG TIỀN", "Báo cáo tài chính"], goals: ["KẾ HOẠCH TƯƠNG LAI", "Mục tiêu tài chính"], settings: ["TÙY CHỈNH & CỘNG TÁC", "Cài đặt"] };
qsa(".nav-item[data-view]").forEach(button => button.addEventListener("click", async () => {
  const view = button.dataset.view; qsa(".nav-item[data-view]").forEach(x => x.classList.toggle("active", x === button));
  qsa(".view").forEach(x => x.classList.toggle("active", x.id === `view-${view}`));
  qs("#header-eyebrow").textContent = viewMeta[view][0]; qs("#page-title").textContent = viewMeta[view][1];
  closeMobileMenu();
  qsa("[data-mobile-view]").forEach(x => { if (x.dataset.mobileView === view) x.setAttribute("aria-current", "page"); else x.removeAttribute("aria-current"); });
  if (matchMedia("(max-width: 820px)").matches) window.scrollTo(0, 0);
  try { if (view === "reports") await loadReport(); if (view === "goals") await loadGoals(); if (view === "settings") await loadSettings(); }
  catch (error) { fail(error); }
}));
qsa("[data-mobile-view]").forEach(button => button.addEventListener("click", () => {
  qs(`.nav-item[data-view="${button.dataset.mobileView}"]`).click();
}));
qs("#mobile-add").addEventListener("click", async () => {
  if (!state.user || qs("#modal").open || qs("#mobile-add").disabled) return;
  if (state.scope === "group" && !state.groupId) { toast("Hãy tạo hoặc tham gia một nhóm trước", "error"); return; }
  qs('.nav-item[data-view="manage"]').click();
  qsa("[data-subview]").forEach(x => x.classList.toggle("active", x.dataset.subview === "cashflow"));
  qsa(".subview").forEach(x => x.classList.toggle("active", x.id === "subview-cashflow"));
  qs("#mobile-add").disabled = true;
  try { await loadCashflow(); await openTransactionModal(null, todayISO()); } catch (error) { fail(error); } finally { qs("#mobile-add").disabled = false; }
});
qs("#menu-toggle").addEventListener("click", () => { qs(".sidebar").classList.add("open"); qs("#sidebar-overlay").classList.add("open"); });
qs("#sidebar-overlay").addEventListener("click", closeMobileMenu);
function closeMobileMenu() { qs(".sidebar").classList.remove("open"); qs("#sidebar-overlay").classList.remove("open"); }
qs("#refresh-btn").addEventListener("click", async () => { try { await loadGroups(); const active = qs(".view.active").id; if (active === "view-manage") await loadCurrentSubview(); else if (active === "view-reports") await loadReport(); else if (active === "view-goals") await loadGoals(); else await loadSettings(); toast("Đã làm mới dữ liệu"); } catch (error) { fail(error); } });
qsa("[data-scope]").forEach(button => button.addEventListener("click", async () => {
  state.scope = button.dataset.scope; qsa("[data-scope]").forEach(x => x.classList.toggle("active", x === button));
  qs("#group-picker-wrap").classList.toggle("hidden", state.scope !== "group");
  if (state.scope === "group" && !state.groupId) { toast("Hãy tạo hoặc tham gia một nhóm trước", "error"); return; }
  state.selectedDate = null; try { await loadCurrentSubview(); } catch (error) { fail(error); }
}));
qs("#group-picker").addEventListener("change", async event => { state.groupId = Number(event.target.value) || null; state.selectedDate = null; try { await loadCurrentSubview(); } catch (error) { fail(error); } });
qsa("[data-subview]").forEach(button => button.addEventListener("click", async () => {
  qsa("[data-subview]").forEach(x => x.classList.toggle("active", x === button));
  qsa(".subview").forEach(x => x.classList.toggle("active", x.id === `subview-${button.dataset.subview}`));
  try { await loadCurrentSubview(); } catch (error) { fail(error); }
}));
async function loadCurrentSubview() {
  const active = qs("[data-subview].active").dataset.subview;
  if (active === "cashflow") await loadCashflow(); if (active === "savings") await loadSavings(); if (active === "loans") await loadLoans(); if (active === "cash") await loadCash();
}
qs("#prev-month").addEventListener("click", () => { state.month = new Date(state.month.getFullYear(), state.month.getMonth() - 1, 1); state.selectedDate = null; loadCashflow().catch(fail); });
qs("#next-month").addEventListener("click", () => { state.month = new Date(state.month.getFullYear(), state.month.getMonth() + 1, 1); state.selectedDate = null; loadCashflow().catch(fail); });
qs("#today-btn").addEventListener("click", () => { state.month = new Date(); state.selectedDate = todayISO(); loadCashflow().catch(fail); });
qs("#clear-date-filter").addEventListener("click", () => { state.selectedDate = null; renderCalendar(state.calendarDays || {}); renderTransactions(); });
qs("#add-transaction-btn").addEventListener("click", () => openTransactionModal());
async function loadCashflow() {
  if (state.scope === "group" && !state.groupId) return;
  const [from, to] = monthRange(state.month), query = scopeQuery(), suffix = query ? `&${query}` : "";
  const month = `${state.month.getFullYear()}-${String(state.month.getMonth() + 1).padStart(2, "0")}`;
  const [calendar, report, transactions, categories] = await Promise.all([
    get(`/api/reports/calendar?month=${month}${suffix}`), get(`/api/reports/summary?date_from=${from}&date_to=${to}${suffix}`),
    get(`/api/finance/transactions?date_from=${from}&date_to=${to}${suffix}`), get(`/api/finance/categories?${query}`),
  ]);
  state.calendarDays = calendar.days; state.report = report; state.transactions = transactions; state.categories = categories;
  qs("#calendar-title").textContent = new Intl.DateTimeFormat("vi-VN", { month: "long", year: "numeric" }).format(state.month);
  qs("#month-income").textContent = formatMoney(report.total_income, currency()); qs("#month-expense").textContent = formatMoney(report.total_expense, currency()); qs("#month-balance").textContent = formatMoney(report.balance, currency());
  qs("#month-balance").className = report.balance >= 0 ? "money-income" : "money-expense";
  renderCalendar(calendar.days); renderCategories(report); renderTransactions();
}
function renderCalendar(days) {
  const year = state.month.getFullYear(), month = state.month.getMonth(), first = new Date(year, month, 1), startOffset = (first.getDay() + 6) % 7;
  const start = new Date(year, month, 1 - startOffset), cells = [];
  for (let i = 0; i < 42; i++) {
    const day = new Date(start); day.setDate(start.getDate() + i); const iso = toISO(day), info = days[iso], balance = info?.balance || 0;
    cells.push(`<button class="calendar-day ${day.getMonth() !== month ? "outside" : ""} ${iso === todayISO() ? "today" : ""} ${iso === state.selectedDate ? "selected" : ""}" data-date="${iso}" aria-label="${formatDate(iso)}${info ? `, chênh lệch ${formatDailyBalance(balance, currency())}` : ""}" title="${info ? formatDailyBalance(balance, currency()) : formatDate(iso)}"><span class="day-number">${day.getDate()}</span>${info ? `<span class="day-balance ${balance >= 0 ? "positive" : "negative"}"><span class="daily-exact">${formatDailyBalance(balance, currency())}</span><span class="daily-mobile">${formatMoney(balance, currency(), true)}</span></span>` : ""}</button>`);
  }
  qs("#calendar-grid").innerHTML = cells.join("");
  const selected = state.selectedDate;
  qs("#mobile-day-detail").textContent = selected ? `${formatDate(selected)} · Chênh lệch: ${formatDailyBalance(days[selected]?.balance || 0, currency())}` : "Số tiền trên lịch được rút gọn. Chạm vào ngày để xem số chính xác và thêm giao dịch.";
  qsa(".calendar-day", qs("#calendar-grid")).forEach(button => button.addEventListener("click", () => {
    state.selectedDate = button.dataset.date; renderCalendar(days); renderTransactions(); openTransactionModal(null, state.selectedDate);
  }));
}
function renderCategories(report) {
  const expenses = report.by_category.filter(x => x.kind === "expense"), total = report.total_expense || 0;
  let cursor = 0; const parts = expenses.map(item => { const start = cursor, pct = total ? item.amount / total * 100 : 0; cursor += pct; return `${item.color} ${start}% ${cursor}%`; });
  qs("#category-donut").style.background = parts.length ? `conic-gradient(${parts.join(",")})` : "var(--line)";
  qs("#category-donut strong").textContent = formatMoney(total, currency(), true);
  qs("#category-legend").innerHTML = expenses.slice(0, 6).map(item => `<div class="legend-item"><i style="background:${item.color}"></i><span>${escapeHTML(item.category_name)}</span><b>${formatMoney(item.amount, currency(), true).replace(/^\+/, "")}</b></div>`).join("") || '<div class="empty">Chưa có khoản chi</div>';
}
function renderTransactions() {
  const rows = state.selectedDate ? state.transactions.filter(x => x.transaction_date === state.selectedDate) : state.transactions;
  qs("#transaction-list-title").textContent = state.selectedDate ? `Giao dịch ngày ${formatDate(state.selectedDate)}` : "Gần đây trong tháng";
  qs("#clear-date-filter").classList.toggle("hidden", !state.selectedDate);
  qs("#transaction-list").innerHTML = rows.map(item => `<div class="transaction-row"><span class="transaction-icon">${escapeHTML(item.category.icon)}</span><div><b>${escapeHTML(item.title)}</b><small>${escapeHTML(item.category.name)} · ${escapeHTML(item.owner.full_name)}</small></div><div><b>${formatDate(item.transaction_date)}</b><small>${item.group_id ? "Nhóm" : "Cá nhân"}</small></div><div><b class="${item.kind === "income" ? "money-income" : "money-expense"}">${item.kind === "income" ? "+" : "−"}${formatMoney(item.amount, currency())}</b><small>${escapeHTML(item.note || "Không có ghi chú")}</small></div><div class="row-actions"><button data-edit-transaction="${item.id}" title="Sửa">✎</button><button data-delete-transaction="${item.id}" title="Xóa">×</button></div></div>`).join("") || '<div class="empty"><strong>Chưa có giao dịch</strong>Chọn “Thêm giao dịch” để bắt đầu.</div>';
  qsa("[data-edit-transaction]").forEach(button => button.addEventListener("click", () => openTransactionModal(state.transactions.find(x => x.id === Number(button.dataset.editTransaction)))));
  qsa("[data-delete-transaction]").forEach(button => button.addEventListener("click", async () => { if (!confirm("Xóa giao dịch này? Nhật ký vẫn ghi nhận thao tác.")) return; try { await del(`/api/finance/transactions/${button.dataset.deleteTransaction}`); await loadCashflow(); toast("Đã xóa giao dịch"); } catch (error) { fail(error); } }));
}
async function openTransactionModal(item = null, selectedDate = null) {
  let kind = item?.kind || "expense"; await ensureCategories();
  const amountInThousands = item?.amount ? String(item.amount / 1000).replace(".", ",") : "";
  const body = `<form id="transaction-form"><div class="form-grid"><div class="full"><label>Tên khoản</label><input name="title" value="${escapeHTML(item?.title || "")}" required></div><div><label>Loại</label><select name="kind"><option value="expense" ${kind === "expense" ? "selected" : ""}>Khoản chi</option><option value="income" ${kind === "income" ? "selected" : ""}>Khoản thu</option></select></div><div><label>Số tiền (nghìn đồng)</label><input name="amount" type="text" inputmode="decimal" value="${amountInThousands}" placeholder="100 = 100.000 ₫" required><small id="amount-preview">Nhập 10,5 để ghi 10.500 ₫</small></div><div><label>Ngày</label><input name="transaction_date" type="date" value="${item?.transaction_date || selectedDate || todayISO()}" required></div><div><label>Danh mục</label><div class="inline-field"><select name="category_id"></select><button type="button" id="quick-category" class="btn btn--soft" title="Thêm danh mục" aria-label="Thêm danh mục">＋</button><button type="button" id="delete-category" class="btn btn--danger" title="Xóa danh mục đang chọn" aria-label="Xóa danh mục đang chọn">×</button></div></div><div class="full"><label>Ghi chú</label><textarea name="note">${escapeHTML(item?.note || "")}</textarea></div>${state.scope === "personal" && state.groups.length && !item ? `<div class="full"><div class="check-row"><input id="sync-group" type="checkbox"><label for="sync-group">Đồng bộ giao dịch vào nhóm</label></div><div id="sync-group-picker" class="hidden" style="margin-top:10px"><label>Chọn nhóm</label><select name="group_id">${state.groups.map(g => `<option value="${g.id}">${escapeHTML(g.name)}</option>`).join("")}</select></div></div>` : `<input type="hidden" name="group_id" value="${item?.group_id || scopeGroupId() || ""}">`}</div><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">${item ? "Lưu thay đổi" : "Thêm giao dịch"}</button></div></form>`;
  openModal(item ? "CHỈNH SỬA" : "GIAO DỊCH MỚI", item ? "Cập nhật thu · chi" : "Thêm khoản thu · chi", body);
  const form = qs("#transaction-form"), kindSelect = qs('[name="kind"]', form), categorySelect = qs('[name="category_id"]', form), amountInput = qs('[name="amount"]', form), amountPreview = qs("#amount-preview", form), deleteCategoryButton = qs("#delete-category", form);
  const fillCategories = () => { const list = state.categories.filter(c => c.kind === kindSelect.value); categorySelect.innerHTML = list.map(c => `<option value="${c.id}" ${c.id === item?.category.id ? "selected" : ""}>${escapeHTML(c.icon)} ${escapeHTML(c.name)}</option>`).join(""); deleteCategoryButton.disabled = !list.length; };
  fillCategories(); kindSelect.addEventListener("change", fillCategories);
  qs("#sync-group")?.addEventListener("change", event => qs("#sync-group-picker").classList.toggle("hidden", !event.target.checked));
  const updateAmountPreview = () => { try { amountPreview.textContent = formatMoney(parseThousandsInput(amountInput.value), "VND"); amountPreview.className = "money-income"; } catch (error) { amountPreview.textContent = error.message; amountPreview.className = "money-expense"; } };
  amountInput.addEventListener("input", updateAmountPreview); if (amountInput.value) updateAmountPreview();
  qs("#quick-category").addEventListener("click", async () => { const name = prompt("Tên danh mục mới:"); if (!name?.trim()) return; try { const category = await post("/api/finance/categories", { name: name.trim(), kind: kindSelect.value, color: kindSelect.value === "income" ? "#16a34a" : "#f97316", icon: "•", group_id: scopeGroupId() }); state.categories.push(category); fillCategories(); categorySelect.value = category.id; } catch (error) { fail(error); } });
  deleteCategoryButton.addEventListener("click", async () => { const category = state.categories.find(c => c.id === Number(categorySelect.value)); if (!category || !confirm(`Xóa danh mục “${category.name}”?`)) return; try { await del(`/api/finance/categories/${category.id}`); state.categories = state.categories.filter(c => c.id !== category.id); fillCategories(); toast("Đã xóa danh mục"); } catch (error) { fail(error); } });
  form.addEventListener("submit", async event => { event.preventDefault(); const button = qs("button[type=submit]", form), data = formJSON(form); try { data.amount = parseThousandsInput(amountInput.value); } catch (error) { fail(error); amountInput.focus(); return; } if (!data.category_id) { fail(new Error("Hãy chọn hoặc tạo một danh mục")); return; } if (state.scope === "personal" && !qs("#sync-group")?.checked && !item) data.group_id = null; data.category_id = Number(data.category_id); setBusy(button, true); try { item ? await patch(`/api/finance/transactions/${item.id}`, data) : await post("/api/finance/transactions", data); closeModal(); await loadCashflow(); toast(item ? "Đã cập nhật giao dịch" : "Đã thêm giao dịch"); } catch (error) { fail(error); } finally { setBusy(button, false); } });
}
async function ensureCategories() { state.categories = await get(`/api/finance/categories?${scopeQuery()}`); }
qs("#add-saving-btn").addEventListener("click", openSavingModal);
async function loadSavings() {
  if (state.scope === "group" && !state.groupId) return; state.savings = await get(`/api/finance/savings?${scopeQuery()}`);
  const active = state.savings.filter(x => x.status === "active"); qs("#saving-total").textContent = formatMoney(active.reduce((s,x)=>s+x.current_amount,0),currency()); qs("#saving-count").textContent = `${active.length} / ${state.savings.length}`;
  qs("#saving-list").innerHTML = state.savings.map(item => `<article class="card item-card"><div class="item-card__top"><span class="item-card__icon">◈</span><span class="status ${item.status !== "active" ? "closed" : ""}">${item.status === "active" ? "Đang gửi" : item.status === "matured" ? "Đáo hạn" : "Đã rút"}${state.scope === "personal" && item.group_id ? " · Nhóm" : ""}</span></div><h3>${escapeHTML(item.name)}</h3><div class="item-card__amount">${formatMoney(item.current_amount,currency())}</div><div class="detail-grid"><div><small>Ngày gửi</small><b>${formatDate(item.deposit_date)}</b></div><div><small>Đáo hạn</small><b>${formatDate(item.maturity_date)}</b></div><div><small>Lãi suất dự kiến</small><b>${item.expected_interest_rate}% / năm</b></div><div><small>Người quản lý</small><b>${escapeHTML(item.manager_name || "—")}</b></div></div>${item.status === "active" ? `<div class="item-card__actions"><button class="btn btn--soft" data-saving-deposit="${item.id}">＋ Gửi thêm</button><button class="btn btn--ghost" data-saving-withdraw="${item.id}">Rút</button><button class="btn btn--danger" data-saving-close="${item.id}">Đóng</button></div>` : ""}</article>`).join("") || '<div class="card empty"><strong>Chưa có khoản tiết kiệm</strong>Hãy tạo quỹ đầu tiên.</div>';
  renderSavingMembers();
  qsa("[data-saving-deposit]").forEach(b=>b.addEventListener("click",()=>openMovementModal(Number(b.dataset.savingDeposit),"deposit"))); qsa("[data-saving-withdraw]").forEach(b=>b.addEventListener("click",()=>openMovementModal(Number(b.dataset.savingWithdraw),"withdraw"))); qsa("[data-saving-close]").forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Đóng khoản tiết kiệm này?"))return;try{await patch(`/api/finance/savings/${b.dataset.savingClose}/close`);await loadSavings();toast("Đã đóng khoản tiết kiệm");}catch(e){fail(e)}}));
}
async function groupMembers(groupId = state.groupId) {
  state.memberCache ??= {};
  if (!state.memberCache[groupId]) state.memberCache[groupId] = await get(`/api/groups/${groupId}/members`);
  return state.memberCache[groupId];
}
function renderSavingMembers() {
  const card = qs("#saving-member-card"); card.classList.toggle("hidden", state.scope !== "group");
  if (state.scope !== "group") return;
  const rows = {};
  state.savings.filter(x => x.status === "active").forEach(x => { const key = x.manager_id || x.owner_id; rows[key] ??= { name: x.manager_name || "—", total: 0, items: [] }; rows[key].total += x.current_amount; rows[key].items.push(x.name); });
  const total = Object.values(rows).reduce((s, x) => s + x.total, 0);
  qs("#saving-member-summary").innerHTML = Object.values(rows).sort((a, b) => b.total - a.total).map(r => `<div class="member-row"><span><b>${escapeHTML(r.name)}</b><small>${r.items.map(escapeHTML).join(" · ")}</small></span><b>${formatMoney(r.total, currency())}</b></div>`).join("") + (total ? `<div class="member-row member-row--total"><span><b>Tổng tiết kiệm của nhóm</b></span><b>${formatMoney(total, currency())}</b></div>` : '<div class="empty">Nhóm chưa có khoản tiết kiệm đang hoạt động</div>');
}
async function renderLoanMembers() {
  const card = qs("#loan-member-card"); card.classList.toggle("hidden", state.scope !== "group");
  if (state.scope !== "group") return;
  const members = await groupMembers(), rows = {};
  members.forEach(m => { rows[m.user_id] = { name: m.full_name, lent: 0, debt: 0 }; });
  state.loans.filter(x => x.status === "active").forEach(x => { rows[x.owner_id] ??= { name: "Thành viên cũ", lent: 0, debt: 0 }; rows[x.owner_id][x.kind] += x.amount; });
  const lent = Object.values(rows).reduce((s, x) => s + x.lent, 0), debt = Object.values(rows).reduce((s, x) => s + x.debt, 0);
  qs("#loan-member-summary").innerHTML = `<div class="member-row member-row--head"><span>Thành viên</span><span class="member-cols"><span>Cho vay</span><span>Đang nợ</span></span></div>` + Object.values(rows).map(r => `<div class="member-row"><span><b>${escapeHTML(r.name)}</b></span><span class="member-cols"><b class="money-income">${formatMoney(r.lent, currency())}</b><b class="money-expense">${formatMoney(r.debt, currency())}</b></span></div>`).join("") + `<div class="member-row member-row--total"><span><b>Tổng cả nhóm</b></span><span class="member-cols"><b class="money-income">${formatMoney(lent, currency())}</b><b class="money-expense">${formatMoney(debt, currency())}</b></span></div>`;
}
function bindThousandsInput(form, name, { allowZero = false } = {}) {
  const input = qs(`[name="${name}"]`, form), preview = qs(`[data-money-preview="${name}"]`, form);
  const read = () => {
    const raw = input.value.trim().replace(",", ".");
    if (allowZero && (raw === "" || raw === "0")) return 0;
    return parseThousandsInput(input.value);
  };
  const update = () => {
    try { preview.textContent = formatMoney(read(), "VND"); preview.className = "money-income"; }
    catch (error) { preview.textContent = error.message; preview.className = "money-expense"; }
  };
  input.addEventListener("input", update); update();
  return { input, read };
}
async function openSavingModal() {
  let managerField = `<div><label>Người quản lý</label><input name="manager_name" value="${escapeHTML(state.user.full_name)}"></div>`;
  if (state.scope === "group" && state.groupId) { try { const members = await groupMembers(); managerField = `<div><label>Người quản lý</label><select name="manager_id">${members.map(m => `<option value="${m.user_id}" ${m.user_id === state.user.id ? "selected" : ""}>${escapeHTML(m.full_name)}</option>`).join("")}</select></div>`; } catch (error) { fail(error); return; } }
  const body=`<form id="saving-form"><div class="form-grid"><div class="full"><label>Tên khoản tiết kiệm</label><input name="name" required placeholder="Quỹ dự phòng"></div><div><label>Số tiền ban đầu (nghìn đồng)</label><input name="initial_amount" type="text" inputmode="decimal" placeholder="100 = 100.000 ₫" required><small data-money-preview="initial_amount">Nhập 10,5 để ghi 10.500 ₫</small></div>${managerField}<div><label>Ngày gửi</label><input name="deposit_date" type="date" value="${todayISO()}" required></div><div><label>Ngày đáo hạn</label><input name="maturity_date" type="date"></div><div><label>Lãi suất dự kiến (%/năm)</label><input name="expected_interest_rate" type="number" min="0" step="0.1" value="0"></div><input name="group_id" type="hidden" value="${scopeGroupId() || ""}"></div><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">Thêm khoản</button></div></form>`;
  openModal("TÍCH LŨY", "Thêm khoản tiết kiệm", body);
  const form = qs("#saving-form"), amount = bindThousandsInput(form, "initial_amount");
  form.addEventListener("submit",async e=>{e.preventDefault();const btn=qs("button[type=submit]",form),data=formJSON(form);try{data.initial_amount=amount.read()}catch(x){fail(x);amount.input.focus();return}if(data.manager_id)data.manager_id=Number(data.manager_id);setBusy(btn,true);try{await post("/api/finance/savings",data);closeModal();await loadSavings();toast("Đã thêm khoản tiết kiệm");}catch(x){fail(x)}finally{setBusy(btn,false)}});
}
function openMovementModal(id,kind){
  const item=state.savings.find(x=>x.id===id);
  const body=`<form id="movement-form" class="stack"><div><label>Số tiền ${kind==="deposit"?"gửi thêm":"rút"} (nghìn đồng)</label><input name="amount" type="text" inputmode="decimal" placeholder="100 = 100.000 ₫" required><small data-money-preview="amount">Nhập 10,5 để ghi 10.500 ₫</small></div><div><label>Ngày</label><input name="movement_date" type="date" value="${todayISO()}" required></div><div><label>Ghi chú</label><textarea name="note"></textarea></div><input name="kind" type="hidden" value="${kind}"><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">Xác nhận</button></div></form>`;
  openModal("TIẾT KIỆM",`${kind==="deposit"?"Gửi thêm vào":"Rút từ"} ${item.name}`,body);
  const form=qs("#movement-form"),amount=bindThousandsInput(form,"amount");
  form.addEventListener("submit",async e=>{e.preventDefault();const data=formJSON(form);try{data.amount=amount.read()}catch(x){fail(x);amount.input.focus();return}try{await post(`/api/finance/savings/${id}/movements`,data);closeModal();await loadSavings();toast("Đã cập nhật số dư") }catch(x){fail(x)}});
}
qs("#add-loan-btn").addEventListener("click",openLoanModal); qs("#show-lent").addEventListener("click",()=>setLoanFilter("lent")); qs("#show-debt").addEventListener("click",()=>setLoanFilter("debt")); qsa("[data-loan-filter]").forEach(b=>b.addEventListener("click",()=>setLoanFilter(b.dataset.loanFilter)));
function setLoanFilter(filter){state.loanFilter=filter;qsa("[data-loan-filter]").forEach(b=>b.classList.toggle("active",b.dataset.loanFilter===filter));renderLoans()}
async function loadLoans(){if(state.scope==="group"&&!state.groupId)return;state.loans=await get(`/api/finance/loans?${scopeQuery()}`);qs("#lent-total").textContent=formatMoney(state.loans.filter(x=>x.kind==="lent"&&x.status==="active").reduce((s,x)=>s+x.amount,0),currency());qs("#debt-total").textContent=formatMoney(state.loans.filter(x=>x.kind==="debt"&&x.status==="active").reduce((s,x)=>s+x.amount,0),currency());renderLoans();await renderLoanMembers()}
function renderLoans(){const list=state.loanFilter==="all"?state.loans:state.loans.filter(x=>x.kind===state.loanFilter);qs("#loan-list").innerHTML=list.map(item=>`<article class="card item-card"><div class="item-card__top"><span class="item-card__icon" style="background:${item.kind==="lent"?"var(--income-soft)":"var(--expense-soft)"}">${item.kind==="lent"?"↗":"↙"}</span><span class="status ${item.status}">${item.status==="active"?"Chưa tất toán":"Đã tất toán"}${state.scope==="personal"&&item.group_id?" · Nhóm":""}</span></div><h3>${escapeHTML(item.counterparty)}</h3><div class="item-card__amount ${item.kind==="lent"?"money-income":"money-expense"}">${formatMoney(item.amount,currency())}</div><div class="detail-grid"><div><small>${item.kind==="lent"?"Ngày cho vay":"Ngày vay nợ"}</small><b>${formatDate(item.start_date)}</b></div><div><small>Ngày dự kiến</small><b>${formatDate(item.due_date)}</b></div><div><small>Lãi suất</small><b>${item.interest_rate}%</b></div><div><small>Loại</small><b>${item.kind==="lent"?"Cho vay":"Khoản nợ"}</b></div></div>${item.status==="active"?`<div class="item-card__actions"><button class="btn btn--soft" data-settle-loan="${item.id}">Đánh dấu tất toán</button><button class="btn btn--danger" data-delete-loan="${item.id}">Xóa</button></div>`:""}</article>`).join("")||'<div class="card empty"><strong>Chưa có dữ liệu</strong>Thêm khoản cho vay hoặc khoản nợ.</div>';qsa("[data-settle-loan]").forEach(b=>b.addEventListener("click",async()=>{try{await patch(`/api/finance/loans/${b.dataset.settleLoan}/settle`);await loadLoans();toast("Đã tất toán") }catch(e){fail(e)}}));qsa("[data-delete-loan]").forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Xóa khoản này?"))return;try{await del(`/api/finance/loans/${b.dataset.deleteLoan}`);await loadLoans()}catch(e){fail(e)}}))}
function openLoanModal(){
  const body=`<form id="loan-form"><div class="form-grid"><div><label>Loại</label><select name="kind"><option value="lent">Cho vay</option><option value="debt">Khoản nợ</option></select></div><div><label>Người vay / chủ nợ</label><input name="counterparty" required></div><div><label>Số tiền (nghìn đồng)</label><input name="amount" type="text" inputmode="decimal" placeholder="100 = 100.000 ₫" required><small data-money-preview="amount">Nhập 10,5 để ghi 10.500 ₫</small></div><div><label>Lãi suất (%)</label><input name="interest_rate" type="number" min="0" step="0.1" value="0"></div><div><label>Ngày bắt đầu</label><input name="start_date" type="date" value="${todayISO()}" required></div><div><label>Ngày dự kiến</label><input name="due_date" type="date"></div><div class="full"><label>Ghi chú</label><textarea name="note"></textarea></div><input name="group_id" type="hidden" value="${scopeGroupId()||""}"></div><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">Thêm khoản</button></div></form>`;
  openModal("CÔNG NỢ","Thêm khoản cho vay / nợ",body);
  const form=qs("#loan-form"),amount=bindThousandsInput(form,"amount");
  form.addEventListener("submit",async e=>{e.preventDefault();const data=formJSON(form);try{data.amount=amount.read()}catch(x){fail(x);amount.input.focus();return}try{await post("/api/finance/loans",data);closeModal();await loadLoans();toast("Đã thêm khoản") }catch(x){fail(x)}});
}
function setReportDates(period){const now=new Date();let from,to;if(period==="week")[from,to]=weekRange(now);else if(period==="year"){from=`${now.getFullYear()}-01-01`;to=`${now.getFullYear()}-12-31`}else [from,to]=monthRange(now);qs("#report-from").value=from;qs("#report-to").value=to}
qs("#report-period").addEventListener("change",e=>{if(e.target.value!=="custom")setReportDates(e.target.value)});qs("#run-report-btn").addEventListener("click",()=>loadReport().catch(fail));
async function loadReport(){if(!qs("#report-from").value)setReportDates("month");const from=qs("#report-from").value,to=qs("#report-to").value,scope=qs("#report-scope").value,suffix=scope!=="personal"?`&group_id=${scope}`:"";state.report=await get(`/api/reports/summary?date_from=${from}&date_to=${to}${suffix}`);renderReport(state.report,scope);await loadCashStats()}
function renderReport(report,scope){qs("#report-income").textContent=formatMoney(report.total_income,currency());qs("#report-expense").textContent=formatMoney(report.total_expense,currency());qs("#report-balance").textContent=formatMoney(report.balance,currency());const days={};report.by_day.forEach(x=>{days[x.date]??={income:0,expense:0};days[x.date][x.kind]=x.amount});const max=Math.max(1,...Object.values(days).flatMap(x=>[x.income,x.expense]));qs("#trend-chart").innerHTML=Object.entries(days).map(([date,v])=>`<div class="bar-day"><i class="income" style="height:${v.income/max*100}%" title="Thu ${formatMoney(v.income,currency())}"></i><i class="expense" style="height:${v.expense/max*100}%" title="Chi ${formatMoney(v.expense,currency())}"></i><span>${date.slice(8)}</span></div>`).join("")||'<div class="empty">Chưa có dữ liệu trong giai đoạn này</div>';const catMax=Math.max(1,...report.by_category.map(x=>x.amount));qs("#report-categories").innerHTML=report.by_category.map(x=>`<div class="rank-row"><span>${escapeHTML(x.category_name)} <small>${x.kind==="income"?"thu":"chi"}</small></span><div class="rank-track"><i style="width:${x.amount/catMax*100}%;background:${x.color}"></i></div><b>${formatMoney(x.amount,currency(),true).replace(/^\+/,"")}</b></div>`).join("")||'<div class="empty">Chưa có dữ liệu</div>';const memberCard=qs("#member-report-card");memberCard.classList.toggle("hidden",scope==="personal");if(scope!=="personal"){const mmax=Math.max(1,...report.by_member.map(x=>x.amount));qs("#member-report").innerHTML=report.by_member.map(x=>`<div class="rank-row"><span>${escapeHTML(x.full_name)} · ${x.kind==="income"?"Thu":"Chi"}</span><div class="rank-track"><i style="width:${x.amount/mmax*100}%;background:${x.kind==="income"?"var(--income)":"var(--expense)"}"></i></div><b>${formatMoney(x.amount,currency())}</b></div>`).join("")||'<div class="empty">Chưa có dữ liệu thành viên</div>'}}
qs("#export-report-btn").addEventListener("click",()=>{if(!state.report)return;const rows=[["Từ ngày",state.report.date_from],["Đến ngày",state.report.date_to],["Tổng thu",state.report.total_income],["Tổng chi",state.report.total_expense],["Số dư",state.report.balance],[],["Danh mục","Loại","Số tiền"],...state.report.by_category.map(x=>[x.category_name,x.kind,x.amount])];downloadCSV(`bao-cao-${state.report.date_from}-${state.report.date_to}.csv`,rows)});
qs("#add-goal-btn").addEventListener("click",()=>openGoalModal());
async function loadGoals(){state.goals=await get("/api/goals");qs("#goal-target-total").textContent=formatMoney(state.goals.reduce((s,x)=>s+x.target_amount,0),currency());qs("#goal-saved-total").textContent=formatMoney(state.goals.reduce((s,x)=>s+x.saved_amount,0),currency());qs("#goal-list").innerHTML=state.goals.map(item=>{const pct=Math.min(100,item.saved_amount/item.target_amount*100);return`<article class="card goal-card"><span class="item-card__icon">◎</span><h3>${escapeHTML(item.name)}</h3><div class="target">${formatMoney(item.target_amount,currency())}</div><div class="progress"><i style="width:${pct}%"></i></div><div class="goal-meta"><span>Đã có ${formatMoney(item.saved_amount,currency())}</span><b>${pct.toFixed(0)}%</b></div><div class="detail-grid" style="margin-top:15px"><div><small>Hạn mục tiêu</small><b>${formatDate(item.target_date)}</b></div><div><small>Còn thiếu</small><b>${formatMoney(Math.max(0,item.target_amount-item.saved_amount),currency())}</b></div></div><div class="item-card__actions"><button class="btn btn--soft" data-edit-goal="${item.id}">Cập nhật</button><button class="btn btn--danger" data-delete-goal="${item.id}">Xóa</button></div></article>`}).join("")||'<div class="card empty"><strong>Chưa có mục tiêu</strong>Bắt đầu lập kế hoạch cho điều bạn mong muốn.</div>';qsa("[data-edit-goal]").forEach(b=>b.addEventListener("click",()=>openGoalModal(state.goals.find(x=>x.id===Number(b.dataset.editGoal)))));qsa("[data-delete-goal]").forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Xóa mục tiêu này?"))return;try{await del(`/api/goals/${b.dataset.deleteGoal}`);await loadGoals()}catch(e){fail(e)}}))}
function openGoalModal(item=null){
  const targetInThousands=item?.target_amount?String(item.target_amount/1000).replace(".",","):"",savedInThousands=item?.saved_amount?String(item.saved_amount/1000).replace(".",","):"";
  const body=`<form id="goal-form"><div class="form-grid"><div class="full"><label>Mục tiêu làm gì?</label><input name="name" value="${escapeHTML(item?.name||"")}" required placeholder="Mua xe, du lịch..."></div><div><label>Chi phí dự kiến (nghìn đồng)</label><input name="target_amount" type="text" inputmode="decimal" value="${targetInThousands}" placeholder="100 = 100.000 ₫" required><small data-money-preview="target_amount">Nhập 10,5 để ghi 10.500 ₫</small></div><div><label>Đã tích lũy (nghìn đồng)</label><input name="saved_amount" type="text" inputmode="decimal" value="${savedInThousands}" placeholder="Để trống nếu chưa tích lũy"><small data-money-preview="saved_amount">0 ₫</small></div><div><label>Ngày mục tiêu</label><input name="target_date" type="date" value="${item?.target_date||""}"></div><div class="full"><label>Ghi chú</label><textarea name="note">${escapeHTML(item?.note||"")}</textarea></div></div><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">${item?"Lưu":"Thêm mục tiêu"}</button></div></form>`;
  openModal("MỤC TIÊU",item?"Cập nhật mục tiêu":"Thêm mục tiêu tài chính",body);
  const form=qs("#goal-form"),target=bindThousandsInput(form,"target_amount"),saved=bindThousandsInput(form,"saved_amount",{allowZero:true});
  form.addEventListener("submit",async e=>{e.preventDefault();const data=formJSON(form);try{data.target_amount=target.read();data.saved_amount=saved.read()}catch(x){fail(x);return}try{item?await patch(`/api/goals/${item.id}`,data):await post("/api/goals",data);closeModal();await loadGoals();toast("Đã lưu mục tiêu") }catch(x){fail(x)}});
}
qs("#preferences-form").addEventListener("submit",async e=>{e.preventDefault();try{state.user=await patch("/api/settings/preferences",formJSON(e.currentTarget));applyTheme();toast("Đã lưu tùy chọn") }catch(x){fail(x)}});qs("#password-form").addEventListener("submit",async e=>{e.preventDefault();try{const form=e.currentTarget;await post("/api/settings/change-password",formJSON(form));form.reset();alert("Đổi mật khẩu thành công. Vui lòng đăng nhập lại.");logout() }catch(x){fail(x)}});qs("#create-group-btn").addEventListener("click",openGroupModal);qs("#quick-create-group-btn").addEventListener("click",openGroupModal);qs("#group-search-btn").addEventListener("click",searchGroups);qs("#group-search-input").addEventListener("keydown",e=>{if(e.key==="Enter")searchGroups()});
async function loadSettings(){loadSecurity().catch(fail);await loadGroups();qs('[name="currency"]',qs("#preferences-form")).value=state.user.currency;qs('[name="theme"]',qs("#preferences-form")).value=state.user.theme;const logs=await get("/api/reports/logs?limit=80");qs("#audit-log-list").innerHTML=logs.map(x=>`<div class="timeline-item"><b>${escapeHTML(x.detail)}</b><small>${new Date(x.created_at).toLocaleString("vi-VN")}</small></div>`).join("")||'<div class="empty">Chưa có hoạt động</div>';renderGroupAdmin()}
function renderGroupAdmin(){qs("#group-admin-list").innerHTML=state.groups.map(g=>`<details class="group-panel" data-group-panel="${g.id}"><summary>${escapeHTML(g.name)} · <span class="code-pill">${g.join_code}</span> · ${g.member_count} thành viên</summary><div class="group-panel__body"><div class="empty">Mở nhóm để tải thành viên...</div></div></details>`).join("")||'<div class="empty"><strong>Bạn chưa tham gia nhóm nào</strong>Tạo nhóm hoặc tìm kiếm để tham gia.</div>';qsa("[data-group-panel]").forEach(d=>d.addEventListener("toggle",()=>{if(d.open)loadGroupPanel(Number(d.dataset.groupPanel),d).catch(fail)}))}
async function loadGroupPanel(id,details){const group=state.groups.find(x=>x.id===id),isLeader=group.role==="leader";const [members,requests,logs]=await Promise.all([get(`/api/groups/${id}/members`),isLeader?get(`/api/groups/${id}/join-requests`):Promise.resolve([]),get(`/api/reports/logs?group_id=${id}&limit=30`)]);details.querySelector(".group-panel__body").innerHTML=`${requests.length?`<h4>Yêu cầu chờ duyệt</h4>${requests.map(r=>`<div class="request-row"><span><b>${escapeHTML(r.full_name)}</b><small>${escapeHTML(r.email)}</small></span><span><button class="btn btn--soft btn--small" data-review="${r.id}" data-action="approve">Duyệt</button> <button class="btn btn--danger btn--small" data-review="${r.id}" data-action="reject">Từ chối</button></span></div>`).join("")}`:""}${isLeader?`<h4>Thêm thành viên</h4><form class="group-search" data-add-member-form><input name="email" type="email" required placeholder="Email tài khoản đã đăng ký"><button class="btn btn--soft">＋ Thêm vào nhóm</button></form>`:""}<h4>Thành viên</h4>${members.map(m=>`<div class="member-row"><span><b>${escapeHTML(m.full_name)}</b><small>${escapeHTML(m.email)} · ${m.role==="leader"?"Trưởng nhóm":"Thành viên"}</small></span>${isLeader&&m.user_id!==state.user.id?`<span><button class="btn btn--soft btn--small" data-promote="${m.user_id}" data-role="${m.role==="leader"?"member":"leader"}">${m.role==="leader"?"Hạ quyền":"Cấp trưởng nhóm"}</button> <button class="btn btn--danger btn--small" data-remove-member="${m.user_id}">Xóa</button></span>`:""}</div>`).join("")}<h4>Nhật ký nhóm</h4><div class="timeline">${logs.slice(0,10).map(x=>`<div class="timeline-item"><b>${escapeHTML(x.actor_name)}: ${escapeHTML(x.detail)}</b><small>${new Date(x.created_at).toLocaleString("vi-VN")}</small></div>`).join("")||'<div class="empty">Chưa có hoạt động</div>'}</div>`;qs("[data-add-member-form]",details)?.addEventListener("submit",async e=>{e.preventDefault();const form=e.currentTarget,btn=qs("button",form);setBusy(btn,true);try{const added=await post(`/api/groups/${id}/members`,formJSON(form));await loadGroups();await loadGroupPanel(id,details);toast(`Đã thêm ${added.full_name} vào nhóm`)}catch(x){fail(x)}finally{setBusy(btn,false)}});qsa("[data-review]",details).forEach(b=>b.addEventListener("click",async()=>{try{await api(`/api/groups/${id}/join-requests/${b.dataset.review}?action=${b.dataset.action}`,{method:"PATCH"});await loadGroups();await loadGroupPanel(id,details);toast("Đã xử lý yêu cầu") }catch(e){fail(e)}}));qsa("[data-promote]",details).forEach(b=>b.addEventListener("click",async()=>{try{await api(`/api/groups/${id}/members/${b.dataset.promote}/role?role=${b.dataset.role}`,{method:"PATCH"});await loadGroups();await loadGroupPanel(id,details)}catch(e){fail(e)}}));qsa("[data-remove-member]",details).forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Xóa thành viên khỏi nhóm?"))return;try{await del(`/api/groups/${id}/members/${b.dataset.removeMember}`);await loadGroups();renderGroupAdmin()}catch(e){fail(e)}}))}
async function searchGroups(){const q=qs("#group-search-input").value.trim();if(!q)return;try{const rows=await get(`/api/groups/search?q=${encodeURIComponent(q)}`);qs("#group-search-results").innerHTML=rows.map(g=>`<div class="search-result"><span><b>${escapeHTML(g.name)}</b><small>${escapeHTML(g.description||"Không có mô tả")} · Mã ${g.join_code} · ${g.member_count} thành viên</small></span>${g.role?'<span class="status">Đã tham gia</span>':`<button class="btn btn--soft btn--small" data-join-group="${g.id}">Xin tham gia</button>`}</div>`).join("")||'<div class="empty">Không tìm thấy nhóm phù hợp</div>';qsa("[data-join-group]").forEach(b=>b.addEventListener("click",async()=>{try{await post(`/api/groups/${b.dataset.joinGroup}/join-requests`,{});toast("Đã gửi yêu cầu tham gia");b.disabled=true;b.textContent="Đang chờ duyệt"}catch(e){fail(e)}}))}catch(e){fail(e)}}
function openGroupModal(){const body=`<form id="group-form" class="stack"><div><label>Tên nhóm</label><input name="name" required placeholder="Gia đình của tôi"></div><div><label>Mô tả</label><textarea name="description" placeholder="Mục đích và quy ước chung"></textarea></div><div class="form-actions"><button type="button" class="btn btn--ghost" data-close-modal>Hủy</button><button class="btn btn--primary">Tạo nhóm</button></div></form>`;openModal("NHÓM GIA ĐÌNH","Tạo nhóm mới",body);qs("#group-form").addEventListener("submit",async e=>{e.preventDefault();try{const g=await post("/api/groups",formJSON(e.currentTarget));state.groupId=g.id;closeModal();await loadSettings();toast(`Đã tạo nhóm. Mã tham gia: ${g.join_code}`)}catch(x){fail(x)}})}
async function loadCash(){
  if(state.scope==="group"&&!state.groupId)return;
  const data=await get(`/api/cash/overview?${scopeQuery()}`),group=state.scope==="group",t=data.totals;
  qs("#cash-title").textContent=group?"Tiền từng thành viên đang cầm":"Toàn bộ số tiền bạn đang có";
  qs("#cash-total-label").textContent=group?"Tổng tiền cả nhóm đang cầm":"Tiền đang có";
  qs("#cash-total").textContent=formatMoney(t.current,currency());qs("#cash-total").className=t.current<0?"money-expense":"";
  const missing=data.members.filter(m=>!m.snapshot_date).length;
  qs("#cash-total-note").textContent=missing?`${missing} người chưa khai báo thống kê`:"Tính từ lần thống kê gần nhất";
  qs("#cash-saving-total").textContent=formatMoney(t.saving_active,currency());
  qs("#cash-loan-total").textContent=`${formatMoney(t.lent_active,currency(),true).replace(/^\+/,"")} · ${formatMoney(t.debt_active,currency(),true).replace(/^\+/,"")}`;
  qs("#cash-loan-note").textContent=`Cho vay ${formatMoney(t.lent_active,currency())} · Nợ ${formatMoney(t.debt_active,currency())}`;
  qs("#cash-member-list").innerHTML=data.members.map(m=>`<article class="card item-card cash-card"><div class="item-card__top"><span class="item-card__icon">${escapeHTML(m.full_name.trim()[0]?.toUpperCase()||"?")}</span><span class="status ${m.snapshot_date?"":"closed"}">${m.snapshot_date?`Thống kê ${formatDate(m.snapshot_date)}`:"Chưa thống kê"}</span></div><h3>${escapeHTML(m.full_name)}</h3><div class="item-card__amount ${m.current<0?"money-expense":""}">${formatMoney(m.current,currency())}</div><div class="detail-grid"><div><small>Số tiền lúc thống kê</small><b>${formatMoney(m.snapshot_amount,currency())}</b></div><div><small>Thu sau thống kê</small><b class="money-income">+${formatMoney(m.income,currency())}</b></div><div><small>Chi sau thống kê</small><b class="money-expense">−${formatMoney(m.expense,currency())}</b></div><div><small>Gửi tiết kiệm</small><b class="money-expense">−${formatMoney(m.saving_out,currency())}</b></div><div><small>Rút / tất toán tiết kiệm</small><b class="money-income">+${formatMoney(m.saving_in,currency())}</b></div><div><small>Tiết kiệm đang quản lý</small><b>${formatMoney(m.saving_active,currency())} (${m.saving_count} khoản)</b></div><div><small>Đang cho vay</small><b class="money-income">${formatMoney(m.lent_active,currency())}</b></div><div><small>Đang nợ</small><b class="money-expense">${formatMoney(m.debt_active,currency())}</b></div></div></article>`).join("")||'<div class="card empty">Chưa có dữ liệu</div>';
}
qs("#go-cash-stat-btn").addEventListener("click",()=>{qs("#report-scope").value=state.scope==="group"&&state.groupId?String(state.groupId):"personal";qs('.nav-item[data-view="reports"]').click();setTimeout(()=>qs("#cash-stat-card").scrollIntoView({behavior:"smooth"}),300)});
qs("#report-scope").addEventListener("change",()=>loadCashStats().catch(fail));
async function loadCashStats(){
  const scope=qs("#report-scope").value,groupId=scope==="personal"?null:Number(scope),form=qs("#cash-stat-form");
  if(!form.snapshot_date.value)form.snapshot_date.value=todayISO();
  const group=groupId?state.groups.find(g=>g.id===groupId):null,isLeader=group?.role==="leader";
  qs("#cash-stat-scope").textContent=group?`Nhóm: ${group.name}`:"Cá nhân";
  const people=groupId?await groupMembers(groupId):[{user_id:state.user.id,full_name:state.user.full_name}];
  const [history,overview]=await Promise.all([get(`/api/cash/snapshots${groupId?`?group_id=${groupId}`:""}`),get(`/api/cash/overview${groupId?`?group_id=${groupId}`:""}`)]);
  const current=Object.fromEntries(overview.members.map(m=>[m.user_id,m.current]));
  qs("#cash-stat-entries").innerHTML=people.map(p=>{const editable=!groupId||isLeader||p.user_id===state.user.id;return`<div class="member-row"><span><b>${escapeHTML(p.full_name)}</b><small>Ứng dụng đang tính: ${formatMoney(current[p.user_id]||0,currency())}</small></span><span class="cash-input"><input name="cash_${p.user_id}" data-user-id="${p.user_id}" type="text" inputmode="decimal" placeholder="Số tiền (nghìn đồng)" ${editable?"":"disabled"}><small data-money-preview="cash_${p.user_id}">${editable?"Để trống nếu không khai báo":"Chỉ trưởng nhóm khai báo"}</small></span></div>`}).join("");
  qsa("[data-user-id]",form).forEach(input=>input.addEventListener("input",()=>{const preview=qs(`[data-money-preview="${input.name}"]`,form);try{preview.textContent=formatMoney(readCash(input),"VND");preview.className="money-income"}catch(e){preview.textContent=e.message;preview.className="money-expense"}}));
  qs("#cash-stat-history").innerHTML=history.map(h=>`<div class="member-row"><span><b>${formatDate(h.snapshot_date)} · ${escapeHTML(h.full_name)}</b><small>${escapeHTML(h.note||"Không có ghi chú")}</small></span><span><b>${formatMoney(h.amount,currency())}</b> ${!groupId||isLeader||h.user_id===state.user.id?`<button class="btn btn--danger btn--small" type="button" data-delete-snapshot="${h.id}">Xóa</button>`:""}</span></div>`).join("")||'<div class="empty">Chưa có lần thống kê nào</div>';
  qsa("[data-delete-snapshot]").forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Xóa bản thống kê này?"))return;try{await del(`/api/cash/snapshots/${b.dataset.deleteSnapshot}`);await loadCashStats();toast("Đã xóa thống kê")}catch(e){fail(e)}}));
  form.dataset.groupId=groupId||"";
}
function readCash(input){const raw=input.value.trim().replace(",",".");if(raw==="0")return 0;return parseThousandsInput(input.value)}
qs("#cash-stat-form").addEventListener("submit",async e=>{e.preventDefault();const form=e.currentTarget,btn=qs("button[type=submit]",form),entries=[];try{for(const input of qsa("[data-user-id]",form)){if(input.disabled||!input.value.trim())continue;entries.push({user_id:Number(input.dataset.userId),amount:readCash(input)})}}catch(x){fail(x);return}if(!entries.length){fail(new Error("Hãy nhập số tiền cho ít nhất một người"));return}setBusy(btn,true);try{await post("/api/cash/snapshots",{snapshot_date:form.snapshot_date.value,note:form.note.value||null,group_id:Number(form.dataset.groupId)||null,entries});qsa("[data-user-id]",form).forEach(i=>i.value="");await loadCashStats();toast("Đã lưu thống kê. Tab Nguồn tiền đã được cập nhật.")}catch(x){fail(x)}finally{setBusy(btn,false)}});
const modal=qs("#modal");function openModal(eyebrow,title,body){qs("#modal-eyebrow").textContent=eyebrow;qs("#modal-title").textContent=title;qs("#modal-body").innerHTML=body;modal.showModal();qsa("[data-close-modal]",modal).forEach(b=>b.addEventListener("click",closeModal))}function closeModal(){if(modal.open)modal.close();qs("#modal-body").innerHTML=""}modal.addEventListener("click",e=>{if(e.target===modal)closeModal()});modal.addEventListener("cancel",()=>setTimeout(()=>{qs("#modal-body").innerHTML=""},0));
setupSecurity({enterApp,logout,toast,fail});
if(sessionStorage.getItem('fm8_locked'))qs('#lock-notice').classList.remove('hidden');
(async function boot(){if(!authStore.session)return;try{const user=await restore();await enterApp(user||await get('/api/auth/me'));}catch(error){if(error.status===401){if(authStore.session)logout(true);else qs('#lock-notice').classList.remove('hidden');}else fail(error);}})();
