# VideoQueue

[English README](README.md) · [English installation guide](app/INSTALL.en.txt)

Расширение для Google Chrome под Windows 10 и 11. Сохраняет видео и аудио, находит потоки HLS и MPEG-DASH и обрабатывает задания по одному.

## Установка

1. Скачайте исходники через **Code → Download ZIP** и распакуйте архив.
2. Откройте папку **app** и запустите **install.cmd**. Дождитесь сообщения **SUCCESS**.
3. Откройте `chrome://extensions/`, включите режим разработчика и нажмите **Загрузить распакованное расширение**.
4. Выберите `%LOCALAPPDATA%\VideoQueueChrome\extension`. Оставьте эту папку на месте.

[Пошаговая инструкция по установке и обновлению](app/Инструкция%20по%20установке%20VideoQueue.txt) · [Подробное руководство](app/README.txt)

## Использование

Вставьте в очередь одну или несколько ссылок, каждую с новой строки. Выберите качество, дорожку и папку назначения. Можно сохранить MP4 со звуком или без него, MP3 или AAC. Для поддерживаемых источников доступен выбор фрагмента.

Для поиска встроенного видео откройте расширение на странице ролика. Расширенный поиск запрашивает доступ ко всем HTTPS-сайтам. Включайте его при необходимости. Используйте материалы, которые вам разрешено сохранять. Защищённые DRM-потоки не поддерживаются.

## Устройство проекта

| Путь | Назначение |
| --- | --- |
| [app/extension](app/extension) | Интерфейс, очередь и обнаружение видео в браузере |
| [app/host.py](app/host.py) | Связь с браузером через Native Messaging и обработка заданий |
| [app/hls.py](app/hls.py), [app/dash.py](app/dash.py) | Плейлисты и загрузка сегментов |
| [app/platform_clip.py](app/platform_clip.py) | Работа с фрагментами |
| [app/bootstrap.py](app/bootstrap.py), [app/setup_host.py](app/setup_host.py) | Установка зависимостей и регистрация в Windows |
| [app/checks](app/checks) | Автоматические проверки |
| [app/truststore](app/truststore) | Проверка TLS через системное хранилище сертификатов · [лицензия](app/truststore-0.10.5.dist-info/licenses/LICENSE) |

## Сборка и проверка

Для сборки нужен Git-репозиторий и Python 3.10 или новее. В корне проекта выполните `python build_release.py`. Скрипт упакует папку app из последнего коммита и проверит наличие русской и английской инструкций. В Windows можно использовать `py -3 build_release.py`.

Быстрая проверка с Node.js и Python из каталога app в Linux

```sh
node checks/detector.js
node checks/reconnect.js
PYTHONPATH=. python3 checks/dimensions.py
```

Для остальных проверок используются FFmpeg, FFprobe, yt-dlp, Playwright и Chromium. [Заметки о тестировании](app/TESTS.txt).
