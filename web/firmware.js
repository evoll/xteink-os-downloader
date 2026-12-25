const configuredProxy = globalThis.LICORICE_PROXY_BASE_URL || "";
let PROXY_BASE_URL = "";
if (configuredProxy) {
  let parsedProxy;
  try { parsedProxy = new URL(configuredProxy); }
  catch { throw new Error("LICORICE_PROXY_BASE_URL должен быть корректным HTTPS-origin."); }
  if (parsedProxy.protocol !== "https:" || parsedProxy.username || parsedProxy.password ||
      parsedProxy.pathname !== "/" || parsedProxy.search || parsedProxy.hash) {
    throw new Error("LICORICE_PROXY_BASE_URL должен содержать только HTTPS-origin без пути и параметров.");
  }
  PROXY_BASE_URL = parsedProxy.origin;
}
function proxyUrl(url) {
  if (!PROXY_BASE_URL) return url;
  const parsed = new URL(url);
  const proxyPath = "/https://" + parsed.host + parsed.pathname;
  return PROXY_BASE_URL + proxyPath + parsed.search;
}
const API_HOST = "api-prod.xteink.cc";
const FILE_HOSTS = Object.freeze(["fw.cdn-xteink.com", "overseas-static-file.oss-ap-southeast-1.aliyuncs.com", "overseas-cdn-file.xteink.com"]);
const ARCHIVE_HOSTS = Object.freeze(["fw.cdn-xteink.com", "overseas-cdn-file.xteink.com"]);
const ARCHIVE_APP_OFFSET = 0x10000;
const ARCHIVE_MODELS = Object.freeze({ x4pro: "ESP32S3_X4_TL", x4classic: "ESP32S3_X4_CLA" });
const ANNOUNCEMENT_PAGE_SIZE = 20;
export const DEVICES = Object.freeze({
  x4pro: Object.freeze({ id: "x4pro", name: "XTEINK X4 Pro", model: "ESP32S3_X4_TL_SSD1677", licoriceModel: "ESP32S3_X4_TL_Licorice", imageDevice: "ESP32S3_X4_TL", variant: "SSD1677", chip: 9, maxImage: 0x7e0000, otaType: 1, filename: "X4Pro" }),
  x4classic: Object.freeze({ id: "x4classic", name: "XTEINK X4 Classic", model: "ESP32S3_X4_CLA_SSD1677", licoriceModel: "ESP32S3_X4_CLA_Licorice", imageDevice: "ESP32S3_X4_CLA", variant: "SSD1677", chip: 9, maxImage: 0x7e0000, otaType: 1, filename: "X4Classic" })
});
export const DEFAULT_DEVICE = "x4pro";
export const CHANNELS = Object.freeze({
  licorice: Object.freeze({ id: "licorice", name: "Licorice EN (Global)", otaType: 1, filename: "Licorice", suffix: "EN" }),
  xtos: Object.freeze({ id: "xtos", name: "XT/XTOS (Global)", otaType: 0, filename: "XTOS", suffix: "Global" })
});
export const DEFAULT_CHANNEL = "licorice";
const HISTORY_STORAGE_KEY = "xteink-os-downloader:release-history:v1";
const HISTORY_LIMIT = 24;
const HISTORY_MAX_BYTES = 1_000_000;
const HISTORY_MAX_ENTRIES = HISTORY_LIMIT * Object.keys(DEVICES).length * Object.keys(CHANNELS).length;
const KEY_TABLES = [
  "2a28d5e48a2ba85804a5bf786c8c6391",
  "ea915660e42d5176c2333dea482a53fa"
];

function fail(message) { throw new Error(message); }
function checkAbort(signal) { if (signal?.aborted) { const error = new Error("Операция отменена пользователем."); error.name = "AbortError"; throw error; } }
function plainAnnouncementText(value) {
  return String(value || "").replace(/<br\s*\/?\s*>/gi, "\n").replace(/<\/(?:p|div|li|h[1-6]|section)\s*>/gi, "\n")
    .replace(/<[^>]*>/g, " ").replace(/&#(x[\da-f]+|\d+);/gi, (_, code) => {
      const point = code[0].toLowerCase() === "x" ? Number.parseInt(code.slice(1), 16) : Number.parseInt(code, 10);
      return Number.isFinite(point) && point <= 0x10ffff ? String.fromCodePoint(point) : " ";
    }).replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&").replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">").replace(/&quot;/gi, '"').replace(/&#39;|&apos;/gi, "'")
    .replace(/[ \t]+/g, " ").replace(/\n\s*\n+/g, "\n").trim().slice(0, 10_000);
}
function numericVersionKeys(value) { return String(value || "").match(/(?<![A-Za-z0-9])\d{6,10}(?![A-Za-z0-9])/g) || []; }
function announcementDescription(item) {
  if (!item || typeof item.version !== "string" || !Array.isArray(item.blocks)) return null;
  const keys = new Set(numericVersionKeys(item.version));
  const lines = [];
  for (const block of item.blocks.slice(0, 30)) {
    if (!block || typeof block !== "object") continue;
    const title = typeof block.title === "string" ? block.title : "";
    for (const key of numericVersionKeys(title)) keys.add(key);
    if (typeof block.body !== "string") continue;
    const body = plainAnnouncementText(block.body);
    if (!body) continue;
    let label = plainAnnouncementText(title);
    if (/^\d+$/.test(label)) label = "";
    lines.push(label && !body.startsWith(label) ? `${label}: ${body}` : body);
  }
  const description = lines.join("\n").slice(0, 10_000);
  return description ? { keys, description } : null;
}
function enrichArchiveDescriptions(packages, payload, model) {
  if (!payload || payload.success !== true || payload.data?.model?.model_code !== model ||
      !Array.isArray(payload.data.items) || payload.data.items.length > ANNOUNCEMENT_PAGE_SIZE) return packages;
  const notes = payload.data.items.map(announcementDescription).filter(Boolean);
  return packages.map((release) => {
    if (release.changelog) return release;
    const keys = numericVersionKeys(release.version);
    const match = notes.find((note) => keys.some((key) => note.keys.has(key)));
    return match ? { ...release, changelog: match.description } : release;
  });
}
function decodePath(path) { try { return decodeURIComponent(path); } catch { fail("Некорректный URL-путь в API."); } }
function hex(bytes) { return [...bytes].map((x) => x.toString(16).padStart(2, "0")).join(""); }
function fromHex(value) { return Uint8Array.from(value.match(/../g), (x) => parseInt(x, 16)); }
function asciiCString(bytes, label) {
  const end = bytes.indexOf(0);
  if (end < 0) fail(`Не удалось прочитать поле ${label} в XOTA.`);
  const data = bytes.subarray(0, end);
  if ([...data].some((x) => x > 0x7f)) fail(`Некорректное поле ${label} в XOTA.`);
  return new TextDecoder("ascii").decode(data);
}
function exactUrl(url, hosts) {
  let parsed;
  try { parsed = new URL(url); } catch { fail("API вернул некорректный URL прошивки (ожидался HTTPS-адрес официального сервера)."); }
  const allowed = Array.isArray(hosts) ? hosts : [hosts];
  if (parsed.protocol !== "https:" || !allowed.includes(parsed.hostname) || (parsed.port && parsed.port !== "443") ||
      parsed.username || parsed.password || parsed.hash) {
    // Expose only scheme and host, never signed URLs or query parameters.
    fail(`Адрес источника не прошёл проверку безопасности: получен ${parsed.protocol}//${parsed.host}; ожидался один из официальных серверов. Ссылка API изменилась или ведёт на неподтверждённый сервер.`);
  }
  return parsed;
}
async function digest(data, signal) {
  checkAbort(signal);
  const result = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  checkAbort(signal);
  return result;
}
function u32(view, offset) { return view.getUint32(offset, true); }
function u16(view, offset) { return view.getUint16(offset, true); }
function cstring(data, label) { return asciiCString(data, label); }

export class ReleaseClient {
  constructor(deviceId = DEFAULT_DEVICE, channelId = DEFAULT_CHANNEL) { this.device = DEVICES[deviceId] || DEVICES[DEFAULT_DEVICE]; this.channel = CHANNELS[channelId] || CHANNELS[DEFAULT_CHANNEL]; }
  async check(signal) {
    const query = new URLSearchParams({
      device_type: this.channel.id === "licorice" ? this.device.licoriceModel : this.device.model, current_version: "V0.0.0", device_id: "", ota_type: String(this.channel.otaType), lng: "en"
    });
    const apiUrl = `https://${API_HOST}/api/v1/check-update?${query}`;
    const response = await fetch(proxyUrl(apiUrl), {
      method: "GET", signal, cache: "no-store", redirect: "follow", mode: "cors",
    });
    if (PROXY_BASE_URL) exactUrl(response.url, [new URL(PROXY_BASE_URL).hostname]);
    else exactUrl(response.url, API_HOST);
    if (!response.ok) fail(`Официальный API вернул HTTP ${response.status}.`);
    const payload = await response.json();
    if (!payload || payload.code !== 0 || !("data" in payload)) fail("Официальный API вернул некорректный ответ.");
    if (payload.data === null) {
      if (["no update available", "no update available."].includes(String(payload.message || "").trim().toLowerCase())) return null;
      fail("API не вернул данные прошивки; значение ответа неизвестно.");
    }
    const release = this.parse(payload.data);
    release.kind = "ota";
    return release;
  }
  async checkArchive(signal) {
    const query = new URLSearchParams({ model_code: ARCHIVE_MODELS[this.device.id], lang: "en", limit: "50" });
    const apiUrl = `https://${API_HOST}/api/v2/public/firmware/full-packages/history?${query}`;
    const response = await fetch(proxyUrl(apiUrl), { method: "GET", signal, cache: "no-store", redirect: "follow", mode: "cors" });
    if (PROXY_BASE_URL) exactUrl(response.url, [new URL(PROXY_BASE_URL).hostname]);
    else exactUrl(response.url, API_HOST);
    if (!response.ok) fail(`Официальный архив вернул HTTP ${response.status}.`);
    const payload = await response.json();
    const model = ARCHIVE_MODELS[this.device.id];
    if (!payload || payload.success !== true || payload.data?.model?.model_code !== model ||
        !Array.isArray(payload.data.items) || payload.data.items.length > 50) fail("Официальный архив вернул неподдерживаемые данные.");
    const seen = new Set();
    const packages = payload.data.items.map((item) => {
      if (!item || typeof item.version !== "string" || !/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}$/.test(item.version) ||
          !["xtos", "xtos_licorice"].includes(item.firmware_type) || typeof item.firmware_type_name !== "string" ||
          item.release_channel !== "public" || !Number.isSafeInteger(item.file_size) || item.file_size <= ARCHIVE_APP_OFFSET + 256 || item.file_size > this.device.maxImage ||
          !Number.isSafeInteger(item.released_at_ts ?? 0) || (item.released_at_ts ?? 0) < 0 || (item.released_at_ts ?? 0) > 4_102_444_800) fail("Архив содержит некорректную запись прошивки.");
      const url = exactUrl(item.download_url, ARCHIVE_HOSTS);
      const tag = this.device.id === "x4pro" ? "X4PRO" : "X4CLA";
      const filename = decodePath(url.pathname).split("/").at(-1);
      if (!url.pathname.startsWith("/admin_uploads/firmware/full/") || !filename.endsWith(".bin") ||
          !filename.toUpperCase().includes(tag) || !filename.includes("_full-") || url.search) fail("Архивная ссылка не совпадает с выбранной моделью.");
      const checksum = item.checksum_sha256 || "";
      if (checksum && (typeof checksum !== "string" || !/^[0-9a-f]{64}$/i.test(checksum))) fail("Некорректная контрольная сумма архива.");
      const key = `${item.firmware_type}:${item.version}:${url.href}`;
      if (seen.has(key)) return null;
      seen.add(key);
      const channel = CHANNELS[item.firmware_type === "xtos" ? "xtos" : "licorice"];
      return { kind: "archive", device: this.device, channel, version: item.version, url: url.href,
        size: item.file_size, plainSize: item.file_size - ARCHIVE_APP_OFFSET, sha256: checksum.toLowerCase(),
        uploaded: item.released_at_ts ? new Date(item.released_at_ts * 1000).toISOString() : "",
        changelog: typeof item.change_log === "string" ? item.change_log.slice(0, 10_000) : "",
        firmwareTypeName: item.firmware_type_name, stem: `XT_ARCHIVE_${item.version}_${this.device.filename}_${channel.suffix}` };
    }).filter(Boolean);
    // Release notes are a separate endpoint and may not exist for every archived BIN.
    // A notes outage must not make valid downloadable archive entries disappear.
    checkAbort(signal);
    try {
      const notesQuery = new URLSearchParams({ model_code: model, lang: "en", page: "1", page_size: String(ANNOUNCEMENT_PAGE_SIZE) });
      const notesUrl = `https://${API_HOST}/api/v2/public/firmware-announcements/timeline?${notesQuery}`;
      const notesResponse = await fetch(proxyUrl(notesUrl), { method: "GET", signal, cache: "no-store", redirect: "follow", mode: "cors" });
      if (PROXY_BASE_URL) exactUrl(notesResponse.url, [new URL(PROXY_BASE_URL).hostname]);
      else exactUrl(notesResponse.url, API_HOST);
      if (!notesResponse.ok) return packages;
      return enrichArchiveDescriptions(packages, await notesResponse.json(), model);
    } catch (error) {
      if (error?.name === "AbortError") throw error;
      return packages;
    }
  }
  async checkCollectedHistory(signal) {
    if (!PROXY_BASE_URL) return [];
    const query = new URLSearchParams({ device: this.device.id, channel: this.channel.id });
    const endpoint = `${PROXY_BASE_URL}/history/releases?${query}`;
    const response = await fetch(endpoint, { method: "GET", signal, cache: "no-store", redirect: "follow", mode: "cors" });
    exactUrl(response.url, [new URL(PROXY_BASE_URL).hostname]);
    if (!response.ok) fail(`Сервер истории вернул HTTP ${response.status}.`);
    const payload = await response.json();
    if (payload?.schema !== 1 || !Array.isArray(payload.releases) || payload.releases.length > 50) {
      fail("Сервер истории вернул неподдерживаемые данные.");
    }
    return payload.releases.map((item) => {
      if (item?.device_id !== this.device.id || item?.channel_id !== this.channel.id ||
          typeof item.version !== "string" || !item.manifest || item.manifest.version !== item.version) return null;
      const release = this.parse(item.manifest);
      if (release.version !== item.version) return null;
      release.kind = "collected";
      release.changelog = typeof item.changelog === "string" ? item.changelog.slice(0, 10_000) : release.changelog;
      release.firstSeen = typeof item.first_seen === "string" ? item.first_seen : "";
      release.lastSeen = typeof item.last_seen === "string" ? item.last_seen : "";
      return release;
    }).filter(Boolean);
  }
  parse(data) {
    if (!data || typeof data !== "object" || Array.isArray(data)) fail("API не вернул данные прошивки; значение ответа неизвестно.");
    if (typeof data.download_url !== "string" || data.download_url.length > 4096) fail("API вернул некорректный URL прошивки (ожидался HTTPS-адрес официального сервера).");
    const url = exactUrl(data.download_url, FILE_HOSTS);
    const path = decodePath(url.pathname);
    const apiModel = this.channel.id === "licorice" ? this.device.licoriceModel : this.device.model;
    if (!path.includes(`/firmware/encrypted/${apiModel}/`) ||
        !path.includes(`/ota_type_${this.channel.otaType}/`) || !path.endsWith(".xota")) {
      fail("Ссылка не относится к выбранному устройству и каналу.");
    }
    if (typeof data.version !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(data.version)) fail("Некорректная версия прошивки.");
    if (!Number.isSafeInteger(data.size) || !Number.isSafeInteger(data.plain_size) ||
        data.plain_size < 256 || data.plain_size > this.device.maxImage || data.size !== data.plain_size + 202 ||
        data.ota_type !== this.channel.otaType || data.ota_format !== "encrypted_v1") fail("Формат и размер XOTA не поддерживаются.");
    if (typeof data.plain_sha256 !== "string" || !/^[0-9a-f]{64}$/i.test(data.plain_sha256)) fail("Некорректный SHA-256 из API.");
    const alternate = data.checksum?.sha256;
    if (alternate && (typeof alternate !== "string" || !/^[0-9a-f]{64}$/i.test(alternate) || alternate.toLowerCase() !== data.plain_sha256.toLowerCase())) fail("SHA-256 из API не совпадают.");
    const manifest = {
      version: data.version,
      download_url: url.href,
      size: data.size,
      plain_size: data.plain_size,
      ota_type: data.ota_type,
      ota_format: data.ota_format,
      plain_sha256: data.plain_sha256.toLowerCase(),
      checksum: data.checksum?.sha256 ? { sha256: data.checksum.sha256.toLowerCase() } : undefined,
      upload_time: typeof data.upload_time === "string" ? data.upload_time.slice(0, 128) : "",
      change_log: typeof data.change_log === "string" ? data.change_log.slice(0, 10_000) : ""
    };
    return {
      device: this.device, version: data.version, url: url.href, size: data.size, plainSize: data.plain_size,
      stem: `XT_${this.channel.filename}_${data.version}_${this.device.filename}_${this.channel.suffix}`,
      channel: this.channel,
      sha256: data.plain_sha256.toLowerCase(),
      uploaded: typeof data.upload_time === "string" ? data.upload_time : "",
      changelog: typeof data.change_log === "string" ? data.change_log : "",
      manifest
    };
  }
  async download(release, signal, progress) {
    exactUrl(release.url, release.kind === "archive" ? ARCHIVE_HOSTS : FILE_HOSTS);
    const response = await fetch(proxyUrl(release.url), { method: "GET", signal, cache: "no-store", redirect: "follow", mode: "cors" });
    if (PROXY_BASE_URL) exactUrl(response.url, [new URL(PROXY_BASE_URL).hostname]);
    else exactUrl(response.url, FILE_HOSTS);
    if (!response.ok) fail(`Сервер загрузки вернул HTTP ${response.status}.`);
    const length = response.headers.get("Content-Length");
    if (length && Number(length) !== release.size) fail("Размер HTTP-ответа не совпадает с API.");
    if (!response.body) {
      const buffer = new Uint8Array(await response.arrayBuffer());
      checkAbort(signal);
      if (buffer.length !== release.size) fail("Размер загруженного файла не совпадает с API.");
      progress(buffer.length, release.size); return buffer;
    }
    const reader = response.body.getReader();
    const chunks = []; let total = 0;
    for (;;) {
      checkAbort(signal);
      const { value, done } = await reader.read();
      checkAbort(signal);
      if (done) break;
      total += value.length;
      if (total > release.size) { await reader.cancel(); fail("Загруженный файл превышает ожидаемый размер."); }
      chunks.push(value); progress(total, release.size);
    }
    if (total !== release.size) fail("Загруженный файл неполный.");
    const result = new Uint8Array(total); let offset = 0;
    for (const chunk of chunks) { checkAbort(signal); result.set(chunk, offset); offset += chunk.length; }
    return result;
  }
}

// Full images are a separate catalog. The vendor's firmware_type can differ
// from the filename, so do not filter this catalog by the OTA channel.
export async function getFullCatalog(signal) {
  const results = await Promise.allSettled(Object.keys(DEVICES).map(
    (id) => new ReleaseClient(id).checkArchive(signal)
  ));
  checkAbort(signal);
  return {
    items: results.flatMap((result) => result.status === "fulfilled" ? result.value : []),
    failed: results.filter((result) => result.status === "rejected").length
  };
}

export async function verifyArchivedImage(image, release, signal) {
  if (!(image instanceof Uint8Array) || image.length !== release.size) fail("Размер архивного BIN не совпадает с официальным каталогом.");
  const sourceSha256 = hex(await digest(image, signal));
  if (release.sha256 && sourceSha256 !== release.sha256) fail("SHA-256 архивного BIN не совпадает с контрольной суммой источника.");
  const extracted = await extractArchivedApp(image, release.device, signal);
  const plainSha256 = hex(await digest(extracted.image, signal));
  return { image: extracted.image, info: { ...extracted.info, plainSha256,
    archiveSha256: sourceSha256, sourceSha256: release.sha256 || "",
    sourceChecksumPublished: Boolean(release.sha256),
    verificationScope: "Full-image layout, bootloader, app0 partition, chip ID, XOR checksum and app SHA-256 trailer" } };
}

async function extractArchivedApp(fullImage, device, signal) {
  const appOffset = ARCHIVE_APP_OFFSET;
  const tableOffset = 0x8000;
  const imageSizeAt = (start, requireChip = true) => {
    checkAbort(signal);
    if (start + 24 > fullImage.length || fullImage[start] !== 0xe9 ||
        fullImage[start + 1] < 1 || fullImage[start + 1] > 16 || fullImage[start + 23] !== 1) {
      fail("Архив не содержит поддерживаемый ESP image в ожидаемой позиции.");
    }
    const view = new DataView(fullImage.buffer, fullImage.byteOffset, fullImage.byteLength);
    if (requireChip && u16(view, start + 12) !== device.chip) fail("ESP chip ID полного архива не совпадает с выбранным устройством.");
    let offset = start + 24;
    for (let i = 0; i < fullImage[start + 1]; i++) {
      checkAbort(signal);
      if (offset + 8 > fullImage.length) fail("Заголовок ESP-сегмента обрезан.");
      const length = u32(view, offset + 4);
      offset += 8;
      if (length > fullImage.length - offset) fail("Размер ESP-сегмента некорректен.");
      offset += length;
    }
    const checksumAt = Math.floor((offset + 16) / 16) * 16 - 1;
    const end = checksumAt + 33;
    if (end > fullImage.length) fail("Хвост ESP image обрезан.");
    return end - start;
  };

  if (fullImage.length <= appOffset + 24 || fullImage.length > device.maxImage + appOffset) fail("Размер архивной полной прошивки не поддерживается.");
  const bootSize = imageSizeAt(0);
  if (bootSize > appOffset) fail("Загрузчик занимает недопустимый размер.");
  await verifyEspImage(fullImage.subarray(0, bootSize), device.chip, signal, false);

  if (fullImage.length < tableOffset + 32) fail("Таблица разделов ESP отсутствует.");
  const view = new DataView(fullImage.buffer, fullImage.byteOffset, fullImage.byteLength);
  let appPartition = null;
  for (let pos = tableOffset; pos + 32 <= Math.min(tableOffset + 0xc00, fullImage.length); pos += 32) {
    checkAbort(signal);
    const entry = fullImage.subarray(pos, pos + 32);
    if ((entry[0] === 0xeb && entry[1] === 0xeb) || (entry[0] === 0xff && entry[1] === 0xff)) break;
    if (entry[0] !== 0xaa || entry[1] !== 0x50) fail("Таблица разделов ESP повреждена.");
    const kind = entry[2], subtype = entry[3], address = u32(view, pos + 4), size = u32(view, pos + 8);
    const label = new TextDecoder().decode(entry.subarray(12, 28)).split("\0")[0];
    if (kind === 0 && subtype === 0x10 && label === "app0") appPartition = [address, size];
  }
  if (!appPartition || appPartition[0] !== appOffset || appPartition[1] !== device.maxImage) fail("Раздел app0 не совпадает с поддерживаемой разметкой X4.");
  const app = fullImage.subarray(appOffset);
  const info = await verifyEspImage(app, device.chip, signal);
  return { image: app, info: { ...info, archiveFormat: "full-flash", appOffset,
    fullImageSize: fullImage.length, partitionSize: device.maxImage } };
}

/**
 * XTEINK's update endpoint only returns the release currently offered by the
 * API. Keep manifests previously observed by this browser so users can return
 * to them later; every stored record is revalidated against the selected
 * device and channel before it is offered for download.
 */
export class FirmwareHistoryStore {
  constructor(storage) {
    if (storage !== undefined) this.storage = storage;
    else {
      try { this.storage = globalThis.localStorage; }
      catch { this.storage = null; }
    }
  }
  read() {
    if (!this.storage) return [];
    try {
      const raw = this.storage.getItem(HISTORY_STORAGE_KEY) || "null";
      if (raw.length > HISTORY_MAX_BYTES) return [];
      const saved = JSON.parse(raw);
      return saved?.schema === 1 && Array.isArray(saved.releases) ? saved.releases.slice(0, HISTORY_MAX_ENTRIES) : [];
    } catch { return []; }
  }
  list(client) {
    const seen = new Set();
    const releases = [];
    for (const entry of this.read()) {
      if (entry?.deviceId !== client.device.id || entry?.channelId !== client.channel.id || !entry.manifest) continue;
      try {
        const release = client.parse(entry.manifest);
        if (seen.has(release.version)) continue;
        seen.add(release.version);
        releases.push(release);
      } catch { /* Treat browser storage as untrusted input. */ }
    }
    return releases;
  }
  remember(release) {
    if (!this.storage || !release?.manifest || !release.device?.id || !release.channel?.id) return false;
    if (!Object.hasOwn(DEVICES, release.device.id) || !Object.hasOwn(CHANNELS, release.channel.id)) return false;
    try { release = new ReleaseClient(release.device.id, release.channel.id).parse(release.manifest); }
    catch { return false; }
    const groups = new Map();
    for (const entry of this.read()) {
      if (!Object.hasOwn(DEVICES, entry?.deviceId) || !Object.hasOwn(CHANNELS, entry?.channelId) || !entry?.manifest) continue;
      const client = new ReleaseClient(entry.deviceId, entry.channelId);
      try {
        const checked = client.parse(entry.manifest);
        const key = `${entry.deviceId}:${entry.channelId}`;
        const bucket = groups.get(key) || [];
        if (!bucket.some((item) => item.version === checked.version) && bucket.length < HISTORY_LIMIT) bucket.push(checked);
        groups.set(key, bucket);
      } catch { /* Do not preserve corrupt or mismatched cached manifests. */ }
    }
    const currentKey = `${release.device.id}:${release.channel.id}`;
    const bucket = (groups.get(currentKey) || []).filter((item) => item.version !== release.version);
    groups.set(currentKey, [release, ...bucket].slice(0, HISTORY_LIMIT));
    const entries = [];
    for (const [key, releases] of groups) {
      const [deviceId, channelId] = key.split(":");
      for (const item of releases) entries.push({ deviceId, channelId, manifest: item.manifest });
    }
    try {
      this.storage.setItem(HISTORY_STORAGE_KEY, JSON.stringify({ schema: 1, releases: entries.slice(0, HISTORY_MAX_ENTRIES) }));
      return true;
    } catch { return false; }
  }
}

function deriveKey(channel) {
  if (!Number.isInteger(channel) || channel < 0 || channel >= KEY_TABLES.length) fail("Неподдерживаемый тип OTA.");
  const table = fromHex(KEY_TABLES[channel]);
  return table.map((value, i) => value ^ ((17 * i - 0x5b) & 255));
}
async function aesCtrDecrypt(ciphertext, iv, channel) {
  const key = await crypto.subtle.importKey("raw", deriveKey(channel), { name: "AES-CTR" }, false, ["decrypt"]);
  return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-CTR", counter: iv, length: 128 }, key, ciphertext));
}
async function verifyEspImage(image, chip, signal, requireAppDescriptor = true) {
  checkAbort(signal);
  if (image.length < 24 || image[0] !== 0xe9 || image[1] < 1 || image[1] > 16) fail("BIN не является поддерживаемым ESP image.");
  const view = new DataView(image.buffer, image.byteOffset, image.byteLength);
  if (u16(view, 12) !== chip || image[23] !== 1) fail("ESP chip ID или SHA-256 флаг не поддерживается.");
  let offset = 24, checksum = 0xef, descriptor = null;
  for (let i = 0; i < image[1]; i++) {
    checkAbort(signal);
    if (offset + 8 > image.length) fail("Заголовок ESP-сегмента обрезан.");
    const length = u32(view, offset + 4); offset += 8;
    if (length > image.length - offset) fail("Размер ESP-сегмента некорректен.");
    const segment = image.subarray(offset, offset + length);
    if (i === 0) {
      if (segment.length >= 80 && hex(segment.subarray(0, 4)) === "3254cdab") descriptor = segment;
      else if (requireAppDescriptor) fail("ESP app descriptor не обнаружен.");
    }
    for (let j = 0; j < segment.length; j++) { if ((j & 0x3fff) === 0) checkAbort(signal); checksum ^= segment[j]; }
    offset += length;
  }
  const checksumAt = (Math.floor((offset + 16) / 16) * 16) - 1;
  if (checksumAt + 33 !== image.length) fail("Некорректная длина хвоста ESP image.");
  for (let i = offset; i < checksumAt; i++) { if ((i & 0x3fff) === 0) checkAbort(signal); if (image[i] !== 0) fail("Неправильный padding ESP image."); }
  if (image[checksumAt] !== checksum) fail("ESP XOR checksum не совпадает.");
  const trailerHash = await digest(image.subarray(0, checksumAt + 1), signal);
  if (hex(trailerHash) !== hex(image.subarray(checksumAt + 1))) fail("SHA-256 хвоста ESP image не совпадает.");
  const decoder = new TextDecoder("utf-8", { fatal: false });
  return {
    chipId: chip, segments: image[1],
    appVersion: descriptor ? decoder.decode(descriptor.subarray(16, 48)).split("\0")[0] : "",
    project: descriptor ? decoder.decode(descriptor.subarray(48, 80)).split("\0")[0] : ""
  };
}
export async function extractAndVerify(packageBytes, release, signal) {
  checkAbort(signal);
  if (!(packageBytes instanceof Uint8Array) || packageBytes.length !== release.size ||
      new TextDecoder().decode(packageBytes.subarray(0, 4)) !== "XOTA") fail("Размер или заголовок XOTA некорректен.");
  const device = release.device || DEVICES[DEFAULT_DEVICE];
  const decoded = await aesCtrDecrypt(packageBytes.subarray(20), packageBytes.subarray(4, 20), release.channel?.otaType ?? device.otaType);
  checkAbort(signal);
  const meta = decoded.subarray(0, 182), image = decoded.subarray(182);
  const view = new DataView(meta.buffer, meta.byteOffset, meta.byteLength);
  if (u32(view, 0) !== release.plainSize || meta[36] !== (release.channel?.otaType ?? device.otaType) || meta[37] !== 0 ||
      hex(meta.subarray(4, 36)) !== release.sha256) fail("Внутренние метаданные XOTA не совпадают с API.");
  const metadataDevice = cstring(meta.subarray(70, 94), "device");
  const metadataVariant = cstring(meta.subarray(94, 118), "variant");
  // XOTA metadata identifies the hardware family, not the API channel model.
  const expectedMetadataDevice = device.imageDevice;
  if (metadataDevice !== expectedMetadataDevice) {
    fail(`XOTA target device mismatch: контейнер ${metadataDevice}, ожидается ${expectedMetadataDevice} для канала ${release.channel?.id || "unknown"}.`);
  }
  // XOTA variant denotes the package variant: Licorice or the XTOS panel variant.
  const expectedMetadataVariant = release.channel?.id === "licorice" ? "Licorice" : device.variant;
  if (metadataVariant !== expectedMetadataVariant) {
    fail(`XOTA package variant mismatch: контейнер ${metadataVariant}, ожидается ${expectedMetadataVariant}.`);
  }
  if (image.length !== release.plainSize || hex(await digest(image, signal)) !== release.sha256) fail("Размер или SHA-256 BIN не совпадает с API.");
  checkAbort(signal);
  const info = await verifyEspImage(image, device.chip, signal);
  checkAbort(signal);
  return {
    image,
    info: {
      ...info, metadataVersion: cstring(meta.subarray(38, 70), "metadata version"),
      device: device.id, plainSha256: release.sha256, xotaSha256: hex(await digest(packageBytes, signal))
    }
  };
}
