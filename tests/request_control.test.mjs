import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
const code = await readFile(new URL("../web/request-control.js", import.meta.url), "utf8");
const { withDeadline } = await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));

test("a hung metadata request times out and aborts its transport", async () => {
  let signal;
  await assert.rejects(withDeadline(s => { signal = s; return new Promise(() => {}); }, null, 15), { name: "TimeoutError" });
  assert.equal(signal.aborted, true);
});
test("switching tabs cancels an outstanding request even if transport ignores abort", async () => {
  const parent = new AbortController();
  const promise = withDeadline(() => new Promise(() => {}), parent.signal, 1000);
  parent.abort();
  await assert.rejects(promise, { name: "AbortError" });
  assert.equal(await withDeadline(async () => "full images", null, 100), "full images");
});
test("an already cancelled request never starts", async () => {
  const parent = new AbortController(); parent.abort(); let started = false;
  await assert.rejects(withDeadline(() => { started = true; }, parent.signal), { name: "AbortError" });
  assert.equal(started, false);
});
