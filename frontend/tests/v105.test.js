import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const appSource = readFileSync(new URL("../assets/js/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
test("manage view has the 4th tab Nguồn tiền", () => {
  assert.match(html, /<button data-subview="cash">Nguồn tiền<\/button>/);
  assert.match(html, /id="subview-cash"/);
  assert.match(appSource, /if \(active === "cash"\) await loadCash\(\);/);
  assert.match(appSource, /\/api\/cash\/overview\?/);
});
test("existing tabs are kept", () => {
  for (const tab of ["cashflow", "savings", "loans"]) assert.match(html, new RegExp(`data-subview="${tab}"`));
});
test("reports view has cash statistics form", () => {
  assert.match(html, /id="cash-stat-form"/);
  assert.match(html, /name="snapshot_date"/);
  assert.match(appSource, /post\("\/api\/cash\/snapshots"/);
});
test("group savings and loans show per-member summaries", () => {
  assert.match(html, /id="saving-member-summary"/);
  assert.match(html, /id="loan-member-summary"/);
  assert.match(appSource, /Tổng tiết kiệm của nhóm/);
  assert.match(appSource, /Tổng cả nhóm/);
  assert.match(appSource, /<select name="manager_id">/);
});
