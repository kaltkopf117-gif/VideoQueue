# VideoQueue

Browser extension for downloading videos, specific segments, and audio from available sources (some sources may require valid authorization). Choose your preferred quality and add multiple links to a download queue.

[Русская версия](README.ru.md) · [English installation guide](app/INSTALL.en.txt) · [Инструкция на русском](app/Инструкция%20по%20установке%20VideoQueue.txt)

## Install on Windows 10 or 11

1. Select **Code → Download ZIP**, extract the archive and open the **app** folder.
2. Run **install.cmd** and wait for **SUCCESS**.
3. Open `chrome://extensions/` in Chrome. Enable **Developer mode** and click **Load unpacked**.
4. Select `%LOCALAPPDATA%\VideoQueueChrome\extension`. Keep that folder in place.

The extension interface is in Russian. The [English guide](app/INSTALL.en.txt) includes the Russian button labels, update steps and troubleshooting tips.

## Download a video

Open VideoQueue and choose **Открыть очередь** (Open queue). Paste one link per line, choose a destination and select **Добавить в очередь** (Add to queue). Downloads run one at a time. Choose MP4 with or without sound, or save audio as MP3 or AAC. Clip selection is available for supported sources.

For embedded videos, open the extension on the page where the video plays. The optional extended search requests access to all HTTPS sites to detect players hosted on other domains. You can turn it off in detection settings. Direct HTTPS links to recorded HLS and MPEG-DASH streams are also supported. Only save media you have permission to download. DRM-protected streams are unsupported.

## Project layout

| Path | Purpose |
| --- | --- |
| [app/extension](app/extension) | Chrome interface, service worker and media detection |
| [app/host.py](app/host.py) | Native Messaging host and download queue |
| [app/hls.py](app/hls.py), [app/dash.py](app/dash.py) | Playlist parsing and segment downloads |
| [app/platform_clip.py](app/platform_clip.py) | Clip selection and processing |
| [app/bootstrap.py](app/bootstrap.py), [app/setup_host.py](app/setup_host.py) | Dependency checks and Windows registration |
| [app/checks](app/checks) | Automated checks |

## Build and test

From a Git clone, run `python build_release.py` with Python 3.10 or later. The script packages the committed files under `app/`, inserts the extension version into both installation guides and verifies the ZIP. The source ZIP from GitHub can be installed directly after extraction, but building a release requires Git history.

Quick checks on Linux with Node.js and Python

```sh
cd app
node checks/detector.js
node checks/reconnect.js
PYTHONPATH=. python3 checks/dimensions.py
```

The full suite also uses FFmpeg, FFprobe, yt-dlp, Playwright and Chromium.

## Licensing

See [LICENSE](LICENSE) for the project license and [the truststore license](app/truststore-0.10.5.dist-info/licenses/LICENSE) for the bundled Python library.
