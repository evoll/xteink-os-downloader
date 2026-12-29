import { ReleaseClient, FirmwareHistoryStore, extractAndVerify, verifyArchivedImage, selectArchiveChannel, selectApplicationHistory, DEVICES, DEFAULT_DEVICE, CHANNELS, DEFAULT_CHANNEL } from "./firmware.js?v=0.3.3-dev-r5";
import { withDeadline } from "./request-control.js?v=0.3.3-dev-r5";
import { initI18n, getLanguage, t } from "./i18n.js?v=0.3.3-dev-r5";

initI18n();

const $ = (id) => document.getElementById(id);
let savedDevice = DEFAULT_DEVICE;
try { if (["x4pro", "x4classic"].includes(localStorage.getItem("licorice-device"))) savedDevice = localStorage.getItem("licorice-device"); } catch {}
let savedChannel = DEFAULT_CHANNEL;
try { if (Object.hasOwn(CHANNELS, localStorage.getItem("licorice-channel"))) savedChannel = localStorage.getItem("licorice-channel"); } catch {}
const history = new FirmwareHistoryStore();
let globalCatalog = [];
const catalogReady = withDeadline(async signal => {
  const response = await fetch(new URL("./global-history.json?v=0.3.3-dev-r5", import.meta.url), { signal });
  return response.ok ? response.json() : null;
}, null, 8000).then(data => { if (data?.schema === 1 && Array.isArray(data.entries)) globalCatalog = data.entries.slice(0, 200); }).catch(() => {});
function globalReleases(client) { return globalCatalog.map(entry => client.parseReference(entry)).filter(Boolean); }
const state = { release: null, latestVersion: null, releasesByVersion: new Map(), archived: [], collected: [], busy: false, controller: null, checkController: null, deviceId: savedDevice, channelId: savedChannel, verifiedUrl: null, downloadMode: "app" };
$("deviceSelect").value = state.deviceId;
$("channelSelect").value = state.channelId;
$("deviceName").textContent = DEVICES[state.deviceId].name;
$("versionSelect").setAttribute("aria-label", t("Версия прошивки"));
function updateDeviceTag() {
  $("deviceTag").textContent = t("Неофициальный проект · {device} · {channel}").replace("{device}", DEVICES[state.deviceId].name).replace("{channel}", CHANNELS[state.channelId].name);
}
updateDeviceTag();
window.addEventListener("licorice-language-change", updateDeviceTag);
function updateManualLink() {
  const language = getLanguage();
  $("manualLink").href = language === "ru" ? "./manual/ru/" : language === "ja" ? "./manual/ja/" : "./manual/";
}
updateManualLink();
window.addEventListener("licorice-language-change", updateManualLink);

function status(message, kind = "") {
  $("status").textContent = message;
  $("status").className = "status" + (kind ? " " + kind : "");
}
function bytes(n) {
  if (!Number.isFinite(n)) return "—";
  return new Intl.NumberFormat(document.documentElement.lang || "ru-RU", { maximumFractionDigits: 2 }).format(n / 1024 / 1024) + " MiB";
}
function clearDownloadArtifacts() {
  closeDownloadMenu();
  $("progress").classList.add("hidden");
  $("progress").value = 0;
  $("fileInfo").textContent = "";
  $("verifiedDownload").classList.add("hidden");
  if (state.verifiedUrl) URL.revokeObjectURL(state.verifiedUrl);
  state.verifiedUrl = null;
  $("corsFallback").classList.add("hidden");
  $("xotaFileInput").value = "";
}
function resetRelease() {
  state.release = null;
  $("archiveFilenameRow").classList.add("hidden");
  state.latestVersion = null;
  clearDownloadArtifacts();
  $("downloadButton").disabled = true;
  updateDownloadOptions();
  $("sizeHint").classList.add("hidden");
  for (const id of ["packageSize", "imageSize", "uploaded", "sha"]) $(id).textContent = "—";
  $("changelog").textContent = t("Нет актуальной информации.");
}
function closeDownloadMenu() {
  $("downloadMenu").classList.add("hidden");
  $("downloadOptions").setAttribute("aria-expanded", "false");
}
function updateDownloadOptions() {
  const available = state.downloadMode === "app" && state.release && state.release.kind !== "archive";
  $("downloadOptions").classList.toggle("hidden", !available);
  $("downloadButton").classList.toggle("no-alternative", !available);
  $("downloadOptions").disabled = !available || state.busy;
  if (available) $("directXota").href = state.release.url;
  else $("directXota").removeAttribute("href");
  if (!available || state.busy) closeDownloadMenu();
}
function setCancelable(value) { $("cancelButton").disabled = !value; }
function scheduleStageHint() { return setTimeout(() => { if (state.busy) status(t("Проверка образа выполняется локально…")); }, 1500); }
function setBusy(value) {
  state.busy = value;
  $("deviceSelect").disabled = value;
  $("channelSelect").disabled = value;
  $("versionSelect").disabled = value || state.releasesByVersion.size === 0;
  $("checkButton").disabled = value;
  $("downloadButton").disabled = value || !state.release;
  updateDownloadOptions();
  // Switching tabs cancels a metadata check. Downloads remain cancellable
  // through the cancel button and cannot be switched mid-save.
  for (const id of ["appTab", "fullTab"]) $(id).disabled = value && !state.checkController;
}
function clientForSelection() { return new ReleaseClient(state.deviceId, state.channelId); }
function setDownloadMode(mode) {
  if (!["app", "full"].includes(mode) || state.downloadMode === mode) return;
  if (state.busy) {
    if (!state.checkController) return;
    state.checkController.abort();
    state.checkController = null;
    state.controller = null;
    setBusy(false);
  }
  state.downloadMode = mode;
  state.archived = [];
  updateDeviceTag();
  $("deviceName").textContent = DEVICES[state.deviceId].name;
  $("appTab").setAttribute("aria-selected", String(mode === "app"));
  $("fullTab").setAttribute("aria-selected", String(mode === "full"));
  $("firmwarePanel").setAttribute("aria-labelledby", mode === "full" ? "fullTab" : "appTab");
  $("downloadButton").textContent = t(mode === "full" ? "Скачать полный flash-образ" : "Скачать проверенный BIN");
  $("imageSize").previousElementSibling.textContent = t(mode === "full" ? "Размер полного образа" : "Размер BIN");
  $("modeInfo").textContent = t(mode === "full" ? "Полные образы показаны для выбранного устройства и канала. Канал архивного образа определяется по данным API и имени файла." : "BIN приложения: получить файл app0 из OTA или официального архивного образа.");
  $("formatValue").textContent = t(mode === "full" ? "Полный бинарный образ ESP32-S3" : "XOTA encrypted_v1 или официальный архив");
  resetRelease();
  refreshVersionChoices(clientForSelection());
  void checkRelease();
}
function refreshVersionChoices(client, current = null, selected = "") {
  const cached = history.list(client);
  const choices = current ? [current] : [];
  const known = state.downloadMode === "full"
    ? selectArchiveChannel(state.archived, client.device.id, client.channel.id)
    : selectApplicationHistory([...state.collected, ...cached, ...globalReleases(client)], client.device.id, client.channel.id);
  for (const release of known) {
    if (!choices.some((item) => item.version === release.version && item.device.id === release.device.id && (state.downloadMode !== "full" || item.url === release.url))) choices.push(release);
  }
  const releaseKey = (release) => `${release.kind || "ota"}:${release.device.id}:${release.version}:${release.url}`;
  state.releasesByVersion = new Map(choices.map((release) => [releaseKey(release), release]));
  const select = $("versionSelect");
  select.replaceChildren();
  if (!choices.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = t("Сначала проверьте обновления");
    select.append(option);
    select.value = "";
    select.disabled = true;
    return;
  }
  for (const release of choices) {
    const option = document.createElement("option");
    option.value = releaseKey(release);
    option.textContent = (state.downloadMode === "full" ? release.device.name + " · " : "") + release.version + (release.kind === "archive" ? ` — ${t("официальный архив")}: ${state.downloadMode === "full" ? release.channel.name : release.firmwareTypeName}` : release.version === state.latestVersion ? ` — ${t("текущая версия API")}` : release.kind === "reference" ? ` — ${t("Международный архив ссылок")}` : release.kind === "collected" ? ` — ${t("зафиксировано сервером")}` : ` — ${t("сохранена в этом браузере")}`);
    select.append(option);
  }
  const selectedRelease = [...state.releasesByVersion.entries()].find(([key, release]) => key === selected || release.url === selected || release.version === selected);
  select.value = selectedRelease?.[0] || "";
  select.disabled = state.busy;
}
function showRelease(release) {
  if (state.release?.url !== release.url || state.release?.version !== release.version) clearDownloadArtifacts();
  state.release = release;
  updateDownloadOptions();
  $("xotaFallbackLink").href = release.url;
  $("packageSize").textContent = bytes(release.size);
  $("imageSize").textContent = bytes(state.downloadMode === "full" ? release.size : release.plainSize);
  const hint = $("sizeHint");
  hint.classList.toggle("hidden", release.kind !== "reference");
  hint.textContent = t(release.size ? "Размер XOTA получен из HTTP-заголовка CDN. Размер BIN рассчитан до проверки контейнера." : "Размер не опубликован. Он будет проверен после загрузки.");
  $("deviceName").textContent = state.downloadMode === "full" ? release.device.name : DEVICES[state.deviceId].name;
  $("archiveFilenameRow").classList.toggle("hidden", state.downloadMode !== "full");
  $("archiveFilename").textContent = state.downloadMode === "full" ? decodeURIComponent(new URL(release.url).pathname.split("/").at(-1)) : "";
  $("uploaded").textContent = release.uploaded || t("Не указана API");
  $("sha").textContent = release.sha256 || t("Источник не опубликовал SHA-256");
  $("changelog").textContent = release.changelog || t("Описание обновления отсутствует.");
  $("downloadButton").disabled = state.busy;
}
function selectRelease() {
  if (state.busy) return;
  const release = state.releasesByVersion.get($("versionSelect").value);
  if (!release) return;
  showRelease(release);
  if (release.kind === "archive") {
    status(t("Выбрана версия из официального архива. Проверяются структура ESP-образа и встроенные контрольные поля; источник не опубликовал SHA-256."), "warn");
  } else if (release.kind === "collected") {
    status(t("Выбрана версия из общего архива проекта. Ссылка ведёт на официальный сервер производителя."), "warn");
  } else if (release.version === state.latestVersion) {
    status(t("Получены данные официальной прошивки {device} {channel}. Можно загружать BIN.").replace("{device}", DEVICES[state.deviceId].name).replace("{channel}", CHANNELS[state.channelId].name));
  } else {
    status(t("Выбрана ранее полученная версия {version}.").replace("{version}", release.version), "warn");
  }
}
async function checkRelease() {
  if (state.busy) return;
  const controller = new AbortController();
  state.controller = controller; state.checkController = controller;
  setBusy(true); setCancelable(true);
  const active = () => { if (controller.signal.aborted || state.controller !== controller) throw new DOMException("Operation cancelled", "AbortError"); };
  resetRelease();
  if (state.downloadMode === "full") state.archived = [];
  const client = clientForSelection();
  refreshVersionChoices(client);
  $("progress").classList.add("hidden"); status(t("Запрос к официальному Global API…"));
  try {
    if (state.downloadMode === "full") {
      const archived = await withDeadline(signal => client.checkArchive(signal), controller.signal);
      active();
      state.archived = archived;
      const available = selectArchiveChannel(state.archived, client.device.id, client.channel.id);
      refreshVersionChoices(client, null, available[0]?.url || "");
      if (available[0]) {
        showRelease(available[0]);
        status(t("Официальный полный flash-образ доступен. После проверки файл будет сохранён целиком."));
      } else {
        status(t("В официальном каталоге нет полного образа для выбранного устройства и канала."), "warn");
      }
      return;
    }
    await catalogReady;
    active();
    const cachedFirst = [...history.list(client), ...globalReleases(client)][0];
    if (cachedFirst) {
      refreshVersionChoices(client, null, cachedFirst.version);
      showRelease(cachedFirst);
    }
    const [current, collected] = await Promise.allSettled([
      withDeadline(signal => client.check(signal), controller.signal),
      withDeadline(signal => client.checkCollectedHistory(signal), controller.signal)
    ]);
    active();
    const release = current.status === "fulfilled" ? current.value : null;
    const currentError = current.status === "rejected" ? current.reason : null;
    state.archived = [];
    const historyError = collected.status === "rejected";
    state.collected = historyError ? [] : collected.value;
    if (!release) {
      refreshVersionChoices(client);
      const firstArchive = selectApplicationHistory([...state.collected, ...history.list(client), ...globalReleases(client)], client.device.id, client.channel.id)[0];
      if (firstArchive) {
        refreshVersionChoices(client, null, firstArchive.version);
        showRelease(firstArchive);
        status(currentError ? t("Не удалось получить текущую версию API, но архивные версии доступны.") : t("Официальный API не сообщил о новой прошивке. Доступны версии из архива проекта."), "warn");
      } else if (currentError) throw currentError;
      else status(historyError ? t("Официальный API и архив версий недоступны.") : t("Официальный API не сообщил о доступной прошивке."), "warn");
      return;
    }
    state.latestVersion = release.version;
    history.remember(release);
    refreshVersionChoices(client, release, release.version);
    showRelease(release);
    $("corsFallback").classList.add("hidden");
    status(t("Получены данные официальной прошивки {device} {channel}. Можно загружать BIN.").replace("{device}", DEVICES[state.deviceId].name).replace("{channel}", CHANNELS[state.channelId].name));
    if (historyError) status(t("Текущая версия получена; общий архив ссылок сейчас недоступен."), "warn");
    else if (state.collected.length) status(t("Получена текущая версия и архив версий проекта ({count}).").replace("{count}", String(state.collected.length)));
    else if (state.archived.some((item) => item.channel.id === client.channel.id)) status(t("Получена текущая прошивка и версии из официального архива."));
  } catch (error) {
    if (state.controller !== controller) return;
    const message = error?.name === "AbortError" ? t("Проверка отменена.") : (error instanceof TypeError ? t("Браузер не получил ответ. Проверьте соединение и CORS-разрешения серверов XTEINK.") : (t(error?.message || "") || t("Не удалось получить информацию о прошивке.")));
    status(message, error?.name === "AbortError" ? "warn" : "error");
  } finally {
    if (state.controller === controller) {
      state.controller = null; state.checkController = null; setCancelable(false); setBusy(false);
    }
  }
}

async function saveVerifiedImage(image, filename, expectedSize = state.release?.plainSize, fileLabel = "Сохранить проверенный BIN") {
  $("verifiedDownload").classList.add("hidden");
  if (!(image instanceof Uint8Array) || image.byteLength === 0) {
    throw new Error("Проверенный BIN пуст или имеет неподдерживаемый формат.");
  }
  if (Number.isSafeInteger(expectedSize) && image.byteLength !== expectedSize) {
    throw new Error("Размер проверенного BIN не совпадает с ожидаемым размером.");
  }

  // Always make a fresh, tightly-sized byte copy. Do not pass a view backed by
  // the decrypted XOTA buffer to Blob or the File System Access API.
  const copy = new Uint8Array(image.byteLength);
  copy.set(image);
  const blob = new Blob([copy], { type: "application/octet-stream" });
  if (blob.size !== image.byteLength) {
    throw new Error(`Ошибка подготовки BIN: Blob содержит ${blob.size} байт вместо ${image.byteLength}.`);
  }

  // Read the Blob back before exposing it as a download. This catches browser
  // serialization failures instead of silently offering an empty/corrupt file.
  const roundTrip = new Uint8Array(await blob.arrayBuffer());
  if (roundTrip.byteLength !== image.byteLength) {
    throw new Error("Браузер сформировал BIN неправильного размера.");
  }
  const [sourceHash, blobHash] = await Promise.all([
    crypto.subtle.digest("SHA-256", copy),
    crypto.subtle.digest("SHA-256", roundTrip)
  ]);
  const toHex = (value) => [...new Uint8Array(value)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  if (toHex(sourceHash) !== toHex(blobHash)) {
    throw new Error("Контрольная сумма подготовленного файла не совпадает с проверенным BIN.");
  }

  if (state.verifiedUrl) URL.revokeObjectURL(state.verifiedUrl);
  state.verifiedUrl = URL.createObjectURL(blob);
  const link = $("verifiedDownloadLink");
  link.href = state.verifiedUrl;
  link.download = filename;
  link.setAttribute("type", "application/octet-stream");
  link.textContent = t(fileLabel) + ` (${bytes(blob.size)})`;
  $("verifiedDownloadTitle").textContent = t(state.downloadMode === "full" ? "Полный flash-образ проверен." : "BIN проверен.");
  $("verifiedDownload").classList.remove("hidden");
  return { mode: "manual", size: blob.size, sha256: toHex(blobHash) };
}

async function downloadFirmware() {
  if (!state.release || state.busy) return;
  setBusy(true);
  state.controller = new AbortController();
  setCancelable(true);
  const controller = state.controller;
  $("progress").classList.remove("hidden");
  $("progress").value = 0;
  $("fileInfo").textContent = "";
  let stageHint = null;
  let downloading = true;
  try {
    status(state.release.kind === "archive" ? t("Загрузка BIN из официального архива…") : t("Загрузка зашифрованного XOTA…"));
    const packageBytes = await new ReleaseClient(state.deviceId, state.channelId).download(state.release, controller.signal, (loaded, total) => {
      $("progress").value = total ? Math.min(100, loaded / total * 100) : 0;
      const progressLabel = state.release.kind === "archive" ? t("Загрузка BIN: ") : t("Загрузка XOTA: ");
      status(total ? progressLabel + bytes(loaded) + " / " + bytes(total) : progressLabel + bytes(loaded));
    });
    downloading = false;
    status(state.release.kind === "archive" ? t("Проверка ESP32-S3 BIN из официального архива…") : t("Расшифровка, извлечение и проверка ESP32-S3 BIN…"));
    stageHint = scheduleStageHint();
    const verified = state.release.kind === "archive" ? await verifyArchivedImage(packageBytes, state.release, controller.signal) : await extractAndVerify(packageBytes, state.release, controller.signal);
    if (stageHint) { clearTimeout(stageHint); stageHint = null; }
    if (state.downloadMode === "full") {
      if (state.release.kind !== "archive") throw new Error("Полный flash-образ отсутствует для выбранной версии.");
      const fullHash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", packageBytes))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
      const savedFull = await saveVerifiedImage(packageBytes, `${state.release.stem}_FULL.bin`, state.release.size, "Сохранить полный flash-образ");
      $("fileInfo").textContent = t("SHA-256 полного образа: ") + fullHash + (verified.info.sourceChecksumPublished ? " · " + t("Контрольная сумма совпала с каталогом") : " · " + t("Источник не опубликовал SHA-256"));
      status(t("Полный flash-образ проверен и подготовлен к сохранению: ") + bytes(savedFull.size) + ".");
      return;
    }
    const saved = await saveVerifiedImage(verified.image, `${state.release.stem}.bin`, state.release.plainSize ?? undefined);
    $("fileInfo").textContent = t("SHA-256 BIN: ") + verified.info.plainSha256;
    status(t("BIN проверен и подготовлен к сохранению: ") + bytes(saved.size) + ". Нажмите ссылку ниже.");
  } catch (error) {
    if (downloading && error instanceof TypeError && error?.name !== "AbortError") {
      $("progress").classList.add("hidden");
      $("progress").value = 0;
      $("corsFallback").classList.remove("hidden");
      $("xotaFallbackLink").href = state.release.url;
      $("xotaFallbackLink").textContent = t("Скачать исходный файл с официального сервера XTEINK");
      $("xotaFileInput").accept = state.release.kind === "archive" ? ".bin,application/octet-stream" : ".xota,application/octet-stream";
      $("fallbackFileLabel").textContent = state.release.kind === "archive" ? t("Выбрать скачанный BIN:") : t("Выбрать скачанный файл XOTA:");
      status(state.release.kind === "archive" ? t("Браузер не смог прочитать BIN через CDN. Скачайте его напрямую и выберите ниже для локальной проверки.") : t("Браузер не смог прочитать ответ CDN (возможна блокировка CORS или перенаправления). Используйте резервный способ ниже: скачайте XOTA по прямой ссылке и выберите этот файл для локальной проверки."), "warn");
    } else {
      const message = error?.name === "AbortError" ? t("Операция отменена.") : (t(error?.message || "") || t("Не удалось загрузить и проверить прошивку."));
      status(message, error?.name === "AbortError" ? "warn" : "error");
    }
  } finally {
    if (stageHint) clearTimeout(stageHint);
    if (state.controller === controller) state.controller = null;
    setCancelable(false);
    setBusy(false);
  }
}

async function verifyLocalXota(file) {
  if (!state.release || state.busy || !file) return;
  setBusy(true);
  const controller = new AbortController();
  state.controller = controller;
  setCancelable(true);
  try {
    if (state.release.size && file.size !== state.release.size) throw new Error("Размер выбранного файла не совпадает с каталогом.");
    status(state.release.kind === "archive" ? t("Проверка выбранного BIN из официального архива…") : t("Проверка выбранного XOTA и локальная расшифровка…"));
    const packageBytes = new Uint8Array(await file.arrayBuffer());
    const verified = state.release.kind === "archive" ? await verifyArchivedImage(packageBytes, state.release, controller.signal) : await extractAndVerify(packageBytes, state.release, controller.signal);
    if (state.downloadMode === "full") {
      if (state.release.kind !== "archive") throw new Error("Полный flash-образ отсутствует для выбранной версии.");
      const fullHash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", packageBytes))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
      const savedFull = await saveVerifiedImage(packageBytes, `${state.release.stem}_FULL.bin`, state.release.size, "Сохранить полный flash-образ");
      $("fileInfo").textContent = t("SHA-256 полного образа: ") + fullHash;
      $("corsFallback").classList.add("hidden");
      status(t("Полный flash-образ проверен и подготовлен к сохранению: ") + bytes(savedFull.size) + ".");
      return;
    }
    const saved = await saveVerifiedImage(verified.image, `${state.release.stem}.bin`);
    $("fileInfo").textContent = t("BIN проверен. SHA-256: ") + verified.info.plainSha256;
    $("corsFallback").classList.add("hidden");
      status(t("BIN проверен и подготовлен к сохранению: ") + bytes(saved.size) + ". Нажмите ссылку ниже.");
  } catch (error) {
    const message = error?.name === "AbortError" ? t("Операция отменена.") : (t(error?.message || "") || t("Не удалось загрузить и проверить прошивку."));
    status(message, error?.name === "AbortError" ? "warn" : "error");
  } finally {
    state.controller = null;
    setCancelable(false);
    setBusy(false);
    $("xotaFileInput").value = "";
  }
}

$("xotaFileInput").addEventListener("change", (event) => verifyLocalXota(event.target.files?.[0]));
$("channelSelect").addEventListener("change", () => {
  if (state.busy) return;
  state.channelId = $("channelSelect").value;
  state.archived = [];
  try { localStorage.setItem("licorice-channel", state.channelId); } catch {}
  resetRelease();
  refreshVersionChoices(clientForSelection());
  updateDeviceTag();
  void checkRelease();
});
$("deviceSelect").addEventListener("change", () => {
  if (state.busy) return;
  state.deviceId = $("deviceSelect").value;
  state.archived = [];
  try { localStorage.setItem("licorice-device", state.deviceId); } catch {}
  resetRelease();
  refreshVersionChoices(clientForSelection());
  $("deviceName").textContent = DEVICES[state.deviceId].name;
  updateDeviceTag();
  $("targetChip").textContent = "ESP32-S3";
  void checkRelease();
});
$("versionSelect").addEventListener("change", selectRelease);
window.addEventListener("licorice-language-change", () => {
  $("versionSelect").setAttribute("aria-label", t("Версия прошивки"));
  $("downloadButton").textContent = t(state.downloadMode === "full" ? "Скачать полный flash-образ" : "Скачать проверенный BIN");
  $("imageSize").previousElementSibling.textContent = t(state.downloadMode === "full" ? "Размер полного образа" : "Размер BIN");
  $("modeInfo").textContent = t(state.downloadMode === "full" ? "Полные образы показаны для выбранного устройства и канала. Канал архивного образа определяется по данным API и имени файла." : "BIN приложения: получить файл app0 из OTA или официального архивного образа.");
  $("formatValue").textContent = t(state.downloadMode === "full" ? "Полный бинарный образ ESP32-S3" : "XOTA encrypted_v1 или официальный архив");
  const selected = $("versionSelect").value;
  const current = [...state.releasesByVersion.values()].find(item => state.downloadMode === "app" && item.version === state.latestVersion);
  refreshVersionChoices(clientForSelection(), current || null, selected);
  $("downloadOptions").setAttribute("aria-label", t("Варианты скачивания"));
  if (state.release) showRelease(state.release);
});
$("checkButton").addEventListener("click", checkRelease);
$("appTab").addEventListener("click", () => setDownloadMode("app"));
$("fullTab").addEventListener("click", () => setDownloadMode("full"));
$("cancelButton").addEventListener("click", () => { if (state.controller) { state.controller.abort(); status(t("Отмена запрошена…"), "warn"); } });
$("downloadOptions").setAttribute("aria-label", t("Варианты скачивания"));
$("downloadOptions").addEventListener("click", () => {
  const open = $("downloadMenu").classList.contains("hidden");
  $("downloadMenu").classList.toggle("hidden", !open);
  $("downloadOptions").setAttribute("aria-expanded", String(open));
  if (open) $("directXota").focus();
});
$("directXota").addEventListener("click", closeDownloadMenu);
document.addEventListener("click", event => { if (!$("downloadSplit").contains(event.target)) closeDownloadMenu(); });
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !$("downloadMenu").classList.contains("hidden")) {
    closeDownloadMenu(); $("downloadOptions").focus();
  }
});
$("downloadButton").addEventListener("click", downloadFirmware);
checkRelease();
