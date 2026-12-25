import { randomUUID } from "node:crypto";
import { mkdir, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { URL, URLSearchParams } from "node:url";

export const MAX_VERSIONS_PER_STREAM = 50;
export const HISTORY_SCHEMA = 1;

const API_ORIGIN = "https://api-prod.xteink.cc";
const API_PATH = "/api/v1/check-update";
const MAX_API_BYTES = 512 * 1024;
const MAX_CHANGELOG_CHARS = 4_096;
const MAX_TIMELINE_PAGES = 3;
const TIMELINE_PAGE_SIZE = 20;
const CHANNELS = Object.freeze({
  licorice: Object.freeze({ id: "licorice", otaType: 1, filenameSuffix: "Licorice" }),
  xtos: Object.freeze({ id: "xtos", otaType: 0, filenameSuffix: "XTOS" })
});
const DEVICES = Object.freeze({
  x4pro: Object.freeze({ id: "x4pro", modelCode: "ESP32S3_X4_TL", licoriceModel: "ESP32S3_X4_TL_Licorice", xtosModel: "ESP32S3_X4_TL_SSD1677", maxImage: 0x7e0000 }),
  x4classic: Object.freeze({ id: "x4classic", modelCode: "ESP32S3_X4_CLA", licoriceModel: "ESP32S3_X4_CLA_Licorice", xtosModel: "ESP32S3_X4_CLA_SSD1677", maxImage: 0x7e0000 })
});

function safeText(value, maxLength) {
  return typeof value === "string" ? value.slice(0, maxLength) : "";
}

function plainText(value) {
  return safeText(value, 20_000)
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(?:p|div|li|h[1-6]|section)\s*>/gi, "\n")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&").replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">").replace(/&quot;/gi, '"').replace(/&#39;|&apos;/gi, "'")
    .replace(/&#(x[\da-f]+|\d+);/gi, (_, code) => {
      const point = code[0].toLowerCase() === "x" ? Number.parseInt(code.slice(1), 16) : Number.parseInt(code, 10);
      return Number.isInteger(point) && point >= 0 && point <= 0x10ffff ? String.fromCodePoint(point) : " ";
    }).replace(/[ \t]+/g, " ").replace(/\n\s*\n+/g, "\n").trim().slice(0, MAX_CHANGELOG_CHARS);
}

function exactUrl(raw, allowedHosts) {
  let url;
  try { url = new URL(raw); } catch { throw new Error("Official API returned an invalid firmware URL"); }
  if (url.protocol !== "https:" || !allowedHosts.includes(url.hostname) || (url.port && url.port !== "443") ||
      url.username || url.password || url.hash) throw new Error("Official API returned a URL outside the firmware allowlist");
  return url;
}

function validateManifest(payload, device, channel, checkedAt) {
  if (!payload || payload.code !== 0 || !payload.data || typeof payload.data !== "object") return null;
  const data = payload.data;
  if (typeof data.version !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(data.version)) {
    throw new Error("Official API returned an invalid firmware version");
  }
  const url = exactUrl(data.download_url, ["fw.cdn-xteink.com", "overseas-static-file.oss-ap-southeast-1.aliyuncs.com", "overseas-cdn-file.xteink.com"]);
  const model = channel.id === "licorice" ? device.licoriceModel : device.xtosModel;
  let path;
  try { path = decodeURIComponent(url.pathname); } catch { throw new Error("Official API returned an invalid firmware path"); }
  const size = data.size;
  const plainSize = data.plain_size;
  const digest = data.plain_sha256;
  if (!path.includes(`/firmware/encrypted/${model}/`) || !path.includes(`/ota_type_${channel.otaType}/`) ||
      !path.endsWith(".xota") || !Number.isSafeInteger(size) || !Number.isSafeInteger(plainSize) ||
      plainSize < 256 || plainSize > device.maxImage || size !== plainSize + 202 || data.ota_type !== channel.otaType ||
      data.ota_format !== "encrypted_v1" || typeof digest !== "string" || !/^[0-9a-f]{64}$/i.test(digest)) {
    throw new Error("Official API firmware manifest did not match the selected model and channel");
  }
  const checksum = data.checksum?.sha256;
  if (checksum && (typeof checksum !== "string" || checksum.toLowerCase() !== digest.toLowerCase())) {
    throw new Error("Official API firmware checksums conflict");
  }
  return {
    version: data.version,
    download_url: url.href,
    size,
    plain_size: plainSize,
    ota_type: data.ota_type,
    ota_format: data.ota_format,
    plain_sha256: digest.toLowerCase(),
    checksum: checksum ? { sha256: checksum.toLowerCase() } : undefined,
    upload_time: safeText(data.upload_time, 128),
    change_log: plainText(data.change_log),
    checked_at: checkedAt
  };
}

function numericVersionKeys(value) {
  return String(value || "").match(/(?<![A-Za-z0-9])\d{6,10}(?![A-Za-z0-9])/g) || [];
}

function timelineNotes(payload, modelCode) {
  if (!payload || payload.success !== true || payload.data?.model?.model_code !== modelCode || !Array.isArray(payload.data.items)) return [];
  return payload.data.items.slice(0, TIMELINE_PAGE_SIZE).flatMap((item) => {
    if (!item || typeof item.version !== "string" || !Array.isArray(item.blocks)) return [];
    const keys = new Set(numericVersionKeys(item.version));
    const descriptions = [];
    for (const block of item.blocks.slice(0, 30)) {
      if (!block || typeof block !== "object") continue;
      const title = plainText(block.title);
      for (const key of numericVersionKeys(title)) keys.add(key);
      const body = plainText(block.body);
      if (body) descriptions.push(title && !body.startsWith(title) ? `${title}: ${body}` : body);
    }
    return keys.size && descriptions.length ? [{ keys, description: descriptions.join("\n").slice(0, 10_000) }] : [];
  });
}

function enrichDescription(version, manifest, notes) {
  if (manifest.change_log) return manifest.change_log;
  const identifiers = new Set(numericVersionKeys(version));
  if (!identifiers.size) identifiers.add(version);
  return notes.find((note) => [...identifiers].some((key) => note.keys.has(key)))?.description || "";
}

async function fetchJson(url, fetchImpl) {
  const response = await fetchImpl(url, { method: "GET", redirect: "error", headers: { accept: "application/json", "user-agent": "XteinkOSDownloader-history-collector/1.0" }, signal: AbortSignal.timeout(20_000) });
  if (!response.ok) throw new Error(`Official metadata API returned HTTP ${response.status}`);
  const declared = Number(response.headers.get("content-length"));
  if (Number.isFinite(declared) && declared > MAX_API_BYTES) throw new Error("Official metadata API response exceeded the size limit");
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.byteLength > MAX_API_BYTES) throw new Error("Official metadata API response exceeded the size limit");
  try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { throw new Error("Official metadata API returned invalid JSON"); }
}

function queryUpdateUrl(device, channel) {
  const query = new URLSearchParams({
    device_type: channel.id === "licorice" ? device.licoriceModel : device.xtosModel,
    current_version: "V0.0.0", device_id: "", ota_type: String(channel.otaType), lng: "en"
  });
  return `${API_ORIGIN}${API_PATH}?${query}`;
}

async function getNotes(device, fetchImpl) {
  const notes = [];
  for (let page = 1; page <= MAX_TIMELINE_PAGES; page += 1) {
    const query = new URLSearchParams({ model_code: device.modelCode, lang: "en", page: String(page), page_size: String(TIMELINE_PAGE_SIZE) });
    let payload;
    try { payload = await fetchJson(`${API_ORIGIN}/api/v2/public/firmware-announcements/timeline?${query}`, fetchImpl); }
    catch { break; }
    if (payload?.data?.model?.model_code !== device.modelCode || !Array.isArray(payload.data.items)) break;
    notes.push(...timelineNotes(payload, device.modelCode));
    if (payload.data.items.length < TIMELINE_PAGE_SIZE) break;
  }
  return notes;
}

async function loadStore(filePath) {
  try {
    const info = await stat(filePath);
    if (info.size > 2 * 1024 * 1024) throw new Error("History file exceeds the configured size limit");
    const raw = await readFile(filePath);
    const data = JSON.parse(raw.toString("utf8"));
    if (data?.schema !== HISTORY_SCHEMA || !Array.isArray(data.releases)) throw new Error("History file has an unsupported schema");
    const releases = [];
    for (const device of Object.values(DEVICES)) for (const channel of Object.values(CHANNELS)) {
      const stream = data.releases.filter((item) => item && item.device_id === device.id && item.channel_id === channel.id &&
        typeof item.version === "string" && item.manifest && typeof item.manifest === "object")
        .sort((a, b) => String(b.first_seen || "").localeCompare(String(a.first_seen || "")));
      releases.push(...stream.slice(0, MAX_VERSIONS_PER_STREAM));
    }
    return { releases, updated_at: safeText(data.updated_at, 64) };
  } catch (error) {
    if (error.code === "ENOENT") return { releases: [], updated_at: "" };
    throw error;
  }
}

async function saveStore(filePath, data) {
  const directory = dirname(filePath);
  await mkdir(directory, { recursive: true, mode: 0o750 });
  const temporary = `${filePath}.${process.pid}.${randomUUID()}.tmp`;
  try {
    const serialized = JSON.stringify(data, null, 2);
    if (Buffer.byteLength(serialized) > 2 * 1024 * 1024) throw new Error("History store would exceed the configured size limit");
    await writeFile(temporary, serialized, { encoding: "utf8", mode: 0o640, flag: "wx" });
    await rename(temporary, filePath);
  } finally { await rm(temporary, { force: true }); }
}

function upsert(releases, device, channel, manifest, changelog, now) {
  const key = (item) => item.device_id === device.id && item.channel_id === channel.id && item.version === manifest.version;
  const existing = releases.find(key);
  if (existing) {
    existing.manifest = manifest;
    existing.changelog = changelog || existing.changelog || "";
    existing.last_seen = now;
    return;
  }
  releases.push({ device_id: device.id, channel_id: channel.id, version: manifest.version,
    first_seen: now, last_seen: now, changelog: changelog || "", manifest });
}

export async function collectHistory({ filePath = process.env.HISTORY_FILE || "/var/lib/xteink-proxy/history.json", fetchImpl = globalThis.fetch, now = new Date().toISOString() } = {}) {
  if (typeof fetchImpl !== "function") throw new Error("A fetch implementation is required");
  const { releases } = await loadStore(filePath);
  const summary = { captured: 0, unchanged: 0, streams: 0 };
  for (const device of Object.values(DEVICES)) {
    let notes = [];
    for (const channel of Object.values(CHANNELS)) {
      summary.streams += 1;
      try {
        const response = await fetchJson(queryUpdateUrl(device, channel), fetchImpl);
        if (!response || response.code !== 0) throw new Error("Invalid current-release response");
        const manifest = validateManifest(response, device, channel, now);
        if (!manifest) { summary.unchanged += 1; continue; }
        if (!notes.length) notes = await getNotes(device, fetchImpl);
        const changelog = enrichDescription(manifest.version, manifest, notes).slice(0, MAX_CHANGELOG_CHARS);
        manifest.change_log = changelog;
        const before = releases.find((item) => item.device_id === device.id && item.channel_id === channel.id && item.version === manifest.version);
        upsert(releases, device, channel, manifest, changelog, now);
        if (before) summary.unchanged += 1;
        else summary.captured += 1;
      } catch (error) {
        summary.failed = (summary.failed || 0) + 1;
        console.error(JSON.stringify({ event: "history-stream-failed", device: device.id, channel: channel.id, error: error?.message || "collection failed" }));
      }
    }
  }
  if (summary.failed === summary.streams) throw new Error("All current-release API requests failed; stored history was left unchanged");
  for (const device of Object.values(DEVICES)) {
    for (const channel of Object.values(CHANNELS)) {
      const stream = releases.filter((item) => item.device_id === device.id && item.channel_id === channel.id)
        .sort((a, b) => String(b.first_seen).localeCompare(String(a.first_seen)));
      const keep = new Set(stream.slice(0, MAX_VERSIONS_PER_STREAM));
      for (let index = releases.length - 1; index >= 0; index -= 1) {
        if (releases[index].device_id === device.id && releases[index].channel_id === channel.id && !keep.has(releases[index])) releases.splice(index, 1);
      }
    }
  }
  const store = { schema: HISTORY_SCHEMA, updated_at: now,
    policy: { max_versions_per_device_channel: MAX_VERSIONS_PER_STREAM, firmware_files_downloaded: false }, releases };
  await saveStore(filePath, store);
  return { ...summary, versions: releases.length, updated_at: now };
}

export async function readHistory(filePath = process.env.HISTORY_FILE || "/var/lib/xteink-proxy/history.json", { deviceId, channelId } = {}) {
  const store = await loadStore(filePath);
  const releases = store.releases;
  const selected = releases.filter((item) => (!deviceId || item.device_id === deviceId) && (!channelId || item.channel_id === channelId));
  return { schema: HISTORY_SCHEMA, updated_at: store.updated_at, releases: selected };
}
