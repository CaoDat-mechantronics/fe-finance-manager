import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { formatDailyBalance, parseThousandsInput } from "../assets/js/utils.js";
const appSource = readFileSync(new URL("../assets/js/app.js", import.meta.url), "utf8");
test("daily calendar balance is exact and not compacted", () => {
  assert.equal(formatDailyBalance(2_000_000 - 10_500), "1.989.500 ₫");
  assert.equal(formatDailyBalance(10_500 - 2_000_000), "-1.989.500 ₫");
});
test("transaction amount input keeps v1.0.1 thousand-unit behavior", () => {
  assert.equal(parseThousandsInput("100"), 100_000);
  assert.equal(parseThousandsInput("10,5"), 10_500);
  assert.equal(parseThousandsInput("10.5"), 10_500);
  assert.throws(() => parseThousandsInput("abc"), /không hợp lệ/);
});
test("requested finance forms use thousand-unit inputs with previews", () => {
  for (const field of ["initial_amount", "amount", "target_amount", "saved_amount"]) {
    assert.match(appSource, new RegExp(`data-money-preview=\\"${field}\\"`));
  }
  assert.match(appSource, /bindThousandsInput\(form,\s*"initial_amount"\)/);
  assert.match(appSource, /bindThousandsInput\(form,\s*"amount"\)/);
  assert.match(appSource, /bindThousandsInput\(form,\s*"target_amount"\)/);
  assert.match(appSource, /bindThousandsInput\(form,\s*"saved_amount",\s*\{allowZero:true\}\)/);
});
test("new goal button does not pass the click event as the goal being edited", () => {
  assert.match(appSource, /add-goal-btn"\)\.addEventListener\("click",\(\)=>openGoalModal\(\)\)/);
  assert.doesNotMatch(appSource, /add-goal-btn"\)\.addEventListener\("click",openGoalModal\)/);
});
