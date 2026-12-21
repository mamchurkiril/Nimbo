# Nimbo — сайт із завантаженням

Статична сторінка для GitHub Pages: `docs/index.html`, файл для завантаження — `docs/download/Nimbo.exe`.

## Публікація
1. Створіть репозиторій на GitHub і завантажте вміст цієї папки (не саму папку).
2. Settings → Pages → Deploy from a branch → гілка `main`, папка `/docs` → Save.
3. Через 1–2 хвилини сайт буде за адресою `https://<логін>.github.io/<репозиторій>/`.

## Нова версія програми
Замініть `docs/download/Nimbo.exe`, потім виконайте `python3 build.py` — він перерахує SHA-256 і розмір на сторінці.
