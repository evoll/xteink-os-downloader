import http from "node:http";
import https from "node:https";
import { readFileSync } from "node:fs";
import { URL } from "node:url";
import { readHistory } from "./history.js";

try {
  for (const line of readFileSync(new URL("./.env", import.meta.url), "utf8").split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (!match || process.env[match[1]] !== undefined) continue;
    let value = match[2];
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) value = value.slice(1, -1);
    process.env[match[1]] = value;
  }
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}

const HOST = process.env.HOST || "127.0.0.1";
const PORT = Number(process.env.PORT || 8787);
const PAGE_ORIGINS = (process.env.PAGE_ORIGINS || "").split(",").map((x) => x.trim()).filter(Boolean);
const API_HOST = "api-prod.xteink.cc";
const FILE_HOSTS = new Set([
  "fw.cdn-xteink.com",
  "overseas-static-file.oss-ap-southeast-1.aliyuncs.com",
  "overseas-cdn-file.xteink.com"
]);
const MODEL_OTA_TYPES = new Map([
  ["ESP32S3_X4_TL_Licorice", "1"], ["ESP32S3_X4_CLA_Licorice", "1"],
  ["ESP32S3_X4_TL_SSD1677", "0"], ["ESP32S3_X4_CLA_SSD1677", "0"]
]);
const MAX_FIRMWARE_BYTES = 0x7e0000 + 202;
const RATE_WINDOW_MS = 60_000;
const RATE_MAX = 60;
const MAX_REDIRECTS = 3;
const UPSTREAM_TIMEOUT_MS = 30_000;
const HISTORY_FILE = process.env.HISTORY_FILE || "/var/lib/xteink-proxy/history.json";
const requests = new Map();

if (!Number.isInteger(PORT) || PORT < 1 || PORT > 65535) throw new Error("PORT must be a valid TCP port");
if (!PAGE_ORIGINS.length || PAGE_ORIGINS.some((origin) => {
  try { const url = new URL(origin); return url.protocol !== "https:" || url.origin !== origin; }
  catch { return true; }
})) {
  throw new Error("PAGE_ORIGINS must contain one or more exact HTTPS origins; refusing to start an unrestricted bridge");
}

function corsHeaders(req, extra = {}) {
  const origin = req.headers.origin || "";
  return {
    ...(PAGE_ORIGINS.includes(origin) ? {
      "access-control-allow-origin": origin,
      "access-control-expose-headers": "content-length,content-type,etag,last-modified",
      vary: "Origin"
    } : {}),
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    ...extra
  };
}
function sendError(req, res, status, message, extra = {}) {
  if (res.headersSent) { res.destroy(); return; }
  res.writeHead(status, corsHeaders(req, { "content-type": "application/json; charset=utf-8", ...extra }));
  res.end(JSON.stringify({ error: message }));
}
function rateLimited(req) {
  const key = req.socket.remoteAddress || "unknown";
  const now = Date.now();
  let entry = requests.get(key);
  if (!entry || now - entry.start >= RATE_WINDOW_MS) entry = { start: now, count: 0 };
  entry.count += 1;
  requests.set(key, entry);
  if (requests.size > 2000) {
    for (const [ip, value] of requests) if (now - value.start >= RATE_WINDOW_MS) requests.delete(ip);
  }
  return entry.count > RATE_MAX;
}
function parseTarget(req) {
  let requestUrl;
  try { requestUrl = new URL(req.url || "/", "http://bridge.invalid"); }
  catch { return null; }
  if (!requestUrl.pathname.startsWith("/https://")) return null;
  try { return new URL(requestUrl.pathname.slice(1) + requestUrl.search); }
  catch { return null; }
}
function parseHistoryRequest(req) {
  let url;
  try { url = new URL(req.url || "/", "http://bridge.invalid"); }
  catch { return { matched: true, error: "Invalid history request" }; }
  if (url.pathname !== "/history/releases") return { matched: false };
  const keys = [...url.searchParams.keys()];
  const deviceId = url.searchParams.get("device");
  const channelId = url.searchParams.get("channel");
  if (keys.length !== 2 || new Set(keys).size !== 2 || !keys.includes("device") || !keys.includes("channel") ||
      !["x4pro", "x4classic"].includes(deviceId) || !["licorice", "xtos"].includes(channelId)) {
    return { matched: true, error: "Invalid history filter" };
  }
  return { matched: true, deviceId, channelId };
}
async function serveHistory(req, res, selection) {
  if (selection.error) return sendError(req, res, 400, selection.error);
  if (req.method === "OPTIONS") {
    const requestedMethod = (req.headers["access-control-request-method"] || "GET").toUpperCase();
    if (requestedMethod !== "GET") return sendError(req, res, 405, "Preflight method not allowed", { allow: "GET" });
    if (req.headers["access-control-request-headers"]?.trim()) return sendError(req, res, 400, "Custom request headers are not allowed");
    res.writeHead(204, corsHeaders(req, { "access-control-allow-methods": "GET, OPTIONS", "access-control-max-age": "600" }));
    return res.end();
  }
  if (req.method !== "GET") return sendError(req, res, 405, "Method not allowed", { allow: "GET, OPTIONS" });
  try {
    const result = await readHistory(HISTORY_FILE, selection);
    const body = JSON.stringify(result);
    res.writeHead(200, corsHeaders(req, { "content-type": "application/json; charset=utf-8", "content-length": Buffer.byteLength(body) }));
    res.end(body);
  } catch (error) {
    console.error("Firmware history read failed:", error.message);
    sendError(req, res, 503, "Firmware history is temporarily unavailable");
  }
}
function isApiTarget(target) {
  return target.hostname === API_HOST &&
    target.pathname === "/api/v1/check-update";
}
function isArchiveApiTarget(target) {
  if (target.hostname !== API_HOST) return false;
  const query = target.searchParams;
  const model = query.get("model_code");
  const keys = [...query.keys()];
  if (!["ESP32S3_X4_TL", "ESP32S3_X4_CLA"].includes(model) || new Set(keys).size !== keys.length) return false;
  if (target.pathname === "/api/v2/public/firmware/full-packages/history") {
    return keys.length === 3 && query.get("lang") === "en" && query.get("limit") === "50" &&
      keys.every((key) => ["model_code", "lang", "limit"].includes(key));
  }
  if (target.pathname === "/api/v2/public/firmware-announcements/timeline") {
    const page = Number(query.get("page"));
    return keys.length === 4 && query.get("lang") === "en" && Number.isInteger(page) && page >= 1 && page <= 3 &&
      query.get("page_size") === "20" && keys.every((key) => ["model_code", "lang", "page", "page_size"].includes(key));
  }
  return false;
}
function isValidApiQuery(query) {
  const keys = [...query.keys()];
  return keys.length === 5 && new Set(keys).size === 5 &&
    MODEL_OTA_TYPES.get(query.get("device_type")) === query.get("ota_type") &&
    query.get("lng") === "en" &&
    query.get("device_id") === "" &&
    query.get("current_version") === "V0.0.0" &&
    keys.every((key) => ["device_type", "ota_type", "lng", "device_id", "current_version"].includes(key));
}
function isValidXotaTarget(target) {
  if (!FILE_HOSTS.has(target.hostname)) return false;
  const match = target.pathname.match(/^\/firmware\/encrypted\/(ESP32S3_X4_TL_Licorice|ESP32S3_X4_CLA_Licorice|ESP32S3_X4_TL_SSD1677|ESP32S3_X4_CLA_SSD1677)\/[^/]+\/ota_type_([01])\/[^/]+\.xota$/);
  return Boolean(match && MODEL_OTA_TYPES.get(match[1]) === match[2]);
}
function isValidArchivedBinTarget(target) {
  if (!["fw.cdn-xteink.com", "overseas-cdn-file.xteink.com"].includes(target.hostname) || target.search) return false;
  let path;
  try { path = decodeURIComponent(target.pathname); } catch { return false; }
  if (!path.startsWith("/admin_uploads/firmware/full/") || !path.endsWith(".bin")) return false;
  if (path.split("/").some((part) => part === "." || part === "..")) return false;
  const name = path.split("/").at(-1);
  if (!name.includes("_full-") || name.includes("..")) return false;
  return (name.toUpperCase().includes("X4PRO") || name.toUpperCase().includes("X4CLA")) &&
    !/[\\\u0000-\u001f]/.test(name);
}
function targetKind(target) {
  if (target?.protocol !== "https:" || target.username || target.password || target.port || target.hash) return null;
  if (isApiTarget(target) && isValidApiQuery(target.searchParams)) return "api";
  if (isArchiveApiTarget(target)) return "archiveApi";
  if (isValidArchivedBinTarget(target)) return "archiveFile";
  if (isValidXotaTarget(target)) return "file";
  return null;
}
function validateRedirect(target, kind) {
  if (target.protocol !== "https:" || target.username || target.password || target.port || target.hash) return false;
  if (kind === "api") return isApiTarget(target) && isValidApiQuery(target.searchParams);
  if (kind === "archiveApi") return isArchiveApiTarget(target);
  if (kind === "archiveFile") return isValidArchivedBinTarget(target);
  return isValidXotaTarget(target);
}
function requestUpstream(req, res, target, kind, redirects = 0) {
  const upstream = https.request(target, {
    method: "GET",
    headers: {
      "accept": req.headers.accept || "*/*",
      "user-agent": "Licorice-EN-Downloader/1.0"
    }
  }, (upstreamRes) => {
    const status = upstreamRes.statusCode || 502;
    if ([301, 302, 303, 307, 308].includes(status) && upstreamRes.headers.location) {
      upstreamRes.resume();
      if (redirects >= MAX_REDIRECTS) return sendError(req, res, 502, "Too many upstream redirects");
      let next;
      try { next = new URL(upstreamRes.headers.location, target); }
      catch { return sendError(req, res, 502, "Invalid upstream redirect"); }
      if (!validateRedirect(next, kind)) return sendError(req, res, 502, "Upstream redirect escaped the allowlist");
      return requestUpstream(req, res, next, kind, redirects + 1);
    }

    const lengthHeader = upstreamRes.headers["content-length"];
    if (["file", "archiveFile"].includes(kind) && lengthHeader !== undefined) {
      const length = Number(lengthHeader);
      if (!Number.isSafeInteger(length) || length < 0 || length > MAX_FIRMWARE_BYTES) {
        upstreamRes.destroy();
        return sendError(req, res, 413, "Firmware package exceeds size limit");
      }
    }

    const headers = corsHeaders(req);
    for (const name of ["content-type", "content-length", "content-disposition", "etag", "last-modified", "accept-ranges"]) {
      if (upstreamRes.headers[name] !== undefined) headers[name] = upstreamRes.headers[name];
    }
    res.writeHead(status, headers);
    let received = 0;
    upstreamRes.on("data", (chunk) => {
      received += chunk.length;
      if (["file", "archiveFile"].includes(kind) && received > MAX_FIRMWARE_BYTES) {
        upstreamRes.destroy();
        res.destroy();
      }
    });
    upstreamRes.on("error", () => res.destroy());
    upstreamRes.pipe(res);
  });
  upstream.setTimeout(UPSTREAM_TIMEOUT_MS, () => upstream.destroy(new Error("Upstream timeout")));
  upstream.on("error", (error) => {
    if (!res.headersSent) sendError(req, res, 502, "Upstream request failed");
    else res.destroy();
    console.error("Upstream request failed:", error.message);
  });
  upstream.end();
}

const server = http.createServer((req, res) => {
  const origin = req.headers.origin || "";
  if (!PAGE_ORIGINS.includes(origin)) return sendError(req, res, 403, "Origin not allowed");
  if (rateLimited(req)) return sendError(req, res, 429, "Rate limit exceeded");

  const historyRequest = parseHistoryRequest(req);
  if (historyRequest.matched) return void serveHistory(req, res, historyRequest);

  const target = parseTarget(req);
  if (!target) return sendError(req, res, 400, "Invalid proxy URL");
  const kind = targetKind(target);
  if (!kind) return sendError(req, res, 404, "Target is not an allowed XTEINK EN firmware resource");

  if (req.method === "OPTIONS") {
    const requestedMethod = (req.headers["access-control-request-method"] || "GET").toUpperCase();
    if (requestedMethod !== "GET") return sendError(req, res, 405, "Preflight method not allowed", { allow: "GET" });
    const requestedHeaders = req.headers["access-control-request-headers"];
    const headers = corsHeaders(req, {
      "access-control-allow-methods": "GET, OPTIONS",
      "access-control-max-age": "600"
    });
    if (requestedHeaders && requestedHeaders.trim()) {
      return sendError(req, res, 400, "Custom request headers are not allowed");
    }
    res.writeHead(204, headers);
    return res.end();
  }
  if (req.method !== "GET") return sendError(req, res, 405, "Method not allowed", { allow: "GET, OPTIONS" });
  requestUpstream(req, res, target, kind);
});

server.listen(PORT, HOST, () => console.log(`Licorice restricted CORS bridge listening on :${PORT}`));
