# Контекст Ritual CRM

## Что представляет собой проект

Ritual CRM («Кабинет службы») ведёт обращения, клиентов, сделки, заказы, логистику, каталог и расчёты ритуальной службы. Описание ролей и рабочих сценариев находится в [README](../README.md). Права проверяются на сервере. У сотрудников может быть несколько ролей.

| Часть | Где искать |
| --- | --- |
| API и настройки Django | [backend/config/](../backend/config/), [backend/crm/](../backend/crm/) |
| Основные правила доступа и бизнес-операции | [access.py](../backend/crm/access.py), [services.py](../backend/crm/services.py), [views.py](../backend/crm/views.py) |
| Модели, миграции и тесты | [models.py](../backend/crm/models.py), [migrations/](../backend/crm/migrations/), [tests.py](../backend/crm/tests.py) |
| React, TypeScript, Vite и Tailwind | [frontend/src/](../frontend/src/), [frontend/package.json](../frontend/package.json) |
| Каталог | [Справочники backend](../backend/crm/data/), [изображения frontend](../frontend/public/catalog/) |
| Развёртывание | [deploy/](../deploy/), [workflow](../.github/workflows/deploy.yml) |

Для локальной разработки используйте Python 3.12, PostgreSQL и Node.js 24, как в GitHub Actions. Инструкция запуска есть в [README](../README.md#локальный-запуск). Демонстрационные аккаунты и данные предназначены для локальной разработки.

## Рабочее окружение

- Репозиторий — `esentuki-ship-it/spbritualgor` на GitHub. Основная ветка — `main`.
- Рабочий кабинет — [https://crm.spbritualgor.ru](https://crm.spbritualgor.ru). Публичная проверка API — [/api/health/](https://crm.spbritualgor.ru/api/health/).
- Nginx принимает HTTPS и проксирует запросы в Django/Gunicorn. Служба systemd называется `ritual-crm-actions.service`. GitHub Actions отправляет релиз в `/opt/ritual-crm-actions`. Настройки и пользовательские файлы хранятся отдельно от релизов.
- Раздел README «Распаковка на сервере» описывает отдельный способ установки. Для текущей рабочей ВМ используется раздел [«Деплой из GitHub Actions»](../README.md#деплой-из-github-actions).
- Последний запущенный релиз и результаты проверок смотрите в [GitHub Actions](https://github.com/esentuki-ship-it/spbritualgor/actions/workflows/deploy.yml). Актуальный SHA на сервере может отличаться от головы `main`.

## Вход с телефона

Кабинет отправляет логин и пароль только в теле POST после действия пользователя. Запрос входа не попадает в очередь офлайн-операций. Для `/api/auth/login/?token_only=1` сервер возвращает только токен, без параметра сохраняется ответ с профилем. Сервер запрещает кешировать оба ответа. Кабинет загружает профиль через `/api/me/`, затем запрашивает справочники через `/api/meta/`.

Код стартового отчёта входит в начальную сборку. При входе директора на главную сначала загружаются данные `/api/dashboard/`, затем счётчики и уведомления. Если отчёт не ответил за 15 секунд, его можно запросить повторно без повторной отправки пароля.

Страница [пошаговой проверки](https://crm.spbritualgor.ru/connection.html?step) запрашивает файлы и проверяет обмен с `/api/health/`. Она не проверяет пароль, создание сеанса и загрузку отчёта.

## Где искать продолжение работы

Согласованные требования и обсуждения хранятся в GitHub Issues и PR, реализованное поведение — в коде и тестах, результат развёртывания — в GitHub Actions. Сессии чата могут иметь разную историю. Чтобы коллега или другая модель продолжили работу, оставляйте в Issue или PR ссылки на ветку, коммит, проверки и следующий шаг.
