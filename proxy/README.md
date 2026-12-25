# Licorice CORS bridge

Ограниченный CORS bridge для официального XTEINK Global API, CDN пакетов XOTA и каталога полных пакетов XT-Cloud. GitHub Pages остаётся статическим сайтом: proxy нужно отдельно развернуть на инфраструктуре, которой вы управляете.

Отдельный почасовой сборщик release metadata сохраняет только версии, описание, размер, хеш и полученную от официального API ссылку. Он не запрашивает URL файлов прошивки и не сохраняет XOTA/BIN. Записи хранятся в `/var/lib/xteink-proxy/history.json`, максимум по 50 версий для каждой пары устройство/канал. Endpoint `GET /history/releases?device=x4pro&channel=licorice` отдаёт подходящий список Web Edition. В файле могут храниться query-параметры официальной ссылки; не публикуйте его в логах или исходном коде. Ссылка может перестать работать, если производитель удалит файл или истечёт срок её действия.

## Ограничения безопасности

- При запуске обязателен непустой `PAGE_ORIGINS` с точными HTTPS-origin. Без него процесс отказывается запускаться.
- Запросы без `Origin` и запросы с чужим origin блокируются до preflight и до обращения к upstream.
- Разрешены только `GET` и CORS preflight для GET.
- API разрешает только `/api/v1/check-update` и фиксированный набор параметров EN для X4 Pro / X4 Classic и обеих моделей каналов Licorice EN / XTOS.
- История разрешает только `/api/v2/public/firmware/full-packages/history` с `model_code=ESP32S3_X4_TL` или `ESP32S3_X4_CLA`, `lang=en` и `limit=50`.
- Сборщику разрешены только запросы `/api/v1/check-update` с четырьмя фиксированными сочетаниями модели и OTA-канала и timeline для тех же двух моделей, страниц 1–3 по 20 записей. Эти маршруты возвращают JSON-метаданные. Сборщик не запрашивает CDN и не загружает файлы.
- `GET /history/releases` принимает только `device=x4pro|x4classic` и `channel=licorice|xtos`, разрешённый Origin и чтение. Внешние клиенты не могут изменять архив.
- Файловый маршрут разрешает только `.xota` по путям с одной из четырёх моделей: `ESP32S3_X4_TL_Licorice`, `ESP32S3_X4_CLA_Licorice`, `ESP32S3_X4_TL_SSD1677` или `ESP32S3_X4_CLA_SSD1677`, с каналом `ota_type_0` или `ota_type_1`, на разрешённых CDN-хостах.
- Архивный BIN разрешён с `fw.cdn-xteink.com` и прежнего `overseas-cdn-file.xteink.com` только из `/admin_uploads/firmware/full/` с именем, содержащим модель X4 Pro/X4 Classic и `_full-`. Запросы с параметрами не допускаются.
- Подписанные query-параметры ссылки XOTA сохраняются при проксировании.
- Redirect разрешён максимум на три перехода и только по HTTPS в соответствующее семейство официальных хостов; для каждого типа источника повторно проверяются host и путь.
- Удалены все входящие пользовательские cookies и авторизационные заголовки: upstream-запрос формируется мостом заново.
- Лимит частоты — 60 запросов в минуту на IP. Для XOTA и BIN проверяется заявленный и фактический размер потока (не более `0x7e0000 + 202` байт).
- CORS-ответы используют точный разрешённый Origin, а не wildcard. Сетевые ошибки моста также возвращаются с тем же Origin.
- Мост реализован на встроенных `node:http` и `node:https`; сторонний `cors-proxy` удалён, чтобы исключить его ранние OPTIONS-ответы и wildcard-заголовки в обработчиках ошибок.
- Не разворачивайте этот сервис как универсальный публичный CORS-прокси.

## Развёртывание

Требуется Node.js 24 или новее.

```sh
cd proxy
PAGE_ORIGINS=https://evoll.github.io PORT=8787 npm start
```

Запуск тестов:

```sh
npm test
```

В production используйте HTTPS reverse proxy и укажите точный origin GitHub Pages, включая только origin без пути. Например, `https://evoll.github.io`, а не полный URL проекта. Для собственного домена добавьте его отдельным элементом через запятую.

Перед загрузкой `web/firmware.js` задайте endpoint bridge до подключения модуля:

```html
<script>globalThis.LICORICE_PROXY_BASE_URL = "https://your-proxy.example";</script>
<script type="module" src="./app.js"></script>
```

Клиент использует адреса в формате `/https://<official-host>/<path>?<signed-query>`. Подписанные параметры не теряются при формировании upstream URL.

Без `LICORICE_PROXY_BASE_URL` приложение обращается напрямую к XTEINK и сохраняет резервный сценарий: открыть прямую ссылку XOTA, скачать контейнер, выбрать его через локальный file input и расшифровать/проверить в браузере.

## Приватность

Через bridge проходят IP-адрес клиента, origin страницы, адрес запроса, подписанные параметры URL и байты XOTA. Контейнер передаётся потоком и намеренно не записывается на диск приложением. Владелец хостинга должен опубликовать уведомление об обработке данных и настроить access logs с учётом приватности.

Коллектор запрашивает только JSON check-update и release notes, затем записывает ссылки и метаданные в ограниченный по правам файл на VPS. Он не загружает XOTA/BIN. Web Edition получает JSON истории через bridge; обычное скачивание по выбору пользователя остаётся отдельным запросом и передаётся потоком без сохранения bridge на диск.

## Диагностика

- `403 Origin not allowed`: проверьте точное значение `PAGE_ORIGINS` и заголовок `Origin` браузера.
- `404 Target is not an allowed...`: проверьте модель, CDN host, сегмент `ota_type_0` или `ota_type_1` и расширение `.xota`.
- `413 Firmware package exceeds size limit`: заявленный или фактический размер превышает установленный максимум.
- `502 Upstream request failed`: проверьте доступность официального API/CDN с VPS и журналы службы.
- Ошибка сети/CORS в браузере: проверьте HTTPS, DNS, сертификат reverse proxy и доступность upstream CDN.


## VPS: Ubuntu / Debian, systemd и Nginx

Пример для выделенного HTTPS virtual host. Замените proxy.example.org своим доменом. При существующем SNI stream на порту 443 используйте отдельный внутренний TLS listener вместо второго listener на 443.

1. Установите Node.js 24+ из доверенного источника, nginx и certbot. Проверьте `node --version` и `command -v node`.
2. Создайте DNS A/AAAA для домена, проверьте доступность портов 80/443 и получите сертификат Let's Encrypt (например, certbot --nginx -d proxy.example.org после настройки HTTP virtual host).
3. Из корня клонированного репозитория выполните:

```sh
sudo useradd --system --no-create-home --shell /usr/sbin/nologin xteink-proxy
sudo install -d -m 755 /opt/xteink-proxy
sudo cp proxy/*.js proxy/package.json proxy/.env.example /opt/xteink-proxy/
cd /opt/xteink-proxy
sudo cp .env.example .env
sudo chmod 640 .env
sudo chown root:xteink-proxy .env
sudoedit .env
```

Укажите HOST=127.0.0.1, PORT=8787 и PAGE_ORIGINS с разрешёнными origin. Не открывайте порт 8787 наружу. Запустите npm test перед вводом в эксплуатацию.

Создайте /etc/systemd/system/xteink-proxy.service (путь ExecStart уточните по command -v node):

```ini
[Unit]
Description=Xteink restricted CORS bridge
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=xteink-proxy
Group=xteink-proxy
WorkingDirectory=/opt/xteink-proxy
EnvironmentFile=/opt/xteink-proxy/.env
Environment=HISTORY_FILE=/var/lib/xteink-proxy/history.json
ExecStart=/usr/bin/node /opt/xteink-proxy/server.js
Restart=on-failure
RestartSec=3
StateDirectory=xteink-proxy
StateDirectoryMode=0750
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now xteink-proxy
sudo systemctl status xteink-proxy --no-pager
sudo journalctl -u xteink-proxy -n 50 --no-pager
```

Установите и включите почасовой сборщик. Сначала выполните один сбор вручную и проверьте его журнал:

```sh
sudo cp proxy/xteink-history-collector.service proxy/xteink-history-collector.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start xteink-history-collector.service
sudo systemctl status xteink-history-collector.service --no-pager
sudo journalctl -u xteink-history-collector.service -n 30 --no-pager
sudo systemctl enable --now xteink-history-collector.timer
sudo systemctl list-timers xteink-history-collector.timer --no-pager
```

Первый запуск запишет только версии, которые официальный API отдаёт в этот момент. Дальше сборщик добавляет обнаруженные обновления и удаляет из каждого потока записи старше последних 50. Ссылки не являются копиями файлов: если XTEINK удалит или заменит файл, восстановить его по этой истории нельзя.

В HTTPS server block Nginx с действующим сертификатом добавьте:

```nginx
location / {
    proxy_pass http://127.0.0.1:8787;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Origin $http_origin;
    proxy_set_header Connection "";
    proxy_buffering off;
    proxy_read_timeout 60s;
    access_log off;
}
```

Не добавляйте rewrite и URI к proxy_pass: исходный путь /https://... и query должны сохраняться. Не добавляйте wildcard CORS в Nginx. Выполните sudo nginx -t && sudo systemctl reload nginx.

Проверка (замените домен и origin):

```sh
curl -i -H 'Origin: https://evoll.github.io' 'https://proxy.example.org/https://api-prod.xteink.cc/api/v1/check-update?device_type=ESP32S3_X4_TL_Licorice&current_version=V0.0.0&device_id=&ota_type=1&lng=en'
curl -i -H 'Origin: https://evoll.github.io' 'https://proxy.example.org/https://api-prod.xteink.cc/api/v2/public/firmware/full-packages/history?model_code=ESP32S3_X4_TL&lang=en&limit=50'
curl -i -H 'Origin: https://evoll.github.io' 'https://proxy.example.org/https://api-prod.xteink.cc/api/v2/public/firmware/full-packages/history?model_code=ESP32S3_X4_CLA&lang=en&limit=50'
curl -i -H 'Origin: https://invalid.example' 'https://proxy.example.org/'
```

Первые три запроса должны вернуть ответ API с точным `Access-Control-Allow-Origin`, последний — 403. Повторите check-update для всех четырёх моделей из списка выше с соответствующим ota_type. Архивные ответы должны содержать поля `success: true` и `data.items`; скачайте BIN через браузер и проверьте его структуру и SHA-256.

### Эксплуатация

Origin не является аутентификацией: небраузерный клиент может подставить его. За Nginx встроенный лимит по socket.remoteAddress является общим для локального reverse proxy; для индивидуальных лимитов используйте Nginx limit_req с ключом $binary_remote_addr в http context. Не доверяйте произвольному X-Forwarded-For. Отключите или минимизируйте журналы URL на всех промежуточных прокси. При обновлении сохраните .env, проверьте npm test, замените код, перезапустите службу и повторите smoke test. Не публикуйте .env.

Docker: соберите docker build -t xteink-proxy proxy и запустите docker run --restart unless-stopped --env-file /path/to/.env -e HOST=0.0.0.0 -p 127.0.0.1:8787:8787 xteink-proxy. HTTPS настраивается отдельно.

Адрес bridge необходим браузеру и виден в клиентском коде и сетевых запросах. Удаление его из уведомления о приватности не делает endpoint секретным.

## Обновление установленного Xteink CDN Bridge

Для установки с каталогом /opt/xteink-cdn-bridge и службами xteink-cdn-bridge и xteink-history-collector скопируйте из каталога proxy репозитория файлы server.js, history.js и collect-history.js в /opt/xteink-cdn-bridge. Сохраните существующий .env и файл истории в /var/lib/xteink-proxy. Убедитесь, что пользователь и группа xteink-cdn-bridge имеют доступ на запись к файлу истории и его каталогу.

После копирования выполните команды ниже. Сборщик запускается таймером как одноразовая служба.

\`\`\`bash
 sudo systemctl restart xteink-cdn-bridge
 sudo systemctl start xteink-history-collector.service
 sudo systemctl enable --now xteink-history-collector.timer
 sudo systemctl status xteink-cdn-bridge --no-pager
 sudo journalctl -u xteink-history-collector.service -n 30 --no-pager
\`\`\`

В .env укажите PAGE_ORIGINS=https://evoll.github.io. Для проверки истории используйте разрешённый Origin и маршрут /history/releases?device=x4pro&channel=licorice. Разрешены только официальные CDN, включая fw.cdn-xteink.com. Сборщик не скачивает прошивки.

Шаблон службы моста находится в `proxy/xteink-cdn-bridge.service`. Для новой установки создайте системного пользователя и группу `xteink-cdn-bridge`, каталог `/opt/xteink-cdn-bridge` и скопируйте туда файлы моста и `.env.example` как `.env`. Установите оба unit-файла и таймер из `proxy` в `/etc/systemd/system`, затем выполните `systemctl daemon-reload`. Служба сборщика создаёт каталог состояния `/var/lib/xteink-proxy` через StateDirectory. Проверьте конфликты порта 8787 командой `ss -ltnp 'sport = :8787'` перед запуском. Для существующей установки проверьте настройки службы через `systemctl cat xteink-cdn-bridge` и `systemctl cat xteink-history-collector` перед заменой unit-файлов.
