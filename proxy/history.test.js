import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { collectHistory, readHistory } from "./history.js";

const digest = "a".repeat(64);
function manifest(device, channel, version) {
  const isPro = device === "x4pro";
  const deviceCode = isPro ? "X4_TL" : "X4_CLA";
  const isLicorice = channel === "licorice";
  const apiModel = `ESP32S3_${deviceCode}_${isLicorice ? "Licorice" : "SSD1677"}`;
  const otaType = isLicorice ? 1 : 0;
  return { code: 0, data: {
    version, download_url: `https://fw.cdn-xteink.com/firmware/encrypted/${apiModel}/release/ota_type_${otaType}/fw-${version}.xota?token=link-only`,
    size: 458, plain_size: 256, ota_type: otaType, ota_format: "encrypted_v1", plain_sha256: digest,
    checksum: { sha256: digest }, upload_time: "2026-12-18T00:00:00Z", change_log: ""
  } };
}
function fakeFetch({ currentVersion = "26121801", historyResponse = null } = {}) {
  const requests = [];
  const fetchImpl = async (input) => {
    const url = new URL(input);
    requests.push(url);
    if (url.pathname === "/api/v1/check-update") {
      const channel = url.searchParams.get("ota_type") === "1" ? "licorice" : "xtos";
      const device = url.searchParams.get("device_type").includes("X4_TL") ? "x4pro" : "x4classic";
      return Response.json(manifest(device, channel, currentVersion));
    }
    if (url.pathname === "/api/v2/public/firmware-announcements/timeline") {
      return Response.json(historyResponse || { success: true, data: {
        model: { model_code: url.searchParams.get("model_code") },
        items: [{ version: currentVersion, blocks: [{ title: "26121801 notes", body: "<p>Fixes &amp; improvements</p>" }] }]
      } });
    }
    throw new Error(`Collector attempted a non-metadata request: ${url.hostname}${url.pathname}`);
  };
  return { fetchImpl, requests };
}

test("captures current metadata and links without requesting firmware files", async () => {
  const directory = await mkdtemp(join(tmpdir(), "xteink-history-"));
  const filePath = join(directory, "history.json");
  const fake = fakeFetch();
  try {
    const result = await collectHistory({ filePath, fetchImpl: fake.fetchImpl, now: "2026-12-18T01:00:00.000Z" });
    const stored = JSON.parse(await readFile(filePath, "utf8"));
    assert.equal(result.streams, 4);
    assert.equal(result.captured, 4);
    assert.equal(stored.releases.length, 4);
    assert.equal(stored.policy.firmware_files_downloaded, false);
    assert.ok(stored.releases.every((item) => item.manifest.download_url.includes("token=link-only")));
    assert.ok(stored.releases.every((item) => item.changelog.includes("Fixes & improvements")));
    assert.ok(fake.requests.every((url) => url.hostname === "api-prod.xteink.cc" && url.pathname.startsWith("/api/")));
    assert.ok(fake.requests.every((url) => !url.pathname.endsWith(".xota") && !url.pathname.endsWith(".bin")));
    assert.deepEqual((await readHistory(filePath, { deviceId: "x4pro", channelId: "licorice" })).releases.map((item) => item.version), ["26121801"]);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

test("updates a seen version without duplicating it and retains no more than 50 versions per stream", async () => {
  const directory = await mkdtemp(join(tmpdir(), "xteink-history-cap-"));
  const filePath = join(directory, "history.json");
  const releases = Array.from({ length: 51 }, (_, index) => {
    const version = String(26120000 + index);
    const payload = manifest("x4pro", "licorice", version).data;
    return { device_id: "x4pro", channel_id: "licorice", version, first_seen: `2026-12-${String(index + 1).padStart(2, "0")}T00:00:00.000Z`,
      last_seen: `2026-12-${String(index + 1).padStart(2, "0")}T00:00:00.000Z`, changelog: "cached", manifest: payload };
  });
  await import("node:fs/promises").then(({ writeFile }) => writeFile(filePath, JSON.stringify({ schema: 1, releases }), "utf8"));
  try {
    const fake = fakeFetch({ currentVersion: "26121801" });
    await collectHistory({ filePath, fetchImpl: fake.fetchImpl, now: "2026-12-18T01:00:00.000Z" });
    const result = await readHistory(filePath, { deviceId: "x4pro", channelId: "licorice" });
    assert.equal(result.releases.length, 50);
    assert.equal(result.releases.filter((item) => item.version === "26121801").length, 1);
  } finally { await rm(directory, { recursive: true, force: true }); }
});
