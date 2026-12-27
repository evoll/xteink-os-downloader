import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../web/firmware.js", import.meta.url), "utf8");
const firmware = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const { FirmwareHistoryStore, ReleaseClient, CHANNELS, DEVICES, verifyArchivedImage } = firmware;

function manifest(device = DEVICES.x4pro, channel = CHANNELS.licorice, version = "26121707") {
  const model = channel.id === "licorice" ? device.licoriceModel : device.model;
  const digest = "a".repeat(64);
  return {
    version,
    download_url: `https://fw.cdn-xteink.com/firmware/encrypted/${model}/archive/ota_type_${channel.otaType}/firmware-${version}.xota`,
    size: 458,
    plain_size: 256,
    ota_type: channel.otaType,
    ota_format: "encrypted_v1",
    plain_sha256: digest,
    checksum: { sha256: digest },
    upload_time: "2026-12-17T12:54:21Z",
    change_log: `Release ${version}`
  };
}

function storage(initial = null) {
  const data = new Map(initial ? [["xteink-os-downloader:release-history:v1", initial]] : []);
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    data
  };
}

test("stores and revalidates previously received releases for the selected channel", () => {
  const local = storage();
  const history = new FirmwareHistoryStore(local);
  const client = new ReleaseClient("x4pro", "licorice");
  const old = client.parse(manifest(DEVICES.x4pro, CHANNELS.licorice, "26121201"));
  const current = client.parse(manifest());

  assert.equal(history.remember(old), true);
  assert.equal(history.remember(current), true);
  assert.deepEqual(history.list(client).map((release) => release.version), ["26121707", "26121201"]);
  assert.equal(history.list(new ReleaseClient("x4pro", "xtos")).length, 0);
  assert.equal(history.list(new ReleaseClient("x4classic", "licorice")).length, 0);
});

test("rejects corrupted or cross-channel manifests from browser storage", () => {
  const local = storage();
  const history = new FirmwareHistoryStore(local);
  const client = new ReleaseClient("x4pro", "licorice");
  const valid = client.parse(manifest());
  history.remember(valid);
  const raw = JSON.parse(local.getItem("xteink-os-downloader:release-history:v1"));
  raw.releases.push({ deviceId: "x4pro", channelId: "licorice", manifest: { ...manifest(), download_url: "https://attacker.example/file.xota" } });
  raw.releases.push({ deviceId: "x4pro", channelId: "xtos", manifest: manifest(DEVICES.x4pro, CHANNELS.xtos, "26121201") });
  raw.releases.push(...Array.from({ length: 140 }, (_, index) => ({
    deviceId: "x4pro", channelId: "licorice", manifest: { ...manifest(), version: `bad-${index}`, download_url: "https://attacker.example/file.xota" }
  })));
  local.setItem("xteink-os-downloader:release-history:v1", JSON.stringify(raw));

  assert.deepEqual(history.list(client).map((release) => release.version), ["26121707"]);
  assert.equal(history.remember({ ...valid, manifest: { ...valid.manifest, download_url: "https://attacker.example/file.xota" } }), false);
  assert.equal(history.remember(valid), true);
  const cleaned = JSON.parse(local.getItem("xteink-os-downloader:release-history:v1"));
  assert.equal(cleaned.releases.length, 2);
  assert.equal(history.list(new ReleaseClient("x4pro", "xtos")).length, 1);
});

test("keeps a bounded history and replaces duplicate versions", () => {
  const history = new FirmwareHistoryStore(storage());
  const client = new ReleaseClient("x4pro", "licorice");
  for (let version = 1; version <= 30; version += 1) {
    history.remember(client.parse(manifest(DEVICES.x4pro, CHANNELS.licorice, String(version))));
  }
  assert.equal(history.list(client).length, 24);
  assert.equal(history.list(client)[0].version, "30");
  assert.equal(history.remember(client.parse(manifest(DEVICES.x4pro, CHANNELS.licorice, "25"))), true);
  assert.equal(history.list(client)[0].version, "25");
  assert.equal(history.list(client).filter((release) => release.version === "25").length, 1);
});

test("handles unavailable and malformed browser storage without breaking the downloader", () => {
  const unavailable = new FirmwareHistoryStore(null);
  const client = new ReleaseClient();
  const release = client.parse(manifest());
  assert.equal(unavailable.remember(release), false);
  assert.deepEqual(unavailable.list(client), []);

  const malformed = new FirmwareHistoryStore({ getItem: () => "{", setItem() { throw new Error("quota"); } });
  assert.deepEqual(malformed.list(client), []);
  assert.equal(malformed.remember(release), false);

  const oversized = new FirmwareHistoryStore({ getItem: () => " ".repeat(1_000_001), setItem() {} });
  assert.deepEqual(oversized.list(client), []);
});

test("lists only model-matched official raw packages from the archive", async () => {
  const client = new ReleaseClient("x4pro", "licorice");
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const response = new Response(JSON.stringify({
    success: true,
    data: { model: { model_code: "ESP32S3_X4_TL" }, items: [{
      firmware_type: "xtos_licorice", firmware_type_name: "XT Licorice", version: "26102901",
      release_channel: "public", file_size: 0x10000 + 512, released_at_ts: 1_790_165_567,
      download_url: "https://fw.cdn-xteink.com/admin_uploads/firmware/full/202611/05/release/X4PRO_full-ABC.bin",
      checksum_sha256: null
    }] }
    }), { status: 200 });
    Object.defineProperty(response, "url", { value: "https://api-prod.xteink.cc/api/v2/public/firmware/full-packages/history" });
    return response;
  };
  try {
    const [item] = await client.checkArchive(new AbortController().signal);
    assert.equal(item.version, "26102901");
    assert.equal(item.kind, "archive");
    assert.equal(item.sha256, "");
    assert.equal(item.channel.id, "licorice");
    assert.equal(item.plainSize, 512);
    await assert.rejects(() => new ReleaseClient("x4classic").checkArchive(new AbortController().signal));
  } finally { globalThis.fetch = originalFetch; }
});

test("reads collected manifests from the configured history endpoint and revalidates official URLs", async () => {
  globalThis.LICORICE_PROXY_BASE_URL = "https://bridge.example";
  const withHistory = await import(`data:text/javascript;base64,${Buffer.from(source + "\n// isolated history endpoint test").toString("base64")}`);
  const originalFetch = globalThis.fetch;
  let requested;
  globalThis.fetch = async (url) => {
    requested = new URL(url);
    const response = Response.json({ schema: 1, updated_at: "2026-12-18T00:00:00Z", releases: [{
      device_id: "x4pro", channel_id: "licorice", version: "26121707", first_seen: "2026-12-17T00:00:00Z",
      last_seen: "2026-12-18T00:00:00Z", changelog: "Collected release notes",
      manifest: manifest(DEVICES.x4pro, CHANNELS.licorice, "26121707")
    }] });
    Object.defineProperty(response, "url", { value: url });
    return response;
  };
  try {
    const client = new withHistory.ReleaseClient("x4pro", "licorice");
    const [release] = await client.checkCollectedHistory(new AbortController().signal);
    assert.equal(requested.origin, "https://bridge.example");
    assert.equal(requested.pathname, "/history/releases");
    assert.equal(requested.searchParams.get("device"), "x4pro");
    assert.equal(requested.searchParams.get("channel"), "licorice");
    assert.equal(release.kind, "collected");
    assert.equal(release.version, "26121707");
    assert.equal(release.changelog, "Collected release notes");
    assert.equal(release.url, manifest().download_url);
  } finally {
    globalThis.fetch = originalFetch;
    delete globalThis.LICORICE_PROXY_BASE_URL;
  }
});

test("full image descriptions come only from the full-package record", async () => {
  const originalFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async (url) => {
    calls++;
    assert.match(String(url), /full-packages\/history/);
    const response = Response.json({ success: true, data: { model: { model_code: "ESP32S3_X4_CLA" }, items: [{
      firmware_type: "xtos", firmware_type_name: "XT", version: "Licorice 20261124", release_channel: "public",
      file_size: 6608864, released_at_ts: 1790165468, change_log: "<p>Full image notes</p>",
      download_url: "https://fw.cdn-xteink.com/admin_uploads/firmware/full/id/Licorice-X4CLA_full-ABC.bin"
    }] } });
    Object.defineProperty(response, "url", { value: url });
    return response;
  };
  try {
    const [item] = await new ReleaseClient("x4classic", "licorice").checkArchive(new AbortController().signal);
    assert.equal(item.changelog, "Full image notes");
    assert.equal(calls, 1);
  } finally { globalThis.fetch = originalFetch; }
});

test("extracts and verifies app0 from a full archive image", async () => {
  const header = new Uint8Array(24); header[0] = 0xe9; header[1] = 1;
  new DataView(header.buffer).setUint16(12, 9, true); header[23] = 1;
  const segment = new Uint8Array(192); segment.set([0x32, 0x54, 0xcd, 0xab]);
  const segmentHeader = new Uint8Array(8); new DataView(segmentHeader.buffer).setUint32(4, segment.length, true);
  let checksum = 0xef; for (const byte of segment) checksum ^= byte;
  const prefix = new Uint8Array(header.length + segmentHeader.length + segment.length);
  prefix.set(header); prefix.set(segmentHeader, header.length); prefix.set(segment, header.length + segmentHeader.length);
  const checksumAt = Math.floor((prefix.length + 16) / 16) * 16 - 1;
  const app = new Uint8Array(checksumAt + 33); app.set(prefix); app[checksumAt] = checksum;
  app.set(new Uint8Array(await crypto.subtle.digest("SHA-256", app.subarray(0, checksumAt + 1))), checksumAt + 1);
  const full = new Uint8Array(0x10000 + app.length);
  full.set(app);
  full.set(app, 0x10000);
  full.set([0xaa, 0x50, 0, 0x10, 0, 0, 1, 0, 0, 0, 0x7e, 0, ...new TextEncoder().encode("app0")], 0x8000);
  full.fill(0xff, 0x8020, 0x8040);
  const release = { kind: "archive", device: DEVICES.x4pro, size: full.length, sha256: "" };
  const verified = await verifyArchivedImage(full, release, new AbortController().signal);
  assert.equal(verified.image.length, app.length);
  assert.equal(verified.info.appOffset, 0x10000);
  assert.equal(verified.info.chipId, 9);
  assert.equal(verified.info.sourceChecksumPublished, false);
  assert.equal(verified.info.plainSha256.length, 64);
});

test("full images follow the selected device and channel, including Licorice filenames", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const parsed = new URL(url);
    const model = parsed.searchParams.get("model_code");
    const classic = model === "ESP32S3_X4_CLA";
    const items = parsed.pathname.includes("firmware-announcements") ? [] : [{
      firmware_type: classic ? "xtos" : "xtos_licorice", firmware_type_name: classic ? "XT" : "XT Licorice",
      version: classic ? "Licorice 20261124" : "26102901", release_channel: "public",
      file_size: classic ? 6608864 : 6512448, released_at_ts: 1790165468,
      download_url: "https://fw.cdn-xteink.com/admin_uploads/firmware/full/id/" +
        (classic ? "Licorice 20261124-X4CLA-PROD-1124_135235_full-29A80203.bin" :
          "XT Licorice 26102901-X4PRO-EN-PROD-1029_124718_full-2A1886ED.bin")
    }];
    const response = Response.json({ success: true, data: { model: { model_code: model }, items } });
    Object.defineProperty(response, "url", { value: url });
    return response;
  };
  try {
    for (const [device, version] of [["x4pro", "26102901"], ["x4classic", "Licorice 20261124"]]) {
      const items = await new ReleaseClient(device, "licorice").checkArchive(new AbortController().signal);
      assert.deepEqual(firmware.selectArchiveChannel(items, device, "licorice").map(x => x.version), [version]);
      assert.deepEqual(firmware.selectArchiveChannel(items, device, "xtos"), []);
      assert.deepEqual(firmware.selectArchiveChannel(items, device === "x4pro" ? "x4classic" : "x4pro", "licorice"), []);
    }
  } finally { globalThis.fetch = originalFetch; }
});

test("application history excludes full images even when versions match", () => {
  const ota = { kind: "collected", device: DEVICES.x4classic, channel: CHANNELS.licorice,
    version: "20261124", url: "https://fw.cdn-xteink.com/firmware/encrypted/model/ota_type_1/update.xota", manifest: {} };
  const full = { kind: "archive", device: DEVICES.x4classic, channel: CHANNELS.licorice,
    version: "20261124", url: "https://fw.cdn-xteink.com/admin_uploads/firmware/full/Licorice-X4CLA_full-ABC.bin" };
  assert.deepEqual(firmware.selectApplicationHistory([full, ota], "x4classic", "licorice"), [ota]);
  assert.deepEqual(firmware.selectApplicationHistory([full], "x4classic", "licorice"), []);
  assert.deepEqual(firmware.selectApplicationHistory([ota], "x4pro", "licorice"), []);
});

test("Global snapshot is scoped and validates every link", async () => {
  const catalog = JSON.parse(await readFile(new URL("../web/global-history.json", import.meta.url), "utf8"));
  const keys = new Set();
  for (const entry of catalog.entries) {
    const client = new ReleaseClient(entry.device_id, entry.channel_id);
    const release = client.parseReference(entry);
    assert.ok(release, entry.version);
    assert.equal(release.kind, "reference");
    assert.equal(new ReleaseClient(entry.device_id === "x4pro" ? "x4classic" : "x4pro", entry.channel_id).parseReference(entry), null);
    assert.equal(client.parseReference({ ...entry, url: "https://evil.example/test.xota" }), null);
    assert.equal(client.parseReference({ ...entry, sha256: "" }), null);
    const key = [entry.device_id, entry.channel_id, entry.version].join(":");
    assert.ok(!keys.has(key)); keys.add(key);
  }
  assert.ok(keys.has("x4classic:licorice:20261124"));
  assert.ok(keys.has("x4pro:xtos:V7.6.8"));
});

test("link-only XOTA verifies its embedded size, target and published hash", async () => {
  const { createHash, createCipheriv, webcrypto } = await import("node:crypto");
  if (!globalThis.crypto) globalThis.crypto = webcrypto;
  const hash = data => createHash("sha256").update(data).digest();
  const header = Buffer.alloc(24);
  header[0] = 0xe9; header[1] = 1; header.writeUInt16LE(9, 12); header[23] = 1;
  const segment = Buffer.alloc(192);
  Buffer.from("3254cdab", "hex").copy(segment); segment.write("test", 16); segment.write("sample", 48);
  const segmentHeader = Buffer.alloc(8); segmentHeader.writeUInt32LE(0x3c000020); segmentHeader.writeUInt32LE(segment.length, 4);
  const prefix = Buffer.concat([header, segmentHeader, segment]);
  const padding = Buffer.alloc((15 - prefix.length % 16 + 16) % 16);
  const checksum = segment.reduce((value, byte) => value ^ byte, 0xef);
  const body = Buffer.concat([prefix, padding, Buffer.from([checksum])]);
  const image = Buffer.concat([body, hash(body)]);
  const meta = Buffer.alloc(182); meta.writeUInt32LE(image.length); hash(image).copy(meta, 4);
  meta[36] = 1; meta.write("ESP32S3_X4_TL", 70); meta.write("Licorice", 94);
  const table = Buffer.from("ea915660e42d5176c2333dea482a53fa", "hex");
  const key = Buffer.from(table.map((value, i) => value ^ ((17 * i - 0x5b) & 255)));
  const iv = Buffer.alloc(16, 1); const cipher = createCipheriv("aes-128-ctr", key, iv);
  const packet = Buffer.concat([Buffer.from("XOTA"), iv, cipher.update(Buffer.concat([meta, image])), cipher.final()]);
  const catalog = JSON.parse(await readFile(new URL("../web/global-history.json", import.meta.url), "utf8"));
  const reference = new ReleaseClient().parseReference(catalog.entries[0]);
  const release = { ...reference, size: packet.length, plainSize: image.length, sha256: hash(image).toString("hex") };
  const verified = await firmware.extractAndVerify(packet, release);
  assert.deepEqual(Buffer.from(verified.image), image);
  await assert.rejects(firmware.extractAndVerify(packet, { ...release, sha256: "0".repeat(64) }));
  await assert.rejects(firmware.extractAndVerify(packet.subarray(0, -1), release));
});
