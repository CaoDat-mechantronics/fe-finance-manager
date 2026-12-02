import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const appSource = readFileSync(new URL("../assets/js/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
test("web name is Family Money", () => {
  assert.match(html, /<title>Family Money<\/title>/);
  assert.equal((html.match(/Family<br><b>Money<\/b>/g) || []).length, 2);
  assert.match(html, /Family <b>Money<\/b>/);
  assert.doesNotMatch(html, /Thịnh Vượng/);
});
test("group search and join request remain available", () => {
  assert.match(appSource, /\/api\/groups\/search\?q=/);
  assert.match(appSource, /\/api\/groups\/\$\{b\.dataset\.joinGroup\}\/join-requests/);
});
test("leader-only add member form posts to group members endpoint", () => {
  assert.match(appSource, /\$\{isLeader\?`<h4>Thêm thành viên<\/h4><form class="group-search" data-add-member-form>/);
  assert.match(appSource, /post\(`\/api\/groups\/\$\{id\}\/members`,formJSON\(form\)\)/);
});
