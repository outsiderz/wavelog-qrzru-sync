# QRZ.RU Logbook API

[Спецификация от 11.12.2026](https://next.qrz.ru/help/api/logbook-spec).

Реализован HTTPS POST с form-urlencoded, apikey и agent. insert принимает adif, до 100 QSO и 4 МБ тела; ответ по каждой записи (index, status, logid либо error). inserted и duplicate считаются доставкой; rejected — нет. SQLite хранит состояние, повтор после сбоя использует тот же APP_QRZRU_CLIENTID. replace, update и delete не используются. Ключи не журналируются. HTTP 429/503 требуют соблюдения Retry-After.

fetch: modsince (UTC YYYY-MM-DD HH:MM:SS), limit до 500, after_logid, format adif/json, include_deleted=1. Подтверждения и их отзыв ещё не интегрированы. Статус C означает совпадение записей проверенных позывных, а не проверку географии/RDA.

Текущая версия — однократная отправка с явным разрешением. Не запускайте несколько экземпляров одновременно. При изменении ключевых полей QSO и смене ключа возможна новая идентификация; автоматическое исправление удалённых записей не предусмотрено. Требуется проверка на реальных сервисах.
