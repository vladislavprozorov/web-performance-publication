# Архитектура и скорость веб-страниц

Практическая работа № 1. Вариант T2 посвящён конвейеру публикации научных результатов. Вариант P3 показывает автоматическую сборку сайта из замеров LCP стенда ПР № 4.

[Открыть сайт](https://vladislavprozorov.github.io/web-performance-publication/) · [Сборки GitHub Actions](https://github.com/vladislavprozorov/web-performance-publication/actions)

## Локальная сборка

Нужны Python 3.12.3, Make и Git. На GitHub Actions версия Python берётся из файла `.python-version`.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --requirement requirements.lock
make build
make serve
```

Сайт откроется по адресу [http://127.0.0.1:8000/](http://127.0.0.1:8000/). `make build` сверяет контрольную сумму данных, формирует CSV, таблицу и график, запускает `mkdocs build --strict` и проверяет локальные ресурсы. Кэш результатов хранится в `.cache/results`. При попадании в кэш метаданные публикации всё равно формируются заново для текущего коммита и времени сборки.

## Обновление результатов

`data/lcp.jsonl` содержит только номер блока, профиль, стратегию и LCP. `data/manifest.json` фиксирует версию набора, число наблюдений, SHA-256 и происхождение в ПР № 4. Для выгрузки новой версии из локальных сырых данных:

```bash
python scripts/export_pr4.py /путь/к/кампании --version v1.1 --blocks 20
make build
```

Изменения двух файлов в `data/` публикуются после push в `main`. Другие ветки проходят проверку сборки. Артефакт HTML передаётся отдельному заданию публикации. Публичный JSON метаданных находится в `assets/version.json`.

## Yandex Object Storage

Отдельный workflow `yandex.yml` предназначен для бакета с включённым хостингом. В окружении `yandex-storage` задаются переменные `YC_BUCKET`, `YC_SITE_URL` и секреты `YC_ACCESS_KEY_ID`, `YC_SECRET_ACCESS_KEY`. Для бакета укажите `index.html` как главную страницу и `404.html` как страницу ошибок. После запуска workflow проверяет заголовок опубликованной страницы и коммит в JSON по HTTP. [Настройка хостинга](https://yandex.cloud/ru/docs/storage/operations/hosting/setup)

## Лицензии

Код проекта распространяется по [MIT](LICENSE). Тексты страниц и графики распространяются по [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Для опубликованных замеров указан исходный эксперимент и контрольные суммы в метаданных.
