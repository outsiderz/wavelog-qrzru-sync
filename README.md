# Wavelog QRZ.RU Sync

[![CI](https://github.com/outsiderz/wavelog-qrzru-sync/actions/workflows/ci.yml/badge.svg)](https://github.com/outsiderz/wavelog-qrzru-sync/actions/workflows/ci.yml)
[![Boosty](https://img.shields.io/badge/Boosty-Поддержать-orange)](https://boosty.to/alex_khmelenko/donate)
[![DonationAlerts](https://img.shields.io/badge/DonationAlerts-Поддержать-yellow)](https://www.donationalerts.com/r/outsiderz)

Интеграция аппаратного журнала Wavelog с российским сервисом QRZ.RU Logbook. Не путать с QRZ.com.

> **Статус: в разработке.** 12.12.2026 выполнена проверка чтения обоих API и отправки одного реального QSO: insert → fetch → повтор с тем же CLIENTID → duplicate. Проверены SQLite и кеш статуса N. Массовая отправка и реальные переходы подтверждений пока не проверены. [Результаты и ограничения](docs/integration-validation.md).

## Поддержка проекта

Если проект полезен вам, поддержать его развитие можно через [Boosty](https://boosty.to/alex_khmelenko) или [DonationAlerts](https://www.donationalerts.com/r/outsiderz).

## Возможности

- [x] Клиент чтения Wavelog API (проверен экспорт одного реального QSO).
- [x] Подготовка ADIF пакетами до 100 QSO и 4 МБ.
- [x] Исключение приватных комментариев и посторонних QSL-флагов из экспорта.
- [x] Docker Compose и модульные тесты.
- [x] Транспорт QRZ.RU по официальной спецификации.
- [x] Стабильные UUID для защиты от повторной загрузки, обработка HTTP 429.
- [x] Отправка insert по [спецификации Logbook API](https://next.qrz.ru/help/api/logbook-spec).
- [x] SQLite для учёта отправок и повторов.
- [x] Автоматическая синхронизация по расписанию (15 минут по умолчанию).
- [x] Экспериментальный кеш подтверждений с modsince и пагинацией.
- [x] Фактическая схема непустого JSON fetch и кеш статуса N.
- [ ] Проверка удалённых записей, реальных переходов N/C и нескольких профилей QTH.

Wavelog остаётся основным источником данных. Удаление QSO в удалённом журнале не предусмотрено. Подтверждения QRZ.RU не должны подменять подтверждения QRZ.com или LoTW.

## Пробный запуск

Требуется Docker с Compose. На Linux:

```bash
git clone https://github.com/outsiderz/wavelog-qrzru-sync.git
cd wavelog-qrzru-sync
cp .env.example .env
chmod 600 .env
mkdir -p out
sudo chown 10001:10001 out
```

Заполните файл `.env`:

| Переменная | Назначение |
|---|---|
| WAVELOG_URL | Базовый URL Wavelog |
| WAVELOG_API_KEY | API-ключ с правами чтения |
| WAVELOG_STATION_ID | ID профиля станции |
| ALLOW_HTTP | По умолчанию 0; значение 1 допускает HTTP в доверенной локальной сети |
| OUTPUT_DIR | Каталог экспорта внутри контейнера, /out |

```bash
docker compose run --rm --build stage
```

Файлы ADIF появятся в отдельном каталоге `out/snapshot-*` при успешном экспорте. Их можно загрузить вручную через личный кабинет QRZ.RU. Команда stage ничего не отправляет в QRZ.RU. Экспорт и API insert проверены на одной реальной записи; это не подтверждает совместимость всех полей и режимов.

Не публикуйте файл `.env`, API-ключи и экспортированные журналы.

## Экспериментальная отправка

В .env укажите QRZRU_API_KEY и QRZRU_UPLOAD=1. Это разрешает отправку всех ещё не учтённых QSO выбранного профиля. Используйте один экземпляр программы; не удаляйте каталог out с SQLite.

```bash
docker compose run --rm --build --entrypoint 'python sync.py' stage
```

Запуск однократный, без удаления и изменения удалённых записей. Подтверждения QRZ.RU пока не записываются в Wavelog. При ошибке 429/503 соблюдайте указанный интервал перед повторным запуском.

## Автоматический режим

После успешной проверки однократного запуска:

```bash
docker compose --profile sync up -d --build sync
docker compose logs -f sync
```

SYNC_INTERVAL задаётся в секундах, по умолчанию 900. Запускайте только один экземпляр с одним ключом. Не запускайте однократную отправку одновременно с сервисом.

Подтверждения сохраняются отдельно в SQLite, включая переход C → N (проверен модульным тестом). Географические сведения заявлены корреспондентами, а не проверены QRZ.RU. Кеш пока не обрабатывает удалённые записи. Непустой JSON fetch проверен: метаданные приходят в ADIF-полях `APP_QRZRU_LOGID` и `APP_QRZRU_STATUS`, затем нормализуются для кеша. Wavelog не изменяется.

## Тестирование

```bash
python -m unittest -v
```

## Ссылки

- [Документация Wavelog API](https://docs.wavelog.org/developer/api/)
- [QRZ.RU](https://www.qrz.ru/)
- [Сообщить об ошибке или предложить улучшение](https://github.com/outsiderz/wavelog-qrzru-sync/issues)

## Поддержать разработчика

Автор проекта — Александр, R6LRO.

- [Boosty — страница автора](https://boosty.to/alex_khmelenko)
- [Boosty — разовая поддержка](https://boosty.to/alex_khmelenko/donate)
- [DonationAlerts](https://www.donationalerts.com/r/outsiderz)

73 de R6LRO!
