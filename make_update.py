# -*- coding: utf-8 -*-
"""Готує version.json для автооновлення Nimbo.

Запускайте після кожної нової збірки, перед комітом у GitHub:

    python make_update.py nimbo_ui.py dist/Nimbo.exe --notes "Новий Санта" "Автооновлення"

Скрипт читає BUILD з вихідного файла, рахує SHA-256 готового Nimbo.exe і пише version.json
поруч із ним. Потім закомітьте в гілку main обидва файли: Nimbo.exe та version.json.
Програма порівнює свій BUILD із цим файлом, завантажує Nimbo.exe і звіряє суму.
"""
import argparse
import hashlib
import json
import os
import re
import sys


def main():
    ap = argparse.ArgumentParser(description="Створити version.json для автооновлення Nimbo")
    ap.add_argument("source", help="вихідний файл із рядком BUILD = \"…\" (наприклад nimbo_ui.py)")
    ap.add_argument("exe", help="зібраний Nimbo.exe")
    ap.add_argument("--notes", nargs="*", default=[], help="короткі пункти «що нового»")
    ap.add_argument("--script", default="", help="якщо поруч лежить і .py для запуску з коду")
    args = ap.parse_args()

    with open(args.source, encoding="utf-8") as f:
        m = re.search(r'^BUILD\s*=\s*"([^"]+)"', f.read(), re.M)
    if not m:
        sys.exit("У вихідному файлі не знайдено BUILD = \"…\"")
    with open(args.exe, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        sys.exit("Це не .exe (немає заголовка MZ).")
    manifest = {
        "build": m.group(1),
        "file": os.path.basename(args.exe),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "notes": args.notes,
        "page": "https://github.com/mamchurkiril/Nimbo",
    }
    if args.script:
        manifest["script"] = args.script
    out = os.path.join(os.path.dirname(os.path.abspath(args.exe)), "version.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"Збірка {manifest['build']}, {manifest['size'] / 1048576:.1f} МБ → {out}")
    print("Тепер закомітьте Nimbo.exe і version.json у гілку main.")


if __name__ == "__main__":
    main()
