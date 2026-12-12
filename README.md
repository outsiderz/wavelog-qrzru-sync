# Wavelog QRZ.RU Sync

[![CI](https://github.com/outsiderz/wavelog-qrzru-sync/actions/workflows/ci.yml/badge.svg)](https://github.com/outsiderz/wavelog-qrzru-sync/actions/workflows/ci.yml)
[![Boosty](https://img.shields.io/badge/Boosty-Поддержать-orange)](https://boosty.to/alex_khmelenko/donate)
[![DonationAlerts](https://img.shields.io/badge/DonationAlerts-Поддержать-yellow)](https://www.donationalerts.com/r/outsiderz)

Интеграция аппаратного журнала Wavelog с российским сервисом QRZ.RU Logbook. Не путать с QRZ.com.

> **Статус: в разработке.** Сейчас доступна подготовка ADIF для ручного импорта. Автоматическая отправка в QRZ.RU и получение подтверждений ещё не реализованы.

## Поддержка проекта

Если проект полезен вам, поддержать его развитие можно через [Boosty](https://boosty.to/alex_khmelenko) или [DonationAlerts](https://www.donationalerts.com/r/outsiderz).

## Возможности

- [x] Клиент чтения Wavelog API (требуется проверка на реальной установке).
- [x] Подготовка ADIF пакетами до 100 QSO и 4 МБ.
- [x] Исключение приватных комментариев и посторонних QSL-флагов из экспорта.
- [x] Docker Compose и модульные тесты.
- [x] Базовый транспорт QRZ.RU (только чтение, экспериментальный; формат запросов ещё не проверен).
- [x] Стабильные UUID для защиты от повторной загрузки, обработка HTTP 429.
- [ ] Проверка полной [спецификации Logbook API](https://next.qrz.ru/help/api/logbook-spec) и реализация отправки.
- [x] Модуль SQLite для учёта отправок (ещё не подключён к циклу синхронизации).
- [ ] Автоматическая синхронизация по расписанию.
- [ ] Получение подтверждений QSO и поддержка нескольких профилей QTH.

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

Файлы ADIF появятся в отдельном каталоге `out/snapshot-*` при успешном экспорте. Их можно загрузить вручную через личный кабинет QRZ.RU. Программа пока ничего не отправляет в QRZ.RU автоматически. Совместимость с реальным сервером Wavelog и полный цикл импорта требуют проверки.

Не публикуйте файл `.env`, API-ключи и экспортированные журналы.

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
