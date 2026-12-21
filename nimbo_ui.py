# -*- coding: utf-8 -*-
"""
Nimbo — погода на робочому столі Windows.
Сніг, дощ, листя, пелюстки, іскри, північне сяйво; сніг і гра; гірлянди й ялинка;
затишні зимові шпалери. Панель — як у Nimbo.

Запуск: подвійний клік по файлу (потрібен Python 3 з python.org).
Закрити: «Вийти» в налаштуваннях або Esc.
"""
import tkinter as tk
import tkinter.font as tkfont
import gc
import datetime
import random
import math
import os
import struct
import sys
import ctypes
import re
import json
import threading
import queue
import time
import operator
import itertools
import functools
import importlib

KEY = "#010203"          # колір, який стане прозорим
BIN = 6                  # ширина «стовпчика» кучугури, px
COLORS = ["#ffffff", "#f4faff", "#e3f2ff", "#d0e8ff"]
SNOW_EDGE = "#c9d6e6"

def frame_wait_ms(remaining_ms, spent_ms, economy):
    """Не надолужувати важкий кадр майже без паузи: дати ЦП перепочинок.
    Це не ліміт загального ЦП: лише бюджет головного циклу Nimbo.
    """
    rest = spent_ms * 0.35 if economy else 5
    return max(5, math.ceil(remaining_ms), math.ceil(rest))


# ---------- слабкі пристрої: Nimbo сам знижує частоту кадрів ----------
# (ширина кроку, пауза між кадрами в мс): 30 → ~22 → ~15 кадрів/с; швидкість падіння та сама.
LOAD_LEVELS = ((1.0, 30), (1.5, 45), (2.2, 66))
LOAD_HIGH = 0.28         # Nimbo забирає понад 28 % одного ядра — полегшуємо
LOAD_LOW = 0.18          # очікуване навантаження після повернення має бути нижче за це
LOAD_WINDOW = 2.0        # секунд на один замір


def load_level_step(level, share):
    """+1 — полегшити, -1 — можна повернути плавність, 0 — лишити як є.
    share — частка одного ядра ЦП, яку процес витратив за останній замір."""
    if share > LOAD_HIGH:
        return 1 if level < len(LOAD_LEVELS) - 1 else 0
    if level and share * LOAD_LEVELS[level][1] / LOAD_LEVELS[level - 1][1] < LOAD_LOW:
        return -1
    return 0


# ---------- теми: що саме падає ----------
THEME = {
    "snow":     dict(colors=COLORS, pile="#ffffff", edge=SNOW_EDGE, shape=None),
    "sakura":   dict(colors=["#ffc2d4", "#ffb3c8", "#ffd6e3", "#ff9fbd", "#fff0f5"],
                     pile="#ffd6e3", edge="#f0a0bb", shape="petal"),
    "autumn":   dict(colors=["#e85d04", "#f48c06", "#d00000", "#faa307", "#9d4e1a"],
                     pile="#e8890c", edge="#a85a00", shape="leaf"),
    "rain":     dict(colors=["#9ecbff", "#7fb6f0", "#b8dcff"],
                     pile=None, edge=SNOW_EDGE, shape="line"),
    "embers":   dict(colors=["#ff6b1a", "#ff9f1c", "#ffd23f", "#ff3d00", "#ffb347"],
                     pile=None, edge="#ff6b1a", shape="ember"),
}
SHAPES = {
    # пелюстка сакури: виїмка на кінчику та вузька основа
    "petal": [(0, -0.6), (0.38, -1), (0.8, -0.55), (0.68, 0.3), (0.12, 1.05), (0.12, 1.05),
              (-0.12, 1.05), (-0.68, 0.3), (-0.8, -0.55), (-0.38, -1)],
    # кленовий листок (подвійні точки = гострі зубці) з черешком
    "leaf":  [(0, -1.3), (0, -1.3), (0.28, -0.55), (0.95, -0.75), (0.95, -0.75), (0.68, -0.05),
              (1.1, 0.2), (1.1, 0.2), (0.4, 0.55), (0.08, 0.6), (0.08, 1.35), (-0.08, 1.35),
              (-0.08, 0.6), (-0.4, 0.55), (-1.1, 0.2), (-1.1, 0.2), (-0.68, -0.05),
              (-0.95, -0.75), (-0.95, -0.75), (-0.28, -0.55), (0, -1.3)],
    "ember": [(0, -1.5), (0.35, -0.35), (0.65, 0), (0.35, 0.45), (0, 0.9), (-0.35, 0.45),
              (-0.65, 0), (-0.35, -0.35)],
}
SMOOTH = {"petal": True, "leaf": True, "ember": False}

TOOLS = [("roll", "Куля — затиснути й котити"), ("gift", "Подарунок")]
CURSORS = {"roll": "circle", "gift": "plus"}
BALL_MAX_SNOW = 1600
PLOW_TAG = "plow"
FOX_TAG = "fox"
FOX_S = 1.15            # розмір лисиці
FOX_SPEED = 10.0         # px за кадр
FOX_SLEEP_AFTER = 25.0    # секунд без руху курсора, і лисиця засинає
IDLE_FROST_AFTER = 180.0   # секунд без вводу, і екран вкривається інієм
IDLE_FROST_GROW = 70.0     # за скільки секунд іній наростає повністю
IDLE_FROST_MELT = 2.0      # за скільки секунд іній тане після руху чи звуку
IDLE_ECO_AFTER = 90.0     # секунд без руху курсора: у режимі «Економія» кадри рідшають
PLOW_SPEED = 5.0         # px за кадр
PLOW_PAUSE = 420         # кадрів (~13 с) між заїздами машини
THROW_SPEED = 1500       # px/с: швидше — куля летить і розбивається об екран
SPLAT_LIFE = 170         # кадрів (~5 с) живе тріщина зі снігом
HATS = ["top", "santa", "beanie", "none"]
SCARVES = {"red": "#d62828", "blue": "#2a6fdb", "green": "#2a9d4f", "yellow": "#ffbe0b"}
EXTRAS = ["none", "broom", "glasses"]
PILE_DEPTH = 22         # висота кучугур
PILE_RATE = 4.0         # у стільки разів швидше сніг лягає на панель і вікна
BALL_MIN_SNOW = 15       # менші кулі зникають
# елфи ставлять ялинку на панелі завдань
ELF_TAG = "elf"
TREE_TAG = "elf_tree"
ELF_FIRST_DELAY = 240    # кадрів (~7 с) до першої ялинки
ELF_PAUSE = 1500         # кадрів (~45 с) між ялинками
ELF_GROW = 150           # кадрів, поки елфи ростять ялинку
ELF_STAY = 1500          # кадрів, поки ялинка стоїть
ELF_SPEED = 3.0          # px за кадр, з якою біжать елфи
ELF_MARGIN = 140
MAX_CHUNKS = 250

# ---------- гірлянди ----------
LIGHT_STYLES = {
    "classic": ("Класичні кольорові", ["#ff453a", "#30d158", "#ffd60a", "#0a84ff", "#ff9f0a"]),
    "warm":    ("Тепле біле",         ["#ffe2b0", "#ffd18a", "#fff0d2"]),
    "redgold": ("Червоно-золоті",     ["#e5383b", "#ffc247"]),
    "icy":     ("Крижано-блакитні",   ["#cdeeff", "#8fd3ff", "#e9f8ff"]),
    "pink":    ("Рожеві",             ["#ff8fb8", "#ffb3d1", "#ff5c9d"]),
}
GIFT_COLORS = [("#d62828", "#ffd166"), ("#2a9d8f", "#ffffff"), ("#4361ee", "#ffe066"),
               ("#ff7aa2", "#ffffff"), ("#ffb703", "#d62828")]
CONFETTI_COLORS = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93"]
SURPRISES = [
    "Усередині — тепле какао ☕ Смачного!",
    "Усередині — вʼязані шкарпетки.",
    "Усередині — печиво з корицею.",
    "Усередині — маленька зірка ✨ Загадайте бажання!",
    "Усередині — запрошення на санчата.",
]

# Щоб сніг покривав увесь екран при масштабуванні 125%/150%
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ---------- Windows: де лежать вікна і панель завдань ----------
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                "Windows.UI.Core.CoreWindow"}

if sys.platform == "win32":
    from ctypes import wintypes
    _user32 = ctypes.windll.user32
    try:
        _dwm = ctypes.windll.dwmapi
    except Exception:
        _dwm = None
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def work_area():
        r = wintypes.RECT()
        if _user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
            return r.left, r.top, r.right, r.bottom
        return None

    def _rect(hwnd):
        r = wintypes.RECT()
        if _dwm is not None:
            if _dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
                return r.left, r.top, r.right, r.bottom
        _user32.GetWindowRect(hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def list_windows(skip_hwnds):
        """Видимі вікна зверху вниз (як вони лежать одне на одному)."""
        out = []
        buf = ctypes.create_unicode_buffer(256)

        def cb(hwnd, _):
            try:
                if hwnd in skip_hwnds or not _user32.IsWindowVisible(hwnd) \
                        or _user32.IsIconic(hwnd):
                    return True
                if _user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
                    return True
                if _user32.GetWindowTextLengthW(hwnd) == 0:
                    return True
                _user32.GetClassNameW(hwnd, buf, 256)
                if buf.value in SKIP_CLASSES:
                    return True
                if _dwm is not None:
                    cloaked = ctypes.c_int(0)
                    _dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
                    if cloaked.value:
                        return True
                l, t, r, b = _rect(hwnd)
                if r - l > 40 and b - t > 20:
                    out.append((int(hwnd), l, t, r, b))
            except Exception:
                pass
            return True

        _user32.EnumWindows(WNDENUMPROC(cb), 0)
        return out

    _BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe",
                 "vivaldi.exe", "browser.exe", "arc.exe", "yandex.exe", "librewolf.exe"}
    _SITES = ((" - YouTube Music", "YouTube Music"), (" - YouTube", "YouTube"),
              (" | SoundCloud", "SoundCloud"), (" - SoundCloud", "SoundCloud"),
              (" | Spotify", "Spotify"), (" - Spotify", "Spotify"), (" - Deezer", "Deezer"),
              (" | Deezer", "Deezer"), (" - Apple Music", "Apple Music"),
              (" — Яндекс Музыка", "Яндекс Музыка"), (" - Bandcamp", "Bandcamp"))

    _PROC_CACHE = {}          # pid -> (ім'я exe, коли дізналися): OpenProcess — дорогий виклик

    def _proc_name(hwnd):
        try:
            pid = wintypes.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            now = time.monotonic()
            hit = _PROC_CACHE.get(pid.value)
            if hit is not None and now - hit[1] < 120:
                return hit[0]
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid.value)   # QUERY_LIMITED_INFORMATION
            if not h:
                return ""
            name = ""
            try:
                buf = ctypes.create_unicode_buffer(520)
                n = wintypes.DWORD(520)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    name = os.path.basename(buf.value).lower()
            finally:
                k32.CloseHandle(h)
            if len(_PROC_CACHE) > 400:            # pid-и перевикористовуються — не тримаємо вічно
                _PROC_CACHE.clear()
            _PROC_CACHE[pid.value] = (name, now)
            return name
        except Exception:
            pass
        return ""

    def media_from_windows():
        """Запасний спосіб без WinRT: трек із заголовка вікна Spotify / браузера / плеєра.
        (назва, виконавець, грає? або None, позиція, тривалість, обкладинка) або None."""
        titles = []
        buf = ctypes.create_unicode_buffer(512)

        def cb(hwnd, _):
            try:
                if _user32.GetWindowTextLengthW(hwnd):
                    _user32.GetWindowTextW(hwnd, buf, 512)
                    t = buf.value.strip()
                    if t:
                        titles.append((hwnd, t))
            except Exception:
                pass
            return True

        try:
            _user32.EnumWindows(WNDENUMPROC(cb), 0)
        except Exception:
            return None
        for hwnd, t in titles:                         # 1) Spotify: «Виконавець - Пісня»
            if " - " in t and not t.startswith("Spotify") and _proc_name(hwnd) == "spotify.exe":
                artist, song = t.split(" - ", 1)
                return (song.strip(), artist.strip(), True, None, None, None)
        for hwnd, t in titles:                         # 2) вкладка з музикою в браузері
            for mark, site in _SITES:
                i = t.find(mark)
                if i > 0 and _proc_name(hwnd) in _BROWSERS:
                    name = re.sub(r"^\(\d+\)\s*", "", t[:i]).strip()
                    if name and " - " in name:
                        artist, song = name.split(" - ", 1)
                        return (song.strip(), artist.strip(), None, None, None, None)
                    if name:
                        return (name, site, None, None, None, None)
        for hwnd, t in titles:                         # 3) класичні плеєри
            low = t.lower()
            for tail, proc, label in ((" - vlc media player", "vlc.exe", "VLC"),
                                      (" [foobar2000]", "foobar2000.exe", "foobar2000"),
                                      (" - aimp", "aimp.exe", "AIMP"),
                                      (" - winamp", "winamp.exe", "Winamp")):
                if low.endswith(tail) and _proc_name(hwnd) == proc:
                    name = t[:len(t) - len(tail)].strip()
                    if " - " in name:
                        artist, song = name.split(" - ", 1)
                        return (song.strip(), artist.strip(), None, None, None, None)
                    return (name, label, None, None, None, None)
        return None

    def foreground_sig():
        """Дешевий «відбиток» активного вікна: коли воно з'явилось чи зсунулось — міняється."""
        try:
            h = _user32.GetForegroundWindow()
            return (h, _rect(h)) if h else None
        except Exception:
            return None

    def taskbar_rect():
        """Прямокутник панелі завдань (навіть коли вона автоматично ховається)."""
        h = _user32.FindWindowW("Shell_TrayWnd", None)
        if not h:
            return None
        r = wintypes.RECT()
        if not _user32.GetWindowRect(h, ctypes.byref(r)):
            return None
        return r.left, r.top, r.right, r.bottom

    # окремі копії бібліотек, щоб точні типи не заважали решті коду
    _wu = ctypes.WinDLL("user32", use_last_error=True)
    _wg = ctypes.WinDLL("gdi32")
    _ws = ctypes.WinDLL("shell32")
    _wk = ctypes.WinDLL("kernel32")
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                 wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
                    ("hIcon", wintypes.HICON), ("szTip", ctypes.c_wchar * 128),
                    ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                    ("szInfo", ctypes.c_wchar * 256), ("uVersion", wintypes.UINT),
                    ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", wintypes.HICON)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD),
                    ("yHotspot", wintypes.DWORD), ("hbmMask", wintypes.HBITMAP),
                    ("hbmColor", wintypes.HBITMAP)]

    for _fn, _args, _res in (
            (_wu.DefWindowProcW, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                  wintypes.LPARAM], LRESULT),
            (_wu.RegisterClassW, [ctypes.POINTER(WNDCLASSW)], wintypes.ATOM),
            (_wu.CreateWindowExW, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID], wintypes.HWND),
            (_wu.DestroyWindow, [wintypes.HWND], wintypes.BOOL),
            (_wu.GetMessageW, [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
                               wintypes.UINT], ctypes.c_int),
            (_wu.TranslateMessage, [ctypes.POINTER(wintypes.MSG)], wintypes.BOOL),
            (_wu.DispatchMessageW, [ctypes.POINTER(wintypes.MSG)], LRESULT),
            (_wu.PostMessageW, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                wintypes.LPARAM], wintypes.BOOL),
            (_wu.PostQuitMessage, [ctypes.c_int], None),
            (_wu.RegisterWindowMessageW, [wintypes.LPCWSTR], wintypes.UINT),
            (_wu.CreatePopupMenu, [], wintypes.HMENU),
            (_wu.AppendMenuW, [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                               wintypes.LPCWSTR], wintypes.BOOL),
            (_wu.TrackPopupMenu, [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, wintypes.LPVOID], ctypes.c_int),
            (_wu.DestroyMenu, [wintypes.HMENU], wintypes.BOOL),
            (_wu.GetCursorPos, [ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
            (_wu.SetForegroundWindow, [wintypes.HWND], wintypes.BOOL),
            (_wu.CreateIconIndirect, [ctypes.POINTER(ICONINFO)], wintypes.HICON),
            (_wu.DestroyIcon, [wintypes.HICON], wintypes.BOOL),
            (_wu.GetDC, [wintypes.HWND], wintypes.HDC),
            (_wu.ReleaseDC, [wintypes.HWND, wintypes.HDC], ctypes.c_int),
            (_wu.GetSystemMetrics, [ctypes.c_int], ctypes.c_int),
            (_wu.SetWindowRgn, [wintypes.HWND, wintypes.HRGN, wintypes.BOOL], ctypes.c_int),
            (_wg.CreateDIBSection, [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE,
                                    wintypes.DWORD], wintypes.HBITMAP),
            (_wg.CreateBitmap, [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p], wintypes.HBITMAP),
            (_wg.CreateRectRgn, [ctypes.c_int] * 4, wintypes.HRGN),
            (_wg.CombineRgn, [wintypes.HRGN, wintypes.HRGN, wintypes.HRGN, ctypes.c_int],
             ctypes.c_int),
            (_wg.DeleteObject, [wintypes.HGDIOBJ], wintypes.BOOL),
            (_ws.Shell_NotifyIconW, [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)],
             wintypes.BOOL),
            (_wu.FindWindowW, [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND),
            (_wk.GetModuleHandleW, [wintypes.LPCWSTR], wintypes.HMODULE)):
        _fn.argtypes, _fn.restype = _args, _res

    def set_click_region(hwnd, rects, cuts=()):
        """Вікно ловить клацання лише в rects, окрім cuts; решта — наскрізь."""
        try:
            rgn = _wg.CreateRectRgn(0, 0, 0, 0)
            for (l, t, r, b) in rects:
                if r <= l or b <= t:
                    continue
                part = _wg.CreateRectRgn(int(l), int(t), int(r), int(b))
                _wg.CombineRgn(rgn, rgn, part, 2)          # RGN_OR
                _wg.DeleteObject(part)
            for (l, t, r, b) in cuts:
                if r <= l or b <= t:
                    continue
                part = _wg.CreateRectRgn(int(l), int(t), int(r), int(b))
                _wg.CombineRgn(rgn, rgn, part, 4)          # RGN_DIFF — вирізати
                _wg.DeleteObject(part)
            if not _wu.SetWindowRgn(hwnd, rgn, True):      # тепер регіоном володіє Windows
                _wg.DeleteObject(rgn)
        except Exception:
            pass

    def make_hicon(n):
        """Іконка Nimbo для значка біля годинника (з прозорими кутами)."""
        pic, alpha = paint_icon(n)
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(bi)
        bi.biWidth, bi.biHeight = n, -n                   # рядки зверху вниз
        bi.biPlanes, bi.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        hdc = _wu.GetDC(None)
        hbm = _wg.CreateDIBSection(hdc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
        _wu.ReleaseDC(None, hdc)
        if not hbm or not bits.value:
            return None
        data = bytearray(n * n * 4)
        for y in range(n):
            row, arow = pic.rows[y], alpha[y]
            for x in range(n):
                i, j = (y * n + x) * 4, x * 3
                data[i], data[i + 1], data[i + 2] = row[j + 2], row[j + 1], row[j]
                data[i + 3] = int(arow[x] * 255)
        ctypes.memmove(bits, bytes(data), len(data))
        mask_bits = ctypes.create_string_buffer(((n + 15) // 16) * 2 * n)
        mask = _wg.CreateBitmap(n, n, 1, 1, mask_bits)
        ii = ICONINFO(True, 0, 0, mask, hbm)
        hicon = _wu.CreateIconIndirect(ctypes.byref(ii))
        _wg.DeleteObject(mask)
        _wg.DeleteObject(hbm)
        return hicon

    class Tray:
        """Значок Nimbo біля годинника. Працює у власному потоці; про клацання
        повідомляє через чергу events: "open", "pause", "quit"."""
        WM_TRAY = 0x0400 + 77

        def __init__(self, tip):
            self.tip = tip
            self.events = queue.SimpleQueue()
            self.paused = False
            self.hwnd = None
            self.hicon = None
            self.taskbar_msg = 0
            self._stopped = False
            self._proc = WNDPROC(self._wndproc)       # тримаємо посилання, щоб не зник
            self._ready = threading.Event()
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
            self._ready.wait(3)

        def _nid(self):
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(nid)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = 0x1 | 0x2 | 0x4               # MESSAGE | ICON | TIP
            nid.uCallbackMessage = self.WM_TRAY
            nid.hIcon = self.hicon
            nid.szTip = self.tip
            return nid

        def _add(self):
            _ws.Shell_NotifyIconW(0, ctypes.byref(self._nid()))      # NIM_ADD

        def notify(self, title, text):
            """Невелике сповіщення біля годинника."""
            if not self.hwnd or self._stopped:
                return
            nid = self._nid()
            nid.uFlags |= 0x10                          # NIF_INFO
            nid.szInfoTitle = title
            nid.szInfo = text
            nid.dwInfoFlags = 0x1                       # NIIF_INFO
            _ws.Shell_NotifyIconW(1, ctypes.byref(nid))              # NIM_MODIFY

        def _run(self):
            try:
                hinst = _wk.GetModuleHandleW(None)
                wc = WNDCLASSW()
                wc.lpfnWndProc = self._proc
                wc.hInstance = hinst
                wc.lpszClassName = "NimboTrayWindow"
                _wu.RegisterClassW(ctypes.byref(wc))
                self.taskbar_msg = _wu.RegisterWindowMessageW("TaskbarCreated")
                self.hwnd = _wu.CreateWindowExW(0, "NimboTrayWindow", "Nimbo", 0, 0, 0, 0, 0,
                                                None, None, hinst, None)
                if self.hwnd:
                    self.hicon = make_hicon(max(16, _wu.GetSystemMetrics(49)))  # SM_CXSMICON
                    self._add()
            except Exception:
                self.hwnd = None
            finally:
                self._ready.set()
            if not self.hwnd:
                return
            msg = wintypes.MSG()
            while _wu.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                _wu.TranslateMessage(ctypes.byref(msg))
                _wu.DispatchMessageW(ctypes.byref(msg))

        def _menu(self, hwnd):
            m = _wu.CreatePopupMenu()
            _wu.AppendMenuW(m, 0, 1, "Відкрити Nimbo")
            _wu.AppendMenuW(m, 0, 2, "Продовжити" if self.paused else "Пауза")
            _wu.AppendMenuW(m, 0x800, 0, None)          # роздільник
            _wu.AppendMenuW(m, 0, 3, "Вийти")
            pt = wintypes.POINT()
            _wu.GetCursorPos(ctypes.byref(pt))
            _wu.SetForegroundWindow(hwnd)               # щоб меню закривалось клацанням повз
            cmd = _wu.TrackPopupMenu(m, 0x0100 | 0x0080 | 0x0002 | 0x0020,
                                     pt.x, pt.y, 0, hwnd, None)
            _wu.PostMessageW(hwnd, 0, 0, 0)
            _wu.DestroyMenu(m)
            return cmd

        def _wndproc(self, hwnd, msg, wp, lp):
            try:
                if msg == self.WM_TRAY:
                    ev = lp & 0xFFFF
                    if ev in (0x0202, 0x0203):          # ліва кнопка / подвійне клацання
                        self.events.put("open")
                    elif ev == 0x0205:                  # права кнопка — меню
                        cmd = self._menu(hwnd)
                        if cmd in (1, 2, 3):
                            self.events.put({1: "open", 2: "pause", 3: "quit"}[cmd])
                    return 0
                if self.taskbar_msg and msg == self.taskbar_msg:   # Провідник перезапустився
                    self._add()
                    return 0
                if msg == 0x0010:                       # WM_CLOSE
                    _ws.Shell_NotifyIconW(2, ctypes.byref(self._nid()))  # NIM_DELETE
                    _wu.DestroyWindow(hwnd)
                    return 0
                if msg == 0x0002:                       # WM_DESTROY
                    if self.hicon:
                        _wu.DestroyIcon(self.hicon)
                    _wu.PostQuitMessage(0)
                    return 0
            except Exception:
                pass
            return _wu.DefWindowProcW(hwnd, msg, wp, lp)

        def stop(self):
            """Безпечно закрити значок: повторний виклик нічого не робить; якщо потік
            тримає повідомлення довше за 1,5 с — значок прибираємо напряму."""
            if self._stopped:
                return
            self._stopped = True
            hwnd = self.hwnd
            if not hwnd:
                return
            _wu.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE → прибрати значок у своєму потоці
            self.thread.join(1.5)
            if self.thread.is_alive():                    # потік завис — NIM_DELETE із цього
                try:
                    _ws.Shell_NotifyIconW(2, ctypes.byref(self._nid()))
                except Exception:
                    pass
            else:
                self.hwnd = None

    def replace_old_copy(h):
        """Якщо працює СТАРА збірка Nimbo — закрити її, щоб запустилась нова.
        Повертає True, якщо стару копію закрито."""
        try:
            pid = wintypes.DWORD()
            _wu.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if not pid.value or pid.value == os.getpid():
                return False
            try:
                with open(os.path.join(data_dir(), "running.txt"), encoding="utf-8") as f:
                    build, run_pid = (f.read().strip().split("|") + ["", ""])[:2]
            except Exception:
                build, run_pid = "", ""
            if build == BUILD and run_pid == str(pid.value):
                return False                             # працює ця сама збірка — просто показати
            k32 = ctypes.windll.kernel32
            hp = k32.OpenProcess(0x0001, False, pid.value)   # PROCESS_TERMINATE
            if not hp:
                return False
            _wu.PostMessageW(h, 0x0010, 0, 0)            # WM_CLOSE: стара копія прибере значок
            time.sleep(0.5)
            ok = k32.TerminateProcess(hp, 0)
            k32.CloseHandle(hp)
            if ok:
                for _ in range(30):                      # чекаємо, поки зникне
                    if not _wu.FindWindowW("NimboTrayWindow", None):
                        break
                    time.sleep(0.1)
            return bool(ok)
        except Exception:
            return False

    def other_copy_running(show):
        """Якщо Nimbo вже працює — показати його панель і не запускати другу копію.
        Стара збірка (з іншого файлу) закривається, і запускається ця."""
        try:
            h = _wu.FindWindowW("NimboTrayWindow", None)
        except Exception:
            return False
        if h and show and replace_old_copy(h):
            return False
        if h and show:
            _wu.PostMessageW(h, Tray.WM_TRAY, 0, 0x0202)
        return bool(h)
else:
    def work_area():
        return None

    def list_windows(skip_hwnds):
        return []

    def taskbar_rect():
        return None

    def foreground_sig():
        return None

    def media_from_windows():
        return None

    def set_click_region(hwnd, rects, cuts=()):
        pass

    Tray = None

    def other_copy_running(show):
        return False


# ---------- вигляд панелі (як у Nimbo) ----------
UI_DARK = dict(bg="#0d1225", side="#080c1b", card="#161e3a", line="#2a3562", fg="#f5f7ff",
               muted="#9ba8dc", seg="#0f1630", seg_on="#2c4a73", seg_line="#34417d",
               accent="#62d2ff", accent_fg="#06101f", accent_hover="#8fe0ff",
               btn="#222c5a", btn_hover="#2f3c75", track="#55628f", knob_ring="#ffffff",
               ring="#62d2ff", nav_on="#1c2544", nav_hover="#121932", err="#ff9fae",
               soft="#1b2852", ok="#6fe0a8")
UI_LIGHT = dict(bg="#eef4fb", side="#e1ebf6", card="#ffffff", line="#c9d8e8", fg="#122539",
                muted="#495f76", seg="#dce8f4", seg_on="#ffffff", seg_line="#b6c6d6",
                accent="#1673b8", accent_fg="#ffffff", accent_hover="#2b88cc",
                btn="#e6f0f9", btn_hover="#d4e6f6", track="#8696a3", knob_ring="#ffffff",
                ring="#1673b8", nav_on="#ffffff", nav_hover="#eaf2fa", err="#b42332",
                soft="#e0eefa", ok="#1b8454")
UI_PURPLE = dict(bg="#120c21", side="#0d0818", card="#1c1332", line="#3b2c5f", fg="#f8f2ff",
                 muted="#bca9e0", seg="#150e27", seg_on="#46307a", seg_line="#3d2c63",
                 accent="#b98cff", accent_fg="#180b30", accent_hover="#d0b0ff",
                 btn="#2b1e4c", btn_hover="#3a2966", track="#70618e", knob_ring="#ffffff",
                 ring="#b98cff", nav_on="#2a1c48", nav_hover="#1a1130", err="#ffa3c4",
                 soft="#2c1e4e", ok="#7fe3b0")
ICON_STYLE = {"purple": False}      # фіолетова аватарка Nimbo

# Переклади панелі налаштувань і картки імені. Українська лишається мовою
# за замовчуванням; мову інтерфейсу можна змінити в «Налаштуваннях».
UI_TRANSLATIONS = {
    "en": {
        "language": "Language", "uk": "Ukrainian", "en": "English", "pl": "Polish",
        "theme": "Theme", "dark": "Dark", "light": "Light", "purple": "Purple",
        "avatar": "App icon", "blue": "Blue", "show_over": "Show over other apps",
        "show_over_sub": "Otherwise, weather hides behind windows",
        "autostart": "Start with Windows", "autostart_sub": "Snow starts after sign-in; the panel stays minimized",
        "quit_title": "Exit Nimbo", "quit_sub": "The close button minimizes to the tray. Exit here to restore your wallpaper.",
        "exit": "Exit", "widgets": "Desktop widgets", "name_title": "Your name in lights",
        "name_desc": "Tiny lights above the taskbar. Type <3 for a heart. The name hides behind open windows.",
        "placeholder": "Type a name…", "left": "Left", "center": "Center", "right": "Right",
        "clear": "Clear", "show_lights": "Show lights", "size": "Size",
        "small": "Small", "medium": "Medium", "large": "Large", "xl": "XL",
    },
    "pl": {
        "language": "Język", "uk": "Ukraiński", "en": "Angielski", "pl": "Polski",
        "theme": "Motyw", "dark": "Ciemny", "light": "Jasny", "purple": "Fioletowy",
        "avatar": "Ikona aplikacji", "blue": "Niebieska", "show_over": "Pokazuj nad innymi oknami",
        "show_over_sub": "W przeciwnym razie pogoda chowa się za oknami",
        "autostart": "Uruchamiaj z systemem", "autostart_sub": "Śnieg zaczyna padać po zalogowaniu; panel pozostaje zwinięty",
        "quit_title": "Zamknij Nimbo", "quit_sub": "Przycisk zamykania minimalizuje do zasobnika. Tutaj zamkniesz program i przywrócisz tapetę.",
        "exit": "Zamknij", "widgets": "Widżety pulpitu", "name_title": "Imię ze światełek",
        "name_desc": "Małe światełka nad paskiem zadań. Wpisz <3, aby dodać serce. Imię chowa się za otwartymi oknami.",
        "placeholder": "Wpisz imię…", "left": "Lewo", "center": "Środek", "right": "Prawo",
        "clear": "Usuń", "show_lights": "Pokaż światełka", "size": "Rozmiar",
        "small": "Mały", "medium": "Średni", "large": "Duży", "xl": "XL",
    },
}

PAGES = {
    "weather":    ("Погода", "", "#3b82f6", "☁"),
    "snow":       ("Сніг", "Скільки снігу, як швидко він падає й лягає.", "#38bdf8", "❄"),
    "christmas":  ("Різдво", "Гірлянди, ялинки й ваше ім'я вогниками.", "#ef4444", "★"),
    "background": ("Фон", "Затишні зимові шпалери для робочого столу.", "#22c55e", "▣"),
    "widgets":    ("Віджети", "Годинник, прогноз погоди, музика й відлік до свята.", "#a78bfa", "▦"),
    "settings":   ("Налаштування", "Тема панелі й поведінка вікон.", "#8b5cf6", "⚙"),
    "features":   ("Усі функції", "Усе, що вміє Nimbo, в одному місці.", "#14b8a6", "☰"),
    "whatsnew":   ("Що нового", "Зміни й виправлення в цій збірці.", "#f59e0b", "✦"),
}

BUILD = "18.12.2026.3"
# вкладки бокового меню: місце під світіння, відступ вмісту від заокруглених кутів, радіус
NAV_GLOW, NAV_INSET, NAV_R = 5, 3, 7
MEM_TARGET_MB = 100          # скільки ОЗП програма намагається займати
PANEL_MAX_W = 1180         # найбільша ширина колонки з вмістом, коли вікно розгорнуто на весь екран
# «Що нового»: (заголовок групи, [(назва, опис), ...])
WHATS_NEW = [
    ("Сезонні картки й компактний відлік", [
        ("Прогноз і годинник", "М’які градієнти, намальовані значки погоди, плитки днів і час між сезонними лініями."),
        ("Плеєр", "Градієнтна картка; перемотку натисканням, перетягуванням і колесом збережено."),
        ("Відлік до свята", "Значок події, окрема пігулка біля дати, ширша комірка днів і кругла шпилька вгорі."),
        ("Налаштування", "Номер збірки в бічному меню, перенесення довгих підписів і підказка для нової шпильки."),
    ]),
    ("Санта, перемотка й новий відлік", [
        ("Санта летить, а не їде", "Упряжка пливе хвилею по небу: кожен олень скаче галопом "
                                   "у своєму ритмі, віжки тягнуться за ними, сани м'яко "
                                   "гойдаються слідом."),
        ("Перемотка музики", "Клацніть або потягніть смужку прогресу в плеєрі — трек "
                             "перемотається. Колесо мишки над плеєром: ±5 секунд."),
        ("Гарніший відлік до свят", "Цифри на «перекидних» табличках із тінню, підписи під "
                                    "ними, зірочки, що мерехтять, сніжинка взимку і смужка "
                                    "секунд із вогником."),
    ]),
    ("Віджети видно на будь-яких шпалерах", [
        ("Прогноз у картці", "Погода тепер у темній заокругленій картці: велика температура, "
                             "кольорові значки, «відчувається», вітер і 3 дні стовпчиками."),
        ("Підкладка", "«Контур» — темна обводка літер, «Тінь» — як раніше, «Картка» — "
                      "темна картка під усіма віджетами."),
        ("Плеєр", "Назва, час і кнопки з обводкою — не губляться на світлому фоні."),
    ]),
    ("Оновлення без плутанини", [
        ("Стара копія закривається сама", "Якщо працювала старіша збірка Nimbo, нова закриває "
                                          "її й запускається замість неї."),
        ("Номер збірки в заголовку", "Видно одразу, яка версія відкрита."),
        ("Автозапуск оновлюється", "Після перезавантаження стартує саме новий файл."),
    ]),
    ("Шрифти й обкладинка", [
        ("Вибір шрифту годинника", "Як на фото, Anurati, Segoe Light, Bahnschrift, Georgia, "
                                   "Consolas або «Свій…» — будь-який шрифт Windows з пошуком "
                                   "і переглядом."),
        ("Обкладинка треку", "У плеєрі справжнє фото альбому в колі. Працює одразу, "
                             "нічого встановлювати не треба."),
    ]),
    ("Красиві віджети, як на Rainmeter", [
        ("Літери «як на фото»", "День тижня тонкими футуристичними літерами в дусі Anurati — "
                                "англійською й українською, без встановлення шрифтів."),
        ("Дата й час із розрідженими літерами", "14  MARCH,  2026.  і  -  21:23  -  — "
                                                "рівно, з м'якою тінню."),
        ("Новий плеєр", "Плаває над шпалерами без фону: обкладинка, назва, смужка прогресу з "
                        "часом і кнопки ◀◀ ❚❚ ▶▶. Можна повернути «Картку»."),
        ("Прогноз стовпчиками", "Велика температура зараз і три дні окремими колонками."),
        ("Кольори", "Білий, лаванда, лід або рожевий — для всіх віджетів одразу."),
    ]),
    ("Віджети, музика й фіолетова тема", [
        ("Вкладка «Віджети»", "Годинник, прогноз, музика й відлік до свята — в одному місці, "
                              "кожен вмикається окремо."),
        ("Музичний плеєр", "Картка з назвою треку й кнопками ◀◀ ❚❚ ▶▶ для Spotify, браузера "
                           "та інших плеєрів Windows."),
        ("Фіолетова тема й аватарка", "У «Налаштуваннях»: тема панелі «Фіолетова» і "
                                      "фіолетова іконка Nimbo."),
    ]),
    ("Годинник і прогноз погоди", [
        ("Годинник на робочому столі", "Великий день тижня з розрідженими літерами, дата й час — "
                                       "як у Rainmeter. Вкладка «Годинник»: мова, місце, розмір."),
        ("Прогноз погоди", "Справжня погода у вашому місті: зараз і на 3 дні. Вмикається й "
                           "вимикається окремим перемикачем, оновлюється кожні 20 хвилин."),
    ]),
    ("Ваше ім'я вогниками", [
        ("Ім'я над панеллю завдань", "Наберіть ім'я на вкладці «Різдво» — воно засвітиться "
                                     "маленькими мерехтливими вогниками. <3 — сердечко, "
                                     "кирилиця сама стає латиницею."),
        ("Живе превʼю", "Нічний пейзаж із гірляндою показує, як виглядатиме напис."),
    ]),
    ("Нова назва — Nimbo", [
        ("Nimbo замість Blazey", "Нова назва, нова іконка (сонна хмарка під місяцем) і "
                                 "обкладинка на сторінці «Погода». Ваші налаштування й "
                                 "автозапуск переносяться самі."),
    ]),
    ("Новий вигляд", [
        ("Єдиний стиль", "Панель налаштувань і картка відліку тепер в одній палітрі: "
                         "глибокий синій фон, світлий акцент, м'які заокруглення."),
        ("Оновлена панель", "Бокове меню зі смужкою активної вкладки, іконка в заголовку "
                            "сторінки, просторіші картки, «пігулки»-перемикачі, "
                            "об'ємні повзунки й перемикачі."),
        ("Нова картка відліку", "Бейдж із назвою стану, більші цифри в комірках і тонка "
                                "смужка секунд під таймером."),
    ]),
    ("Відлік до свята", [
        ("Точний таймер", "Цифри оновлюються рівно на початку кожної секунди окремим таймером — "
                          "навіть на паузі чи коли анімація зайнята."),
        ("«Сьогодні!» і «Настало!»", "У день свята картка святкує весь день, власна подія годину "
                                     "показує «Настало!», а потім відлік сам переходить до "
                                     "наступної події — без завмирання на нулях."),
        ("Дата без мороки", "Пишіть як зручно: «31.12 23:59», «завтра 9:00», «через 3 дні» — "
                            "або оберіть у полях чи кнопками швидкого вибору."),
        ("Новий вигляд картки", "Окремі комірки для днів, годин, хвилин і секунд, чітка ієрархія, "
                                "гармонійніші сезонні палітри, заокруглені кути на Windows 11."),
        ("Кнопка закріплення внизу", "«Закріпити / Відкріпити» тепер у нижньому рядку картки, "
                                     "не перекриває таймер і спрацьовує з першого кліку."),
        ("Плавне перетягування", "Картка не смикається, м'яко прилипає до країв і не заходить "
                                 "за край екрана чи на панель завдань."),
    ]),
    ("Нове", [
        ("Вкладка «Усі функції»", "Усе, що вміє Nimbo, зібрано на одній сторінці з кнопками "
                                  "переходу до потрібних налаштувань."),
        ("Вкладка «Що нового»", "Список змін. Після оновлення відкривається сама один раз."),
        ("Розібрати сніговика", "Правий клік перетворює його на три окремі снігові кулі."),
    ]),
    ("Швидше", [
        ("Плавніша анімація", "Гірлянди, північне сяйво, кучугури й сніг на вікнах більше не "
                              "перемальовуються з нуля щокадру — менше навантаження на процесор."),
        ("Рідше опитуємо вікна", "Список вікон Windows перевіряється рідше, а відкрите чи "
                                 "посунуте вікно все одно помічається одразу."),
    ]),
    ("Виправлено", [
        ("Снігоприбиральна машина видна поверх вікон",
         "Машину й лисицю тепер ховає будь-яке вікно, що хоч трохи їх перекриває, а не лише "
         "вікно точно над їхнім центром."),
        ("Сніг після машини", "Прибрана смуга одразу стає чистою: сніг не падає назад і не "
                              "виростає купою біля краю екрана."),
        ("Сніговик-«привид»", "Сніговик чи куля більше не з'являються знову, якщо їх "
                              "прибрати, поки вони затиснуті мишкою."),
        ("Сніг на вікні поверх гри", "Вікно, відкрите поверх гри чи іншого вікна, більше не "
                                     "засипається, і під ним не ростуть кучугури."),
        ("Грудки снігу в режимі «поверх програм»", "Грудки від лопати й кидків більше не "
                                                   "зникають над вікнами, коли сніг має бути "
                                                   "поверх програм."),
        ("Зона кліків", "Зона гри не розростається через сніг, захований під вікнами."),
    ]),
]

# «Усі функції»: (група, [(назва, опис, сторінка або None), ...])
FEATURES = [
    ("Годинник", [
        ("Годинник на робочому столі", "День тижня, дата й час великими літерами.", "widgets"),
        ("Прогноз погоди", "Зараз і на 3 дні вперед, для вашого міста.", "widgets"),
        ("Музика", "Назва треку й керування плеєром просто з робочого столу.", "widgets"),
    ]),
    ("Погода", [
        ("Сніг, дощ, листя, пелюстки, іскри", "Оберіть картку на вкладці «Погода».", "weather"),
        ("Північне сяйво", "Хвилясті кольорові стрічки вгорі екрана.", "weather"),
        ("Без погоди", "Нічого не падає, але сніг для гри лежить унизу: кулі, сніговик, лопата.", "weather"),
        ("Вітер", "Сніг летить вліво чи вправо.", "snow"),
    ]),
    ("Сніг", [
        ("Кількість, швидкість, розмір", "Скільки сніжинок і як вони падають.", "snow"),
        ("Колір снігу", "Білий або рожевий сніг.", "snow"),
        ("Кучугури", "Сніг лягає на панель завдань і на верхні краї вікон.", "snow"),
        ("Насипати / прибрати сніг", "Миттєво насипати кучугури або все прибрати.", "snow"),
    ]),
    ("Гра", [
        ("Лопата", "Клік лівою по снігу — підкинути грудки.", None),
        ("Снігова куля", "Затисніть ліву кнопку на снігу й тягніть — куля котиться й росте.", None),
        ("Сніговик", "Покладіть три кулі одна на одну (велика, середня, мала). "
                     "Клік — новий капелюх, правий клік — розібрати.", "snow"),
        ("Кинути кулю", "Візьміть кулю й різко метніть мишкою — вона розіб'ється об екран.",
         None),
        ("Ялинка й подарунок", "Правий клік на порожньому місці ставить ялинку чи подарунок.",
         "christmas"),
        ("Прибрати предмет", "Правий клік по предмету — прибрати.", None),
    ]),
    ("Помічники", [
        ("Снігоприбиральна машина", "Час від часу проїжджає й чистить кучугури.", "snow"),
        ("Лисиця-снігоприбиральник", "Біжить за курсором і розкидає сніг.", "snow"),
        ("Елфи з ялинкою", "Приносять і прикрашають ялинку на панелі завдань.", "christmas"),
    ]),
    ("Різдво й фон", [
        ("Гірлянди", "Мерехтять на верхніх краях вікон, кілька стилів.", "christmas"),
        ("Подарунки", "Поставте й відкрийте — всередині сюрприз.", "christmas"),
        ("Зимові шпалери", "Затишний фон робочого столу; ваші шпалери повертаються після виходу.",
         "background"),
    ]),
    ("Програма", [
        ("Поверх програм", "Показувати сніг над вікнами або ховати за ними.", "settings"),
        ("Автозапуск", "Сніг іде одразу після ввімкнення комп'ютера.", "settings"),
        ("Світла й темна тема панелі", "Вигляд цієї панелі.", "settings"),
        ("Відлік до свята", "Картка на робочому столі: дні, години, хвилини й секунди, "
                            "чотири сезонні палітри, власна подія.", "settings"),
        ("Значок біля годинника", "Хрестик ховає панель туди; клік по значку — відкрити знову.",
         None),
    ]),
]
CARDS = [("snow", "Сніг"), ("rain", "Дощ"), ("autumn", "Листя"), ("sakura", "Пелюстки"),
         ("embers", "Іскри"), ("aurora", "Сяйво"), ("none", "Без погоди")]
CARD_SCENE = {"snow": "morning", "rain": "rain", "autumn": "autumn", "sakura": "sakura",
              "embers": "night", "aurora": "aurora", "none": "summer"}
CARD_W, CARD_H = 140, 112
BANNER_W, BANNER_H = 760, 110
BANNER_SCENE = {"weather": "summer", "snow": "noon", "christmas": "gold", "background": "morning",
                "widgets": "autumn", "settings": "rain", "seasonal": "night",
                "festive": "gold", "features": "sakura", "whatsnew": "morning"}
WALL_THUMB = (280, 158)
STATE_WORDS = {"snow": "Сніжить", "rain": "Дощить", "autumn": "Листопад",
               "sakura": "Цвіте сакура", "embers": "Літають іскри"}
SNOW_TINTS = {
    "white": ("Білий", COLORS, "#ffffff", SNOW_EDGE),
    "pink":  ("Рожевий", ["#ffe3ee", "#ffd0e1", "#fff0f6", "#ffc4da"], "#ffe3ee", "#f0a0bb"),
}
# ---------- відлік до свята ----------
# Палітри картки: назва, верх і низ фону (легкий градієнт), комірки, лінії,
# акцент, текст на акценті, основний текст, приглушений текст.
COUNTDOWN_PALETTES = {
    "winter": dict(name="Зима", top="#16304a", bottom="#0d1c2e", cell="#1d3a58",
                   cell_line="#2a4d72", line="#284766", soft="#21486e", accent="#7fcbff",
                   accent_fg="#0a1a2b", fg="#f1f8ff", muted="#aac2da"),
    "spring": dict(name="Весна", top="#fff6fa", bottom="#f8e7ef", cell="#ffffff",
                   cell_line="#f0d3e1", line="#ecd4e0", soft="#fbe1ec", accent="#b0346f",
                   accent_fg="#ffffff", fg="#3b1f2f", muted="#79596b"),
    "summer": dict(name="Літо", top="#fffaee", bottom="#fdeecd", cell="#fffef9",
                   cell_line="#f1dcab", line="#eed8a6", soft="#fbe7bf", accent="#975008",
                   accent_fg="#ffffff", fg="#3a2911", muted="#76623d"),
    "autumn": dict(name="Осінь", top="#3d2719", bottom="#2a1a11", cell="#4b3022",
                   cell_line="#64422e", line="#563828", soft="#5f3f2b", accent="#f5a05a",
                   accent_fg="#2a1608", fg="#fff4e8", muted="#d4b8a2"),
}
# ---------- ім'я вогниками ----------
# Крапковий шрифт 5×7: «X» — вогник, «.» — порожньо. «<3» малюється сердечком.
NAME_TAG = "name_lights"
NAME_MAX = 16
NAME_FONT = {
    "A": ".XXX. X...X X...X XXXXX X...X X...X X...X",
    "B": "XXXX. X...X X...X XXXX. X...X X...X XXXX.",
    "C": ".XXX. X...X X.... X.... X.... X...X .XXX.",
    "D": "XXXX. X...X X...X X...X X...X X...X XXXX.",
    "E": "XXXXX X.... X.... XXXX. X.... X.... XXXXX",
    "F": "XXXXX X.... X.... XXXX. X.... X.... X....",
    "G": ".XXX. X...X X.... X.XXX X...X X...X .XXXX",
    "H": "X...X X...X X...X XXXXX X...X X...X X...X",
    "I": ".XXX. ..X.. ..X.. ..X.. ..X.. ..X.. .XXX.",
    "J": "..XXX ...X. ...X. ...X. ...X. X..X. .XX..",
    "K": "X...X X..X. X.X.. XX... X.X.. X..X. X...X",
    "L": "X.... X.... X.... X.... X.... X.... XXXXX",
    "M": "X...X XX.XX X.X.X X.X.X X...X X...X X...X",
    "N": "X...X X...X XX..X X.X.X X..XX X...X X...X",
    "O": ".XXX. X...X X...X X...X X...X X...X .XXX.",
    "P": "XXXX. X...X X...X XXXX. X.... X.... X....",
    "Q": ".XXX. X...X X...X X...X X.X.X X..X. .XX.X",
    "R": "XXXX. X...X X...X XXXX. X.X.. X..X. X...X",
    "S": ".XXXX X.... X.... .XXX. ....X ....X XXXX.",
    "T": "XXXXX ..X.. ..X.. ..X.. ..X.. ..X.. ..X..",
    "U": "X...X X...X X...X X...X X...X X...X .XXX.",
    "V": "X...X X...X X...X X...X X...X .X.X. ..X..",
    "W": "X...X X...X X...X X.X.X X.X.X X.X.X .X.X.",
    "X": "X...X X...X .X.X. ..X.. .X.X. X...X X...X",
    "Y": "X...X X...X .X.X. ..X.. ..X.. ..X.. ..X..",
    "Z": "XXXXX ....X ...X. ..X.. .X... X.... XXXXX",
    "0": ".XXX. X...X X..XX X.X.X XX..X X...X .XXX.",
    "1": "..X.. .XX.. ..X.. ..X.. ..X.. ..X.. .XXX.",
    "2": ".XXX. X...X ....X ...X. ..X.. .X... XXXXX",
    "3": "XXXXX ...X. ..X.. ...X. ....X X...X .XXX.",
    "4": "...X. ..XX. .X.X. X..X. XXXXX ...X. ...X.",
    "5": "XXXXX X.... XXXX. ....X ....X X...X .XXX.",
    "6": "..XX. .X... X.... XXXX. X...X X...X .XXX.",
    "7": "XXXXX ....X ...X. ..X.. .X... .X... .X...",
    "8": ".XXX. X...X X...X .XXX. X...X X...X .XXX.",
    "9": ".XXX. X...X X...X .XXXX ....X ...X. .XX..",
    "!": "X X X X X . X",
    ".": ". . . . . . X",
    "-": "... ... ... XXX ... ... ...",
    "?": ".XXX. X...X ....X ...X. ..X.. ..... ..X..",
    "*": "..... X.X.X .XXX. XXXXX .XXX. X.X.X .....",
    " ": "... ... ... ... ... ... ...",
    "♥": ".XX.XX. XXXXXXX XXXXXXX XXXXXXX .XXXXX. ..XXX.. ...X...",
}
NAME_HEART_COLOR = "#ff3b5c"
# кирилиця малюється справжніми літерами (схожі на латинські беруть латинський вигляд)
NAME_FONT_CYR = {
    "Б": "XXXXX X.... X.... XXXX. X...X X...X XXXX.",
    "Г": "XXXXX X.... X.... X.... X.... X.... X....",
    "Ґ": "....X XXXXX X.... X.... X.... X.... X....",
    "Д": "..XXX .X..X .X..X .X..X .X..X XXXXX X...X",
    "Є": ".XXX. X...X X.... XXX.. X.... X...X .XXX.",
    "Ж": "X.X.X X.X.X .XXX. ..X.. .XXX. X.X.X X.X.X",
    "З": "XXXX. ....X ....X .XXX. ....X ....X XXXX.",
    "И": "X...X X...X X..XX X.X.X XX..X X...X X...X",
    "Ї": ".X.X. ..... .XXX. ..X.. ..X.. ..X.. .XXX.",
    "Й": "X.X.X .XXX. X...X X..XX X.X.X XX..X X...X",
    "Л": "..XXX .X..X .X..X .X..X .X..X X...X X...X",
    "П": "XXXXX X...X X...X X...X X...X X...X X...X",
    "Ф": "..X.. .XXX. X.X.X X.X.X X.X.X .XXX. ..X..",
    "Ц": "X..X. X..X. X..X. X..X. X..X. XXXXX ....X",
    "Ч": "X...X X...X X...X .XXXX ....X ....X ....X",
    "Ш": "X.X.X X.X.X X.X.X X.X.X X.X.X X.X.X XXXXX",
    "Щ": "X.X.X X.X.X X.X.X X.X.X X.X.X XXXXX ....X",
    "Ъ": "XX... .X... .X... .XXX. .X..X .X..X .XXX.",
    "Ы": "X....X X....X X....X XXX..X X..X.X X..X.X XXX..X",
    "Ь": "X.... X.... X.... XXXX. X...X X...X XXXX.",
    "Э": ".XXX. X...X ....X ..XXX ....X X...X .XXX.",
    "Ю": "X..XX. X.X..X X.X..X XXX..X X.X..X X.X..X X..XX.",
    "Я": ".XXXX X...X X...X .XXXX ..X.X .X..X X...X",
    "Ё": ".X.X. ..... XXXXX X.... XXXX. X.... XXXXX",
}
NAME_FONT_EXTRA = {
    "★": "..X.. ..X.. XXXXX .XXX. .XXX. .X.X. X...X",
    "❄": "X.X.X .XXX. ..X.. XXXXX ..X.. .XXX. X.X.X",
    "♣": "..X.. .XXX. ..X.. .XXX. XXXXX ..X.. ..X..",
    ",": "... ... ... ... ... .X. X..",
    ":": "... .X. ... ... ... .X. ...",
    "+": "..... ..X.. ..X.. XXXXX ..X.. ..X.. .....",
}
NAME_FONT.update(NAME_FONT_CYR)
NAME_FONT.update(NAME_FONT_EXTRA)
NAME_CYR_LOOK = {"А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
                 "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I", "У": "Y"}
NAME_TOKENS = {":STAR:": "★", ":SNOW:": "❄", ":TREE:": "♣"}
NAME_SPECIAL_COLORS = {"♥": NAME_HEART_COLOR, "★": "#ffd23f", "❄": "#bfe8ff", "♣": "#3ddc84"}
NAME_COLORS = {"red": "#ff3b3b", "gold": "#ffc83d", "white": "#ffffff", "ice": "#7fd6ff",
               "green": "#3ddc84", "pink": "#ff6ec7"}
NAME_RAINBOW = ["#ff4d4d", "#ff9f43", "#ffd23f", "#4cd964", "#4dd2ff", "#7b8cff", "#c77dff"]
NAME_FX_MODES = ("glow", "wave", "blink", "steady")
# вітання на свята: (місяць, день) -> текст
NAME_GREETINGS = {(12, 19): "СВЯТИЙ МИКОЛАЙ", (12, 24): "СВЯТИЙ ВЕЧІР",
                  (12, 25): "З РІЗДВОМ", (1, 7): "З РІЗДВОМ",
                  (12, 31): "З НОВИМ РОКОМ", (1, 1): "З НОВИМ РОКОМ"}


def name_greeting(today=None):
    d = today or datetime.date.today()
    return NAME_GREETINGS.get((d.month, d.day))
# кирилиця сама стає латиницею: «Влад» → «VLAD»
NAME_TRANSLIT = {
    "А": "A", "Б": "B", "В": "V", "Г": "H", "Ґ": "G", "Д": "D", "Е": "E", "Є": "YE",
    "Ж": "ZH", "З": "Z", "И": "Y", "І": "I", "Ї": "YI", "Й": "Y", "К": "K", "Л": "L",
    "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T", "У": "U",
    "Ф": "F", "Х": "KH", "Ц": "TS", "Ч": "CH", "Ш": "SH", "Щ": "SHCH", "Ь": "", "Ю": "YU",
    "Я": "YA", "Ы": "Y", "Э": "E", "Ё": "YO", "Ъ": "", "'": "", "ʼ": "", "’": "",
}


def name_glyphs(text, cyr=True):
    """Текст → список (символ, рядки-маски). Латиниця, кирилиця, цифри, знаки,
    «<3» — сердечко, :star: :snow: :tree: — значки. cyr=False — кирилиця латиницею."""
    t = (text or "").upper()
    for tok, ch in NAME_TOKENS.items():
        t = t.replace(tok, ch)
    t = t.replace("<3", "♥")
    if cyr:
        t = "".join(NAME_CYR_LOOK.get(ch, ch) for ch in t)
    else:
        t = "".join(NAME_TRANSLIT.get(ch, ch) for ch in t)
    out = []
    for ch in t:
        if ch in NAME_FONT and len(out) < NAME_MAX:
            out.append((ch, NAME_FONT[ch].split()))
    while out and out[0][0] == " ":
        out.pop(0)
    while out and out[-1][0] == " ":
        out.pop()
    return out


def name_layout(glyphs, pitch):
    """Координати вогників (відносно лівого верхнього кута) і загальна ширина.
    Повертає [(x, y, індекс_символу)], ширину."""
    dots, x = [], 0.0
    for i, (ch, rows) in enumerate(glyphs):
        for ry, row in enumerate(rows):
            for rx, c in enumerate(row):
                if c == "X":
                    dots.append((x + rx * pitch, ry * pitch, i))
        x += (len(rows[0]) + 1) * pitch
    return dots, max(0.0, x - pitch)


_WIN_STRUCTS = {}


def _win_structs():
    """Структури ctypes створюємо один раз (клас-Structure щоразу — марна робота)."""
    if not _WIN_STRUCTS:
        from ctypes import wintypes

        class MonInfo(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("mon", wintypes.RECT),
                        ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

        class PowerStatus(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte),
                        ("sysflag", ctypes.c_ubyte), ("life", ctypes.c_ulong),
                        ("full", ctypes.c_ulong)]
        _WIN_STRUCTS.update(MonInfo=MonInfo, PowerStatus=PowerStatus)
    return _WIN_STRUCTS


def foreground_fullscreen(skip=()):
    """Чи на передньому плані програма чи гра на весь екран (без заголовка вікна)."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        if not h or h in skip:
            return False
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        if (u.GetWindowLongW(h, -16) & 0xC00000) == 0xC00000:     # є заголовок — не повний екран
            return False
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        MonInfo = _win_structs()["MonInfo"]
        mi = MonInfo()
        mi.cb = ctypes.sizeof(MonInfo)
        mon = u.MonitorFromWindow(h, 2)
        if not mon or not u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return False
        m = mi.mon
        return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
    except Exception:
        return False


def input_idle_seconds():
    """Скільки секунд у Windows не було жодного вводу (миша чи клавіатура) або None."""
    if sys.platform != "win32":
        return None
    try:
        class LastInput(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        li = LastInput()
        li.cbSize = ctypes.sizeof(li)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return None
        tick = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((tick - li.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return None


class _Guid(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


def _make_guid(text):
    import uuid
    u = uuid.UUID(text)
    g = _Guid()
    g.Data1, g.Data2, g.Data3 = u.time_low, u.time_mid, u.time_hi_version
    g.Data4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
    return g


def _com_call(obj, index, argtypes, *args):
    """Виклик методу COM-інтерфейсу за номером у vtable (без comtypes)."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


class AudioMeter:
    """Піковий рівень звуку на виході за замовчуванням: чутно будь-яку програму
    (відео, музика, дзвінок). peak() → 0..1 або None, якщо дізнатися не вдалось."""

    def __init__(self):
        self.meter = None
        self.made = 0.0
        self.dead = sys.platform != "win32"

    def _release(self, obj):
        try:
            if obj and obj.value:
                _com_call(obj, 2, ())
        except Exception:
            pass

    def _make(self):
        ole = ctypes.windll.ole32
        ole.CoInitialize(None)
        enum = ctypes.c_void_p()
        hr = ole.CoCreateInstance(ctypes.byref(_make_guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                                  ctypes.byref(_make_guid("A95664D2-9614-4F35-A746-DE8DB63617E6")),
                                  ctypes.byref(enum))
        if hr != 0 or not enum.value:
            raise OSError("MMDeviceEnumerator")
        dev = ctypes.c_void_p()
        try:
            # GetDefaultAudioEndpoint(eRender=0, eConsole=0)
            if _com_call(enum, 4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                         0, 0, ctypes.byref(dev)) != 0 or not dev.value:
                raise OSError("endpoint")
            meter = ctypes.c_void_p()
            iid = _make_guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")
            # Activate(IAudioMeterInformation, CLSCTX_ALL)
            if _com_call(dev, 3, (ctypes.POINTER(_Guid), ctypes.c_ulong, ctypes.c_void_p,
                                  ctypes.POINTER(ctypes.c_void_p)),
                         ctypes.byref(iid), 23, None, ctypes.byref(meter)) != 0 or not meter.value:
                raise OSError("meter")
        finally:
            self._release(dev)
            self._release(enum)
        return meter

    def peak(self):
        if self.dead:
            return None
        try:
            now = time.monotonic()
            if self.meter is None or now - self.made > 60:      # пристрій за замовчуванням міг змінитись
                old, self.meter = self.meter, None
                self._release(old)
                self.meter = self._make()
                self.made = now
            v = ctypes.c_float()
            if _com_call(self.meter, 3, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(v)) != 0:
                self._release(self.meter)
                self.meter = None
                return None
            return float(v.value)
        except Exception:
            self.meter = None
            self.made = time.monotonic() + 300         # не мучимо систему, якщо COM недоступний
            return None


def on_battery():
    """Ноутбук працює від акумулятора."""
    if sys.platform != "win32":
        return False
    try:
        st = _win_structs()["PowerStatus"]()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return st.ac == 0
    except Exception:
        pass
    return False


MONTHS_UA = ("січня", "лютого", "березня", "квітня", "травня", "червня",
             "липня", "серпня", "вересня", "жовтня", "листопада", "грудня")
MONTH_STEMS_UA = ("січ", "лют", "бер", "кві", "тра", "чер",
                  "лип", "сер", "вер", "жов", "лис", "гру")
WEEKDAYS_UA = ("понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота", "неділя")
WEEKDAYS_SHORT_UA = ("пн", "вт", "ср", "чт", "пт", "сб", "нд")
COUNTDOWN_WIDTH, COUNTDOWN_HEIGHT = 400, 222     # базовий розмір картки (за 100 % масштабу)
CUSTOM_AT_FORMAT = "%Y-%m-%d %H:%M"              # як власна подія лежить у settings.json
CUSTOM_ARRIVED_FOR = datetime.timedelta(hours=1)  # скільки показувати «Настало!»


def mix_hex(a, b, t):
    """Змішати два кольори #rrggbb (t=0 → a, t=1 → b)."""
    t = max(0.0, min(1.0, t))
    ca, cb = (int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)), \
        (int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16))
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(ca, cb))


def plural_ua(n, one, few, many):
    """1 день, 2 дні, 5 днів (з урахуванням 11–14)."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def orthodox_easter(year):
    """Дата православного Великодня для сучасного григоріанського календаря."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month = (d + e + 114) // 31
    day = (d + e + 114) % 31 + 1
    gregorian_offset = year // 100 - year // 400 - 2
    return datetime.date(year, month, day) + datetime.timedelta(days=gregorian_offset)


def holiday_dates(year):
    """Свята одного року: [(дата, назва), ...]."""
    return [
        (datetime.date(year, 1, 1), "Новий рік"),
        (datetime.date(year, 2, 14), "День закоханих"),
        (datetime.date(year, 3, 1), "Початок весни"),
        (orthodox_easter(year), "Великдень"),
        (datetime.date(year, 6, 28), "День Конституції"),
        (datetime.date(year, 8, 24), "День Незалежності"),
        (datetime.date(year, 10, 31), "Геловін"),
        (datetime.date(year, 12, 6), "День Святого Миколая"),
        (datetime.date(year, 12, 25), "Різдво"),
    ]


def parse_event_datetime(text, now=None):
    """Розібрати дату/час у вільному вигляді. Повертає datetime або None.

    Розуміє, зокрема:
      2027-06-01 09:00 · 2027-06-01T09:00 · 2027-06-01   (формат settings.json)
      01.06.2027 9:00 · 1/6/27 · 31.12 23:59 · 31.12     (рік можна не писати)
      1 червня 2027 18:30 · 8 березня
      сьогодні 18:00 · завтра 9:00 · післязавтра · 18:30 (найближчі 18:30)
      +2 год · через 3 дні · +1 тиж · через 45 хв · через 2 міс
    Без часу — 00:00 (початок дня). Без року — найближча така дата.

    Обмеження: «міс» / "month" — НАБЛИЖЕНО, 1 місяць = 30 днів (а не календарний).
    Тому «через 1 міс» 31 січня дасть 2 березня, а не 28 лютого; для точної дати
    краще вказати її явно (напр. 28.02.2027). Прийменники «о/об/в/у/at» прибираються
    лише перед часом (ГГ:ХХ або ГГ.ХХ); у решті рядка слова не чіпаються.
    """
    import re
    now = now or datetime.datetime.now()
    s = str(text or "").strip().lower().replace(",", " ").replace("’", "'")
    s = re.sub(r"(\d)t(\d)", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return None
    # «1 червня о 18:30», «завтра в 9:00»: прибираємо прийменник, лише коли далі — час
    s = re.sub(r"\s(?:о|об|в|у|at)\s+(?=\d{1,2}[:.]\d{2}(?:\s|$))", " ", f" {s} ").strip()

    # відносний час: «+2 год», «через 3 дні»
    m = re.fullmatch(r"(?:через|\+)\s*(\d{1,4})\s*([a-zа-яіїєґ]+)", s)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        if unit.startswith(("міс", "mo")):            # раніше за «m»: "month" — не хвилини
            delta = datetime.timedelta(days=30 * n)   # наближено: 1 міс = 30 днів
        elif unit.startswith(("хв", "min")) or unit == "m":
            delta = datetime.timedelta(minutes=n)
        elif unit.startswith(("год", "h", "г")):
            delta = datetime.timedelta(hours=n)
        elif unit.startswith(("тиж", "w")):
            delta = datetime.timedelta(weeks=n)
        elif unit.startswith(("д", "d")):
            delta = datetime.timedelta(days=n)
        else:
            return None
        return (now + delta).replace(second=0, microsecond=0)

    hour, minute, has_time = 0, 0, False
    m = re.search(r"(?:^|\s)(\d{1,2})[:.](\d{2})(?::\d{2})?$", s)
    # «31.12» без року — це дата, а не час: час беремо лише з двокрапкою
    # або коли перед ним уже стоїть дата
    if m and (":" in m.group(0) or m.start() > 0):
        hour, minute, has_time = int(m.group(1)), int(m.group(2)), True
        s = s[:m.start()].strip()
    if hour > 23 or minute > 59:
        return None

    def at(day):
        try:
            return datetime.datetime.combine(day, datetime.time(hour, minute))
        except ValueError:
            return None

    words = {"сьогодні": 0, "today": 0, "завтра": 1, "tomorrow": 1, "післязавтра": 2}
    if not s:
        if not has_time:
            return None
        result = at(now.date())
        if result and result <= now:
            result += datetime.timedelta(days=1)
        return result
    if s in words:
        return at(now.date() + datetime.timedelta(days=words[s]))

    year = month = day = None
    explicit_year = True
    m = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if day is None:
        m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2}|\d{4})", s)
        if m:
            day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if year < 100:
                year += 2000
    if day is None:
        m = re.fullmatch(r"(\d{1,2})[./](\d{1,2})", s)
        if m:
            day, month, year, explicit_year = int(m.group(1)), int(m.group(2)), now.year, False
    if day is None:
        m = re.fullmatch(r"(\d{1,2})\s+([а-яіїєґ']+)(?:\s+(\d{4}))?(?:\s*р\.?)?", s)
        if m:
            stem = m.group(2)[:3]
            if stem in MONTH_STEMS_UA:
                day, month = int(m.group(1)), MONTH_STEMS_UA.index(stem) + 1
                if m.group(3):
                    year = int(m.group(3))
                else:
                    year, explicit_year = now.year, False
    if day is None:
        return None
    try:
        date = datetime.date(year, month, day)
    except ValueError:
        return None
    if not explicit_year and date < now.date():
        try:
            date = date.replace(year=year + 1)
        except ValueError:                 # 29 лютого
            return None
    return at(date)


def load_event_datetime(text):
    """Прочитати збережену дату власної події (основний формат — РРРР-ММ-ДД ГГ:ХХ)."""
    text = str(text or "").strip()
    if not text:
        return None
    for fmt in (CUSTOM_AT_FORMAT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(text, fmt)
        except ValueError:
            pass
    return parse_event_datetime(text)


def format_event_date(dt, with_time=None, now=None, short=False):
    """«пʼятниця, 25 грудня» (+ рік, якщо не поточний) (+ « · 18:30»)."""
    now = now or datetime.datetime.now()
    weekday = (WEEKDAYS_SHORT_UA if short else WEEKDAYS_UA)[dt.weekday()]
    text = f"{weekday}, {dt.day} {MONTHS_UA[dt.month - 1]}"
    if dt.year != now.year:
        text += f" {dt.year}"
    if with_time is None:
        with_time = (dt.hour, dt.minute) != (0, 0)
    if with_time:
        text += f" · {dt:%H:%M}"
    return text


def describe_until(seconds):
    """Коротко: «через 15 днів», «через 3 год 20 хв», «менш ніж за хвилину»."""
    seconds = int(max(0, seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days >= 2:
        return f"через {days} {plural_ua(days, 'день', 'дні', 'днів')}"
    if days == 1:
        return f"через 1 день {hours} год" if hours else "через 1 день"
    if hours:
        return f"через {hours} год {minutes} хв" if minutes else f"через {hours} год"
    if minutes:
        return f"через {minutes} хв"
    return "менш ніж за хвилину"


def countdown_state(now=None, custom_name="", custom_at=""):
    """Що показувати на картці зараз.

    Повертає dict:
      name, target (datetime), custom (bool),
      status: "future" — іде відлік; "today" — свято триває сьогодні (увесь день);
              "arrived" — власна подія щойно настала (показуємо CUSTOM_ARRIVED_FOR),
      remaining — цілі секунди до target (0, якщо подія вже триває),
      until — коли закінчиться «сьогодні/настало» (або None),
      following — наступна подія (name, target) після поточної або None.
    """
    now = now or datetime.datetime.now()
    events = []                                        # (початок, кінець, назва, власна)
    for year in (now.year, now.year + 1):
        for date, name in holiday_dates(year):
            start = datetime.datetime.combine(date, datetime.time.min)
            events.append((start, start + datetime.timedelta(days=1), name, False))
    custom_name = str(custom_name or "").strip()
    custom_dt = load_event_datetime(custom_at) if custom_name else None
    if custom_dt is not None:
        events.append((custom_dt, custom_dt + CUSTOM_ARRIVED_FOR, custom_name, True))
    # за однакового часу власна подія важливіша
    events.sort(key=lambda e: (e[0], 0 if e[3] else 1))

    active = [e for e in events if e[0] <= now < e[1]]
    upcoming = [e for e in events if e[0] > now]
    if active:
        current = min(active, key=lambda e: (0 if e[3] else 1, e[0]))
        nxt = next((e for e in upcoming if e is not current), None)
        return dict(name=current[2], target=current[0], custom=current[3],
                    status="arrived" if current[3] else "today", remaining=0,
                    until=current[1],
                    following=(nxt[2], nxt[0]) if nxt else None)
    current = upcoming[0]
    nxt = upcoming[1] if len(upcoming) > 1 else None
    # округлюємо вгору: «00:00:01» видно цілу останню секунду, а нулі — ніколи
    remaining = max(1, math.ceil((current[0] - now).total_seconds() - 1e-6))
    return dict(name=current[2], target=current[0], custom=current[3], status="future",
                remaining=remaining, until=None,
                following=(nxt[2], nxt[0]) if nxt else None)


def next_holiday(now=None, custom_name="", custom_at=""):
    """Сумісність зі старим кодом: (назва, дата, секунд лишилося)."""
    state = countdown_state(now, custom_name, custom_at)
    return state["name"], state["target"], state["remaining"]


LEGACY_NAME = "Blazey"        # стара назва програми: звідти переносимо налаштування


CLOCK_DAYS = {
    "en": ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"],
    "uk": ["ПОНЕДІЛОК", "ВІВТОРОК", "СЕРЕДА", "ЧЕТВЕР", "П'ЯТНИЦЯ", "СУБОТА", "НЕДІЛЯ"],
}
CLOCK_SHORT = {
    "en": ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"],
    "uk": ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "НД"],
}
CLOCK_MONTHS = {
    "en": ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
           "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"],
    "uk": ["СІЧНЯ", "ЛЮТОГО", "БЕРЕЗНЯ", "КВІТНЯ", "ТРАВНЯ", "ЧЕРВНЯ", "ЛИПНЯ", "СЕРПНЯ",
           "ВЕРЕСНЯ", "ЖОВТНЯ", "ЛИСТОПАДА", "ГРУДНЯ"],
}
CLOCK_SIZES = {"s": 0.7, "m": 1.0, "l": 1.4, "xl": 1.8}
SIZE_CHIPS = [("s", "Малий"), ("m", "Середній"), ("l", "Великий"), ("xl", "XL")]
CLOCK_COLORS = {"white": "#f3f5ff", "lav": "#e6d9ff", "ice": "#d6f0ff", "rose": "#ffd9e8"}
CLOCK_SHADOW = "#121626"
# Шрифти годинника: ключ → (шрифт дня тижня, шрифт дати й часу)
CLOCK_FONTS = [("vector", "Як на фото"), ("anurati", "Anurati"), ("segoe", "Segoe Light"),
               ("bahn", "Bahnschrift"), ("georgia", "Georgia"), ("consolas", "Consolas"),
               ("custom", "Свій…")]
CLOCK_FONT_FAMILIES = {
    "anurati": ("Anurati", "Segoe UI Semibold"),
    "segoe": ("Segoe UI Light", "Segoe UI Semibold"),
    "bahn": ("Bahnschrift Light", "Bahnschrift SemiBold"),
    "georgia": ("Georgia", "Georgia"),
    "consolas": ("Consolas", "Consolas"),
}


def _arc(cx, cy, rx, ry, a0, a1, n=12):
    """Точки дуги (кути в градусах: 0 — праворуч, 90 — вниз)."""
    out = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        out.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return out


def _ln(*v):
    return [(v[i], v[i + 1]) for i in range(0, len(v), 2)]


# Тонкі «футуристичні» літери в дусі шрифту Anurati, як на Rainmeter-скриншотах.
# Кожна літера: (ширина, [штрихи]), висота = 1. Шрифт ставити не треба.
_G_A = (0.9, [_ln(0, 1, 0.45, 0, 0.9, 1), _ln(0.53, 0.7, 0.76, 0.7)])
_G_E = (0.75, [_ln(0, 0, 0.75, 0), _ln(0, 0.5, 0.6, 0.5), _ln(0, 1, 0.75, 1)])
_G_H = (0.8, [_ln(0, 0, 0, 1), _ln(0, 0.5, 0.8, 0.5), _ln(0.8, 0.18, 0.8, 1)])
_G_I = (0.04, [_ln(0, 0, 0, 1)])
_G_O = (1.0, [_arc(0.5, 0.5, 0.5, 0.5, -60, 262, 28)])
_G_T = (0.8, [_ln(0, 0, 0.8, 0), _ln(0.4, 0, 0.4, 1)])
_G_Y = (0.85, [_ln(0, 0, 0.42, 0.55), _ln(0.85, 0, 0.3, 1)])
VEC_GLYPHS = {
    "A": _G_A, "А": _G_A,
    "D": (0.8, [_ln(0, 0, 0.3, 0) + _arc(0.3, 0.5, 0.5, 0.5, -90, 90) + _ln(0.3, 1, 0, 1)]),
    "E": _G_E, "Е": _G_E,
    "F": (0.7, [_ln(0, 1, 0, 0, 0.7, 0), _ln(0, 0.5, 0.55, 0.5)]),
    "H": _G_H, "Н": _G_H,
    "I": _G_I, "І": _G_I,
    "M": (1.1, [_ln(0, 1, 0.28, 0, 0.55, 0.62, 0.82, 0, 1.1, 1)]),
    "N": (0.85, [_ln(0, 1, 0, 0, 0.85, 1, 0.85, 0.25)]),
    "O": _G_O, "О": _G_O,
    "R": (0.8, [_ln(0, 0, 0.42, 0) + _arc(0.42, 0.27, 0.3, 0.27, -90, 90)
                + _ln(0.42, 0.54, 0.08, 0.54), _ln(0.42, 0.54, 0.8, 1)]),
    "S": (0.8, [_ln(0.8, 0, 0.25, 0) + _arc(0.25, 0.25, 0.25, 0.25, -90, -270)
                + _ln(0.25, 0.5, 0.55, 0.5) + _arc(0.55, 0.75, 0.25, 0.25, -90, 90)
                + _ln(0.55, 1, 0, 1)]),
    "T": _G_T, "Т": _G_T,
    "U": (0.8, [_ln(0, 0.35, 0, 0.6) + _arc(0.4, 0.6, 0.4, 0.4, 180, 0) + _ln(0.8, 0.6, 0.8, 0)]),
    "W": (1.1, [_ln(0, 0, 0.28, 1, 0.55, 0.38, 0.82, 1, 1.1, 0)]),
    "Y": _G_Y, "У": _G_Y,
    "'": (0.04, [_ln(0, 0, 0, 0.28)]), "ʼ": (0.04, [_ln(0, 0, 0, 0.28)]),
    "Б": (0.75, [_ln(0.75, 0, 0, 0, 0, 1, 0.42, 1) + _arc(0.42, 0.73, 0.3, 0.27, 90, -90)
                 + _ln(0.42, 0.46, 0, 0.46)]),
    "В": (0.74, [_ln(0, 0, 0.38, 0) + _arc(0.38, 0.24, 0.28, 0.24, -90, 90)
                 + _ln(0.38, 0.48, 0, 0.48),
                 _arc(0.42, 0.74, 0.32, 0.26, -90, 90) + _ln(0.42, 1, 0, 1, 0, 0.48)]),
    "Д": (0.95, [_ln(0.12, 0.82, 0.47, 0, 0.82, 0.82), _ln(0, 0.82, 0.95, 0.82),
                 _ln(0, 0.82, 0, 1), _ln(0.95, 0.82, 0.95, 1)]),
    "И": (0.85, [_ln(0, 0, 0, 1, 0.85, 0, 0.85, 1)]),
    "К": (0.8, [_ln(0, 0, 0, 1), _ln(0, 0.55, 0.8, 0), _ln(0.32, 0.33, 0.8, 1)]),
    "Л": (0.85, [_ln(0, 1, 0.3, 0, 0.85, 0, 0.85, 1)]),
    "П": (0.8, [_ln(0, 1, 0, 0, 0.8, 0, 0.8, 0.7)]),
    "Р": (0.75, [_ln(0, 1, 0, 0, 0.42, 0) + _arc(0.42, 0.27, 0.3, 0.27, -90, 90)
                 + _ln(0.42, 0.54, 0, 0.54)]),
    "С": (1.0, [_arc(0.5, 0.5, 0.5, 0.5, 40, 320, 24)]),
    "Ц": (0.85, [_ln(0, 0, 0, 0.85, 0.85, 0.85, 0.85, 0), _ln(0.85, 0.85, 0.85, 1.08)]),
    "Ч": (0.8, [_ln(0, 0, 0, 0.45, 0.8, 0.45), _ln(0.8, 0, 0.8, 1)]),
    "Ь": (0.72, [_ln(0, 0, 0, 1, 0.4, 1) + _arc(0.4, 0.73, 0.3, 0.27, 90, -90)
                 + _ln(0.4, 0.46, 0, 0.46)]),
    "Я": (0.8, [_ln(0.8, 1, 0.8, 0, 0.38, 0) + _arc(0.38, 0.27, 0.3, 0.27, -90, -270)
                + _ln(0.38, 0.54, 0.8, 0.54), _ln(0.42, 0.54, 0, 1)]),
}


# Решта алфавіту в тому ж стилі (раніше слова з цими літерами падали на звичайний шрифт).
VEC_GLYPHS.update({
    "B": VEC_GLYPHS["В"], "C": VEC_GLYPHS["С"], "K": VEC_GLYPHS["К"], "P": VEC_GLYPHS["Р"],
    "G": (1.0, [_arc(0.5, 0.5, 0.5, 0.5, -40, -320, 24) + _ln(0.883, 0.82, 0.883, 0.55, 0.55, 0.55)]),
    "J": (0.6, [_ln(0.6, 0, 0.6, 0.62) + _arc(0.3, 0.62, 0.3, 0.38, 0, 180, 12)]),
    "L": (0.7, [_ln(0, 0, 0, 1, 0.7, 1)]),
    "Q": (1.0, [_arc(0.5, 0.5, 0.5, 0.5, -60, 262, 28), _ln(0.62, 0.72, 1.0, 1.08)]),
    "V": (0.9, [_ln(0, 0, 0.45, 1, 0.9, 0)]),
    "X": (0.85, [_ln(0, 0, 0.85, 1), _ln(0.85, 0, 0, 1)]),
    "Z": (0.8, [_ln(0, 0, 0.8, 0, 0, 1, 0.8, 1)]),
    " ": (0.4, []),
    "’": (0.04, [_ln(0, 0, 0, 0.28)]),
    "Г": (0.7, [_ln(0, 1, 0, 0, 0.7, 0)]),
    "Ґ": (0.7, [_ln(0, 1, 0, 0.18, 0.62, 0.18, 0.62, 0)]),
    "Ж": (1.1, [_ln(0.55, 0, 0.55, 1), _ln(0, 0, 0.55, 0.5, 0, 1), _ln(1.1, 0, 0.55, 0.5, 1.1, 1)]),
    "З": (0.7, [_arc(0.35, 0.25, 0.35, 0.25, -150, 90, 14) + _arc(0.35, 0.75, 0.35, 0.25, -90, 150, 14)]),
    "Є": (1.0, [_arc(0.5, 0.5, 0.5, 0.5, 40, 320, 24), _ln(0.4, 0.5, 0.92, 0.5)]),
    "Й": (0.85, [_ln(0, 0.22, 0, 1, 0.85, 0.22, 0.85, 1), _ln(0.2, 0, 0.425, 0.1, 0.65, 0)]),
    "Ї": (0.04, [_ln(0, 0.24, 0, 1), _ln(-0.15, 0, -0.15, 0.1), _ln(0.19, 0, 0.19, 0.1)]),
    "Ф": (0.9, [_ln(0.45, 0, 0.45, 1), _arc(0.45, 0.5, 0.4, 0.27, 0, 360, 28)]),
    "Х": (0.85, [_ln(0, 0, 0.85, 1), _ln(0.85, 0, 0, 1)]),
    "Ш": (1.1, [_ln(0, 0, 0, 1, 1.1, 1, 1.1, 0), _ln(0.55, 0, 0.55, 1)]),
    "Щ": (1.1, [_ln(0, 0, 0, 1, 1.1, 1, 1.1, 0), _ln(0.55, 0, 0.55, 1), _ln(1.1, 1, 1.1, 1.12)]),
    "Ю": (1.1, [_ln(0, 0, 0, 1), _ln(0, 0.5, 0.34, 0.5), _arc(0.72, 0.5, 0.38, 0.5, 0, 360, 28)]),
    "Э": (0.8, [_arc(0.4, 0.5, 0.4, 0.5, -140, 140, 22), _ln(0.14, 0.5, 0.8, 0.5)]),
})


def _seg_dist(p, a, b):
    """Відстань від точки p до відрізка ab."""
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    ln = dx * dx + dy * dy
    t = 0.0 if ln == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / ln))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def _stroke_joins(strokes, tol):
    """Кінці штрихів, що впираються в інший штрих (перекладина «А», ніжка «R», «Ш»...).
    З butt-капами там лишаються щілини й «зубці», тож у цих точках ставимо круглу заплатку."""
    out = []
    for i, st in enumerate(strokes):
        for e in (st[0], st[-1]):
            hit = False
            for j, ot in enumerate(strokes):
                if j != i and any(_seg_dist(e, ot[k], ot[k + 1]) < tol for k in range(len(ot) - 1)):
                    hit = True
                    break
            if hit:
                out.append(e)
    return out


def rr_points(x0, y0, x1, y1, r):
    """Точки заокругленого прямокутника — чіткі кути без згладжування Tk."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = (_arc(x1 - r, y0 + r, r, r, -90, 0, 8) + _arc(x1 - r, y1 - r, r, r, 0, 90, 8)
           + _arc(x0 + r, y1 - r, r, r, 90, 180, 8) + _arc(x0 + r, y0 + r, r, r, 180, 270, 8))
    return [c for p in pts for c in p]


def draw_vector_word(cv, word, cx, top, h, fg, shadow, spacing=0.62, outline=None):
    """Слово тонкими лініями з тінню й м'яким краєм. Повертає низ слова.
    У стиках штрихів ставляться круглі заплатки — без щілин і «сходинок»."""
    glyphs = [VEC_GLYPHS[c] for c in word]
    lw = max(2, int(round(h / 12)))
    gap = h * spacing
    total = sum(g[0] * h for g in glyphs) + gap * (len(glyphs) - 1)
    x = cx - total / 2
    lines, joins = [], []
    for wdt, strokes in glyphs:
        abs_strokes = [[(x + px_ * h, top + py * h) for px_, py in st] for st in strokes]
        for st in abs_strokes:
            lines.append([c for p in st for c in p])
        joins.extend(_stroke_joins(abs_strokes, h * 0.03))
        x += wdt * h + gap
    off = max(1, lw // 2)
    halo = mix_hex(fg, shadow, 0.55)

    def layer(fill, extra, d=0, **opts):
        for flat in lines:
            cv.create_line(*[c + d for c in flat], fill=fill, width=lw + extra, **opts)
        r = (lw + extra) / 2
        for px_, py in joins:
            cv.create_oval(px_ + d - r, py + d - r, px_ + d + r, py + d + r, fill=fill, outline="")
    butt = dict(capstyle="butt", joinstyle="miter")
    layer(shadow, 0, off, **butt)                                  # тінь
    if outline:
        layer(outline, 5, 0, capstyle="round", joinstyle="round")  # темний контур
    layer(halo, 2, 0, **butt)                                      # м'який край (замість згладжування)
    layer(fg, 0, 0, **butt)
    return top + h + off + lw


def outline_offsets(size):
    r = 1 if abs(size) < 22 else 2 if abs(size) < 56 else 3
    return [(-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, r), (-r, r), (r, -r)]


def text_ol(cv, x, y, text, font, fill, outline=None, shadow=None, anchor="nw"):
    """Текст із темним контуром і тінню — читається на будь-яких шпалерах."""
    if shadow:
        d = max(2, abs(font[1]) // 18)
        cv.create_text(x + d, y + d, text=text, font=font, fill=shadow, anchor=anchor)
    if outline:
        for dx, dy in outline_offsets(font[1]):
            cv.create_text(x + dx, y + dy, text=text, font=font, fill=outline, anchor=anchor)
    return cv.create_text(x, y, text=text, font=font, fill=fill, anchor=anchor)


def draw_spaced(cv, s, cx, y, font, track, fg, shadow=None, anchor="center", outline=None):
    """Текст із розрідженими літерами (Tk не вміє letter-spacing). Повертає низ рядка."""
    import tkinter.font as tkfont
    f = tkfont.Font(root=cv, font=font)
    ws = [f.measure(ch) for ch in s]
    total = sum(ws) + track * max(0, len(s) - 1)
    x = cx - total / 2 if anchor == "center" else (cx if anchor == "w" else cx - total)
    for ch, w in zip(s, ws):
        if ch.strip() and outline:
            text_ol(cv, x, y, ch, font, fg, outline, shadow)
        elif ch.strip():
            if shadow:
                cv.create_text(x + 2, y + 2, text=ch, font=font, fill=shadow, anchor="nw")
            cv.create_text(x, y, text=ch, font=font, fill=fg, anchor="nw")
        x += w + track
    return y + f.metrics("linespace")


WX_COLORS = {"☀": "#ffd166", "⛅": "#ffe08a", "☁": "#d3dbf6", "≋": "#c8cde0",
             "☂": "#8ecbff", "❄": "#dff3ff", "⚡": "#ffcf4d"}
WIDGET_OUTLINE = "#0a0c18"
FC_CARD_BG = "#151030"


SEASONS = {     # ключ → (українською, англійською, колір-акцент)
    "winter": ("ЗИМА", "WINTER", "#8fd3ff"),
    "spring": ("ВЕСНА", "SPRING", "#ff9ec4"),
    "summer": ("ЛІТО", "SUMMER", "#ffd166"),
    "autumn": ("ОСІНЬ", "AUTUMN", "#ff9a4d"),
}
WX_KIND = {"☀": "sun", "⛅": "partly", "☁": "cloud", "≋": "fog", "☂": "rain", "❄": "snow",
           "⚡": "storm"}
WX_TINT = {"sun": "#ffb84d", "partly": "#ffcf7a", "cloud": "#9fb0e8", "fog": "#aab2cc",
           "rain": "#5aa9ff", "snow": "#bfe6ff", "storm": "#b08bff"}


def season_key(day=None):
    """Пора року за календарним місяцем."""
    m = (day or datetime.date.today()).month
    return ("winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer",
            "autumn", "autumn", "autumn", "winter")[m - 1]


def widget_accent(fg, day=None):
    """Акцент віджетів: колір пори року, трохи наближений до кольору тексту."""
    return mix_hex(SEASONS[season_key(day)][2], fg, 0.18)


def draw_glass_card(cv, x0, y0, x1, y1, r, top, bottom, border, tags=()):
    """Заокруглена картка з вертикальним градієнтом, рамкою та світлою лінією згори."""
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    step = 2
    hgt = max(1, y1 - y0)
    for y in range(y0, y1, step):
        ym = y + step / 2
        if ym < y0 + r:
            dy = y0 + r - ym
        elif ym > y1 - r:
            dy = ym - (y1 - r)
        else:
            dy = 0
        ins = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0
        cv.create_rectangle(x0 + ins, y, x1 - ins, min(y + step, y1), width=0,
                            fill=mix_hex(top, bottom, (y - y0) / hgt), tags=tags)
    cv.create_polygon(rr_points(x0, y0, x1 - 1, y1 - 1, r), fill="", outline=border, width=1,
                      tags=tags)
    cv.create_line(x0 + r, y0 + 1, x1 - r, y0 + 1, fill=mix_hex(top, "#ffffff", 0.22),
                   tags=tags)


def soft_line(cv, x0, y, x1, col, w, shadow=None, outline=None, tags=()):
    """Горизонтальна лінія із заокругленими кінцями (з тінню чи контуром, якщо треба)."""
    if shadow:
        cv.create_line(x0 + 1, y + 1, x1 + 1, y + 1, fill=shadow, width=w, capstyle="round",
                       tags=tags)
    if outline:
        cv.create_line(x0, y, x1, y, fill=outline, width=w + 3, capstyle="round", tags=tags)
    return cv.create_line(x0, y, x1, y, fill=col, width=w, capstyle="round", tags=tags)


def _wx_cloud(cv, cx, cy, s, col):
    for ox, oy, rr in ((-0.22, 0.10, 0.24), (0.04, -0.06, 0.32), (0.30, 0.12, 0.22)):
        cv.create_oval(cx + (ox - rr) * s, cy + (oy - rr) * s, cx + (ox + rr) * s,
                       cy + (oy + rr) * s, fill=col, width=0)
    cv.create_rectangle(cx - 0.22 * s, cy + 0.10 * s, cx + 0.30 * s, cy + 0.34 * s, fill=col,
                        width=0)


def _wx_sun(cv, cx, cy, r, col, lw):
    for i in range(8):
        a = math.radians(i * 45)
        cv.create_line(cx + math.cos(a) * r * 1.45, cy + math.sin(a) * r * 1.45,
                       cx + math.cos(a) * r * 1.95, cy + math.sin(a) * r * 1.95,
                       fill=col, width=lw, capstyle="round")
    cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, width=0)


def draw_wx_icon(cv, kind, cx, cy, s):
    """Значок погоди, намальований фігурами — однаковий на будь-якому комп'ютері."""
    lw = max(2, int(round(s * 0.07)))
    cloud, sun = "#e9eeff", "#ffd166"
    if kind == "sun":
        _wx_sun(cv, cx, cy, s * 0.22, sun, lw)
    elif kind == "partly":
        _wx_sun(cv, cx - s * 0.16, cy - s * 0.14, s * 0.15, sun, lw)
        _wx_cloud(cv, cx + s * 0.06, cy + s * 0.08, s * 0.86, cloud)
    elif kind == "fog":
        for i, (a, b) in enumerate(((-0.34, 0.22), (-0.22, 0.36), (-0.36, 0.14), (-0.16, 0.30))):
            yy = cy + (i - 1.5) * s * 0.19
            cv.create_line(cx + a * s, yy, cx + b * s, yy, fill="#cfd5ea", width=lw,
                           capstyle="round")
    else:
        dark = kind in ("rain", "storm")
        up = 0 if kind == "cloud" else s * 0.12
        _wx_cloud(cv, cx, cy - up, s, "#c3cdf0" if dark else cloud)
        by = cy - up + s * 0.44
        if kind == "rain":
            for ox in (-0.2, 0.04, 0.28):
                cv.create_line(cx + ox * s, by, cx + (ox - 0.07) * s, by + s * 0.2,
                               fill="#7fc4ff", width=lw, capstyle="round")
        elif kind == "snow":
            rr = max(1.5, s * 0.055)
            for ox, oy in ((-0.2, 0.02), (0.05, 0.14), (0.28, 0.02)):
                cv.create_oval(cx + ox * s - rr, by + oy * s - rr, cx + ox * s + rr,
                               by + oy * s + rr, fill="#ffffff", width=0)
        elif kind == "storm":
            pts = ((0.10, -0.10), (-0.10, 0.12), (0.02, 0.12), (-0.06, 0.34), (0.18, 0.04),
                   (0.06, 0.04), (0.16, -0.10))
            cv.create_polygon(*[c for px_, py in pts for c in (cx + px_ * s, by - s * 0.08 + py * s)],
                              fill="#ffd24d", width=0)


def draw_season_icon(cv, key, cx, cy, s, col, outline=None):
    """Маленький значок пори року: сніжинка, квітка, сонце або кленовий листок."""
    lw = max(1, int(round(s / 9)))
    r = s / 2
    if key == "winter":
        segs = []
        for i in range(6):
            a = math.radians(i * 60 + 30)
            ca, sa = math.cos(a), math.sin(a)
            segs.append((cx, cy, cx + ca * r, cy + sa * r))
            bx, by = cx + ca * r * 0.6, cy + sa * r * 0.6
            for d in (-50, 50):
                b = a + math.radians(d)
                segs.append((bx, by, bx + math.cos(b) * r * 0.32, by + math.sin(b) * r * 0.32))
        for fill, extra in (((outline, 3),) if outline else ()) + ((col, 0),):
            for sg in segs:
                cv.create_line(*sg, fill=fill, width=lw + extra, capstyle="round")
    elif key == "spring":
        pr = r * 0.42
        for i in range(5):
            a = math.radians(i * 72 - 90)
            px_, py = cx + math.cos(a) * r * 0.55, cy + math.sin(a) * r * 0.55
            cv.create_oval(px_ - pr, py - pr, px_ + pr, py + pr, fill=col,
                           outline=outline or "", width=1 if outline else 0)
        cv.create_oval(cx - pr * 0.6, cy - pr * 0.6, cx + pr * 0.6, cy + pr * 0.6,
                       fill="#fff3b0", width=0)
    elif key == "summer":
        if outline:
            cv.create_oval(cx - r * 0.5 - 1, cy - r * 0.5 - 1, cx + r * 0.5 + 1, cy + r * 0.5 + 1,
                           fill=outline, width=0)
        _wx_sun(cv, cx, cy, r * 0.44, col, lw)
    else:
        k = r * 0.72
        pts = [c for px_, py in SHAPES["leaf"] for c in (cx + px_ * k, cy + py * k)]
        cv.create_polygon(*pts, fill=col, outline=outline or "", width=1 if outline else 0)



def wmo_info(code):
    """Код погоди Open-Meteo (WMO) → (значок, опис українською)."""
    code = int(code or 0)
    if code == 0:
        return "☀", "ясно"
    if code in (1, 2):
        return "⛅", "мінлива хмарність"
    if code == 3:
        return "☁", "хмарно"
    if code in (45, 48):
        return "≋", "туман"
    if code in (51, 53, 55, 56, 57):
        return "☂", "мряка"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "☂", "дощ" if code < 80 else "зливи"
    if code in (71, 73, 75, 77, 85, 86):
        return "❄", "сніг" if code < 85 else "снігопад"
    if code >= 95:
        return "⚡", "гроза"
    return "☁", "хмарно"


def fmt_temp(v):
    t = int(round(float(v)))
    return f"{t}°" if t == 0 else f"{t:+d}°"


@functools.lru_cache(maxsize=1)
def has_pillow():
    try:
        import PIL.Image  # noqa: F401
        return True
    except Exception:
        return False


def image_to_png(raw, size=None):
    """JPEG/BMP → PNG через вбудований у Windows System.Drawing (коли немає Pillow)."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and not size:
        return raw
    if sys.platform != "win32":
        return None
    import subprocess
    import tempfile
    d = tempfile.mkdtemp(prefix="nimbo_cover_")
    src, dst = os.path.join(d, "in.img"), os.path.join(d, "out.png")
    q_src, q_dst = src.replace("'", "''"), dst.replace("'", "''")   # лапки в імені користувача
    try:
        with open(src, "wb") as f:
            f.write(raw)
        sz = int(size or 0)
        ps = ("Add-Type -AssemblyName System.Drawing; "
              f"$s=[System.Drawing.Image]::FromFile('{q_src}'); "
              "$side=[Math]::Min($s.Width,$s.Height); "
              f"$n={sz}; if($n -le 0){{$n=$side}}; "
              "$b=New-Object System.Drawing.Bitmap($n,$n); "
              "$g=[System.Drawing.Graphics]::FromImage($b); "
              "$g.InterpolationMode='HighQualityBicubic'; "
              "$g.DrawImage($s,(New-Object System.Drawing.Rectangle(0,0,$n,$n)),"
              "[int](($s.Width-$side)/2),[int](($s.Height-$side)/2),$side,$side,"
              "[System.Drawing.GraphicsUnit]::Pixel); "
              f"$b.Save('{q_dst}',[System.Drawing.Imaging.ImageFormat]::Png); "
              "$g.Dispose(); $b.Dispose(); $s.Dispose()")
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                        "-Command", ps], timeout=25, creationflags=0x08000000,
                       startupinfo=si, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(dst, "rb") as f:
            return f.read()
    except Exception:
        return None
    finally:
        for p in (src, dst):
            try:
                os.remove(p)
            except Exception:
                pass
        try:
            os.rmdir(d)
        except Exception:
            pass


_HTTP_OPENER = None
_HTTP_LOCK = threading.Lock()
HTTP_MAX_BYTES = 8_000_000


def http_get(url, timeout=10, retries=1, raw=False):
    """Спільний GET для фонових потоків: один opener (системний проксі), обмеження розміру
    відповіді, одна повторна спроба при тимчасовому збої. Повертає bytes (raw) або JSON."""
    import urllib.request
    import urllib.error
    global _HTTP_OPENER
    with _HTTP_LOCK:
        if _HTTP_OPENER is None:
            _HTTP_OPENER = urllib.request.build_opener()
            _HTTP_OPENER.addheaders = [("User-Agent", "Nimbo")]
        opener = _HTTP_OPENER
    last = None
    for attempt in range(retries + 1):
        try:
            with opener.open(url, timeout=timeout) as r:
                data = r.read(HTTP_MAX_BYTES + 1)
            if len(data) > HTTP_MAX_BYTES:
                raise ValueError("відповідь завелика")
            return data if raw else json.loads(data.decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code < 500 and e.code != 429:       # 4xx — повторювати немає сенсу
                break
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            last = e
        if attempt < retries:
            time.sleep(0.8)
    raise last if last else RuntimeError("http")


MUSIC_SITES = {"YouTube", "YouTube Music", "SoundCloud", "Spotify", "Deezer", "Apple Music",
               "Яндекс Музыка", "Bandcamp", "VLC", "AIMP", "Winamp", "foobar2000"}


def fetch_cover_online(title, artist):
    """Обкладинка з iTunes Search або Deezer (без ключів). Байти JPEG або None."""
    import urllib.parse

    def get(url, raw=False):
        return http_get(url, timeout=10, retries=0, raw=raw)

    t = re.sub(r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|visuali|mv|hd|4k)[^\)\]]*[\)\]]",
               "", title, flags=re.I).strip() or title
    a = "" if artist in MUSIC_SITES else artist
    q = f"{a} {t}".strip()
    if not q:
        return None
    try:
        res = get("https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": q, "entity": "song", "limit": 1})).get("results") or []
        if res and res[0].get("artworkUrl100"):
            return get(res[0]["artworkUrl100"].replace("100x100bb", "300x300bb"), raw=True)
    except Exception:
        pass
    try:
        res = get("https://api.deezer.com/search?" + urllib.parse.urlencode(
            {"q": q, "limit": 1})).get("data") or []
        url = res and ((res[0].get("album") or {}).get("cover_medium"))
        if url:
            return get(url, raw=True)
    except Exception:
        pass
    return None


_GEO_CACHE = {}


def fetch_forecast(city):
    """Погода з Open-Meteo (без ключа): місто → координати → зараз + 4 дні."""
    import urllib.parse

    def get(url):
        return http_get(url, timeout=12, retries=1)

    p = _GEO_CACHE.get(city.lower())               # координати міста не міняються: питаємо раз
    if p is None:
        g = get("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(
            {"name": city, "count": 1, "language": "uk", "format": "json"}))
        found = g.get("results") or []
        if not found:
            raise LookupError("місто не знайдено")
        p = found[0]
        if len(_GEO_CACHE) > 20:
            _GEO_CACHE.clear()
        _GEO_CACHE[city.lower()] = {"latitude": p["latitude"], "longitude": p["longitude"],
                                    "name": p.get("name")}
    w = get("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": p["latitude"], "longitude": p["longitude"],
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "timezone": "auto", "forecast_days": 4, "wind_speed_unit": "ms"}))
    cur, d = w["current"], w["daily"]
    days = []
    for i, day in enumerate(d["time"]):
        days.append((datetime.date.fromisoformat(day), d["weather_code"][i],
                     d["temperature_2m_max"][i], d["temperature_2m_min"][i]))
    hours = []                                       # найближчі 24 години для графіка й попереджень
    try:
        h = w.get("hourly") or {}
        now_t = datetime.datetime.fromisoformat(cur["time"]).replace(minute=0, second=0, microsecond=0)
        for i, ts in enumerate(h.get("time", [])):
            dt = datetime.datetime.fromisoformat(ts)
            if dt < now_t:
                continue
            t_ = h["temperature_2m"][i]
            if t_ is None:
                continue
            pop = (h.get("precipitation_probability") or [None] * (i + 1))[i]
            code = (h.get("weather_code") or [0] * (i + 1))[i]
            hours.append((dt, t_, pop, code or 0))
            if len(hours) >= 24:
                break
    except Exception:
        hours = []
    return {"place": p.get("name") or city, "temp": cur["temperature_2m"],
            "feels": cur["apparent_temperature"], "code": cur["weather_code"],
            "wind": cur["wind_speed_10m"], "days": days, "hours": hours}


RAIN_CODES = (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82)
SNOW_CODES = (71, 73, 75, 77, 85, 86)


def forecast_alerts(fc, lang="uk"):
    """Попередження на найближчі години: [(ключ, текст)]. Дощ, сніг, гроза, ожеледиця, сильний мороз."""
    out = []
    hrs = (fc or {}).get("hours") or []
    if len(hrs) < 2:
        return out
    uk = lang == "uk"
    cur = int(fc.get("code") or 0)

    def first(codes, upto, start=1):
        for i in range(start, min(len(hrs), upto + 1)):
            if int(hrs[i][3]) in codes:
                return i
        return None

    if cur < 95:
        i = first(range(95, 100), 6)
        if i is not None:
            out.append(("storm", ("Гроза через %d год" if uk else "Thunderstorm in %d h") % i))
    if cur not in RAIN_CODES and cur < 95:
        i = first(RAIN_CODES, 6)
        if i is not None:
            out.append(("rain", ("Дощ через %d год" if uk else "Rain in %d h") % i))
    if cur not in SNOW_CODES:
        i = first(SNOW_CODES, 6)
        if i is not None:
            out.append(("snow", ("Сніг через %d год" if uk else "Snow in %d h") % i))
    for i in range(0, min(len(hrs), 13)):          # ожеледиця: крижаний дощ або дощ біля 0°
        c, t_ = int(hrs[i][3]), float(hrs[i][1])
        if c in (56, 57, 66, 67) or (c in RAIN_CODES and -1.0 <= t_ <= 1.0):
            out.append(("ice", ("Ожеледиця о %02d:00" if uk else "Icing at %02d:00") % hrs[i][0].hour))
            break
    cold = min(float(h[1]) for h in hrs[:13])
    if cold <= -15:
        out.append(("frost", ("Сильний мороз до %d°" if uk else "Hard frost down to %d°") % round(cold)))
    return out[:3]


_DATA_DIR = None


def data_dir():
    global _DATA_DIR
    if _DATA_DIR and os.path.isdir(_DATA_DIR):      # шлях не міняється: не чіпаємо диск щоразу
        return _DATA_DIR
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "Nimbo")
    if not os.path.isdir(folder):
        old = os.path.join(base, LEGACY_NAME)
        if os.path.isdir(old):                    # перший запуск після перейменування
            try:
                import shutil
                shutil.copytree(old, folder)
            except Exception:
                pass
    os.makedirs(folder, exist_ok=True)
    _DATA_DIR = folder
    return folder


SETTINGS_FILE = "settings.json"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Nimbo"
LEGACY_RUN_NAME = "Blazey"                    # старий запис автозапуску


def load_settings():
    try:
        with open(os.path.join(data_dir(), SETTINGS_FILE), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data):
    try:
        path = os.path.join(data_dir(), SETTINGS_FILE)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
    except Exception:
        pass


def autostart_command():
    """Команда, якою Windows запустить Nimbo після входу в систему."""
    if getattr(sys, "frozen", False):            # зібраний Nimbo.exe
        return f'"{sys.executable}" --background'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw                                 # без чорного вікна консолі
    return f'"{exe}" "{os.path.abspath(__file__)}" --background'


def get_autostart():
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            for name in (RUN_NAME, LEGACY_RUN_NAME):
                try:
                    winreg.QueryValueEx(k, name)
                    return True
                except FileNotFoundError:
                    continue
        return False
    except Exception:
        return False


def set_autostart(on):
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
            for name in ((LEGACY_RUN_NAME,) if on else (RUN_NAME, LEGACY_RUN_NAME)):
                try:
                    winreg.DeleteValue(k, name)      # старий запис прибираємо
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def is_our_wallpaper(path):
    return bool(path) and os.path.basename(path).lower().startswith("wallpaper_") \
        and ("nimbo" in path.lower() or LEGACY_NAME.lower() in path.lower())


def get_wallpaper():
    """(шлях, стиль, плитка) поточних шпалер Windows."""
    if sys.platform != "win32":
        return None
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.user32.SystemParametersInfoW(0x73, 520, buf, 0)   # SPI_GETDESKWALLPAPER
    style = tile = None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as k:
            style = winreg.QueryValueEx(k, "WallpaperStyle")[0]
            tile = winreg.QueryValueEx(k, "TileWallpaper")[0]
    except Exception:
        pass
    return (buf.value, style, tile)


def set_wallpaper(path, style="10", tile="0"):
    """Ставить шпалери (style 10 — «Заповнення»)."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0,
                            winreg.KEY_SET_VALUE) as k:
            if style is not None:
                winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, str(style))
            if tile is not None:
                winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, str(tile))
    except Exception:
        pass
    try:
        return bool(ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 3))
    except Exception:
        return False


# ---------- малюємо зимовий пейзаж (шпалери й картки), лише чистий Python ----------
def _h2c(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


def _mix(a, b, t):
    if t <= 0:
        return a
    if t >= 1:
        return b
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


_TINT_TABLES = {}


def _tint_table(cv_, a):
    """Таблиця «було → стало» для одного каналу при змішуванні з кольором cv_ з прозорістю a."""
    key = (cv_, a)
    tbl = _TINT_TABLES.get(key)
    if tbl is None:
        if len(_TINT_TABLES) > 4000:
            _TINT_TABLES.clear()
        if a >= 1:
            tbl = bytes([cv_]) * 256
        else:
            tbl = bytes([int(v + (cv_ - v) * a) for v in range(256)])
        _TINT_TABLES[key] = tbl
    return tbl


class Pic:
    """Простий RGB-«полотно»: рядки байтів."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def fill_row(self, y, c):
        self.rows[y][:] = bytes(c) * self.w

    def span(self, y, x0, x1, c):
        """Горизонтальний відрізок із дробовими краями: крайні пікселі змішуються за покриттям,
        тож силуети (ялинки, дахи, пагорби) більше не «сходинками»."""
        y = int(y)
        if y < 0 or y >= self.h:
            return
        xa, xb = max(0.0, float(x0)), min(float(self.w), float(x1))
        if xb - xa <= 0.004:
            return
        i0, i1 = int(xa), int(xb)
        if i0 == i1:                                   # відрізок усередині одного пікселя
            self.blend(i0, y, c, xb - xa)
            return
        if xa > i0:
            self.blend(i0, y, c, 1.0 - (xa - i0))
            i0 += 1
        if i1 > i0:
            self.rows[y][i0 * 3:i1 * 3] = bytes(c) * (i1 - i0)
        if xb > i1 and i1 < self.w:
            self.blend(i1, y, c, xb - i1)

    def span_aa(self, y, x0, x1, c, a=1.0):
        """Рядок із дробовими краями: крайні пікселі змішуються за покриттям — без «сходів»."""
        y = int(y)
        if y < 0 or y >= self.h or x1 <= x0 or a <= 0.004:
            return
        x0, x1 = max(0.0, x0), min(float(self.w), x1)
        if x1 <= x0:
            return
        i0, i1 = int(x0), int(math.ceil(x1))
        if i1 - i0 <= 1:
            self.blend(i0, y, c, (x1 - x0) * a)
            return
        self.blend(i0, y, c, (i0 + 1 - x0) * a)
        self.blend(i1 - 1, y, c, (x1 - (i1 - 1)) * a)
        if i1 - 1 > i0 + 1:
            if a >= 1:
                self.span(y, i0 + 1, i1 - 1, c)
            else:
                self.tint_span(y, i0 + 1, i1 - 1, c, a)

    def soft_ellipse(self, cx, cy, rx, ry, c, a):
        """М'яка плоска тінь/пляма: щільніша в середині, з лагідними краями."""
        if rx <= 0 or ry <= 0:
            return
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            t = 1 - ((y + 0.5 - cy) / ry) ** 2
            if t > 0:
                half = rx * math.sqrt(t)
                self.span_aa(y, cx - half, cx + half, c, a * (0.3 + 0.7 * t ** 0.7))

    def blend(self, x, y, c, a):
        if a <= 0.004 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        r = self.rows[y]
        i = x * 3
        if a >= 1:
            r[i], r[i + 1], r[i + 2] = c
            return
        r[i] = int(r[i] + (c[0] - r[i]) * a)
        r[i + 1] = int(r[i + 1] + (c[1] - r[i + 1]) * a)
        r[i + 2] = int(r[i + 2] + (c[2] - r[i + 2]) * a)

    def tint_span(self, y, x0, x1, c, a):
        """Те саме, що blend(x, y, c, a) для x0 <= x < x1, але одним проходом по рядку:
        для кожного каналу будуємо таблицю «було → стало» і застосовуємо bytes.translate."""
        if a <= 0.004 or y < 0 or y >= self.h:
            return
        x0, x1 = max(0, x0), min(self.w, x1)
        if x1 <= x0:
            return
        row = self.rows[y]
        seg = row[x0 * 3:x1 * 3]
        for ch in range(3):
            seg[ch::3] = seg[ch::3].translate(_tint_table(c[ch], a))
        row[x0 * 3:x1 * 3] = seg

    def glow(self, cx, cy, rad, c, strength):
        rows, w = self.rows, self.w
        c0, c1, c2 = c
        sqrt = math.sqrt
        xa0, xb0 = max(0, int(cx - rad)), min(w, int(cx + rad) + 1)
        if strength <= 0.004:
            return
        dmax = min(1.0, 1 - math.sqrt(0.004 / strength) + 0.003)   # далі alpha <= 0.004 — пропуск
        dmax2 = dmax * dmax
        for y in range(max(0, int(cy - rad)), min(self.h, int(cy + rad) + 1)):
            dy = (y - cy) / rad
            rem = dmax2 - dy * dy
            if rem <= 0:
                continue
            half = rad * sqrt(rem)                       # поза хордою пікселів зі слідом немає
            xa, xb = max(xa0, int(cx - half) - 1), min(xb0, int(cx + half) + 2)
            row = rows[y]
            for x in range(xa, xb):
                ddx = (x - cx) / rad
                d = sqrt(ddx * ddx + dy * dy)
                if d < 1:
                    a = strength * (1 - d) ** 2
                    if a <= 0.004:
                        continue
                    i = x * 3
                    if a >= 1:
                        row[i], row[i + 1], row[i + 2] = c
                    else:
                        row[i] = int(row[i] + (c0 - row[i]) * a)
                        row[i + 1] = int(row[i + 1] + (c1 - row[i + 1]) * a)
                        row[i + 2] = int(row[i + 2] + (c2 - row[i + 2]) * a)

    def disc(self, cx, cy, r, c, a=1.0):
        rows, w = self.rows, self.w
        c0, c1, c2 = c
        lim = r + 0.5
        hypot = math.hypot
        xa0, xb0 = max(0, int(cx - r - 1)), min(w, int(cx + r) + 2)
        for y in range(max(0, int(cy - r - 1)), min(self.h, int(cy + r) + 2)):
            dy = y + 0.5 - cy
            rem = lim * lim - dy * dy
            if rem <= 0:
                continue
            half = math.sqrt(rem)
            xa, xb = max(xa0, int(cx - half) - 1), min(xb0, int(cx + half) + 2)
            row = rows[y]
            xs = range(xa, xb)
            rem_in = (lim - 1) * (lim - 1) - dy * dy
            if lim > 1.0 and rem_in > 0:
                ih = math.sqrt(rem_in) - 1e-6              # тут lim - d >= 1: прозорість стала
                xi0 = max(xa, int(math.ceil(cx - 0.5 - ih)))
                xi1 = min(xb - 1, int(math.floor(cx - 0.5 + ih)))
                if ih > 0 and xi1 - xi0 >= 10:
                    self.tint_span(y, xi0, xi1 + 1, c, a)
                    xs = itertools.chain(range(xa, xi0), range(xi1 + 1, xb))
            for x in xs:
                d = hypot(x + 0.5 - cx, dy)
                if d < lim:
                    al = a * min(1.0, lim - d)
                    if al <= 0.004:
                        continue
                    i = x * 3
                    if al >= 1:
                        row[i], row[i + 1], row[i + 2] = c
                    else:
                        row[i] = int(row[i] + (c0 - row[i]) * al)
                        row[i + 1] = int(row[i + 1] + (c1 - row[i + 1]) * al)
                        row[i + 2] = int(row[i + 2] + (c2 - row[i + 2]) * al)

    def sphere(self, cx, cy, r, lit, shade, bounce, light=(-0.5, -0.65, 0.58)):
        """Об'ємна куля: світло зверху-ліворуч, холодна тінь, відблиск від землі знизу."""
        lx, ly, lz = light
        n = math.sqrt(lx * lx + ly * ly + lz * lz)
        lx, ly, lz = lx / n, ly / n, lz / n
        lim = r + 0.5
        sqrt = math.sqrt
        xa0, xb0 = max(0, int(cx - r - 1)), min(self.w, int(cx + r) + 2)
        for y in range(max(0, int(cy - r - 1)), min(self.h, int(cy + r) + 2)):
            ddy = y + 0.5 - cy
            rem = lim * lim - ddy * ddy
            if rem <= 0:
                continue
            half = sqrt(rem)
            xa, xb = max(xa0, int(cx - half) - 1), min(xb0, int(cx + half) + 2)
            dy = ddy / r
            for x in range(xa, xb):
                dx = (x + 0.5 - cx) / r
                d2 = dx * dx + dy * dy
                a = min(1.0, r + 0.5 - sqrt(d2) * r)
                if a <= 0:
                    continue
                dz = sqrt(1 - d2) if d2 < 1 else 0.0
                k = max(0.0, min(1.0, (dx * lx + dy * ly + dz * lz + 0.2) / 1.2))
                c = _mix(shade, lit, k ** 0.75)
                rim = max(0.0, dx * 0.45 + dy * 0.9) * d2 * d2      # відблиск знизу
                if rim > 0:
                    c = _mix(c, bounce, min(0.55, rim * 0.6))
                self.blend(x, y, c, a)

SNOW_LIT, SNOW_SHADE = (246, 249, 255), (196, 211, 236)
SCENES = {
    # шпалери
    "night":   dict(label="Зимова ніч", sky=("#07102a", "#1b2e62", "#5a6dab"),
                    night=True, ground="snow", trees="pine", lit=True),
    "morning": dict(label="Сніжний ранок", sky=("#6aa3db", "#a8ccee", "#fbe7d4"),
                    ground="snow", trees="pine", lit=False),
    "dusk":    dict(label="Вечірні сутінки", sky=("#1e1a4a", "#7c4f8e", "#ffae84"),
                    sun_low=True, ground="snow", trees="pine", lit=True),
    "aurora":  dict(label="Північне сяйво", sky=("#040a1e", "#0e2047", "#2b4a7c"),
                    night=True, aurora=True, ground="snow", trees="pine", lit=True),
    "noon":    dict(label="Морозний полудень", sky=("#2f7fc4", "#7fc4e8", "#e3f6fb"),
                    ground="snow", trees="pine", lit=False),
    "gold":    dict(label="Золотий захід", sky=("#2d6e8e", "#f2a65a", "#ffe3a3"),
                    sun_low=True, ground="snow", trees="pine", lit=True),
    # лише для карток погоди
    "rain":    dict(sky=("#3f4a5c", "#667385", "#97a3b2"), sun=False, ground="grass",
                    trees="pine", lit=True, green=True),
    "autumn":  dict(label="Золота осінь", sky=("#5a8ed0", "#9cc3ea", "#ffd8a6"), ground="autumn", trees="leaf",
                    foliage=["#e85d04", "#f48c06", "#d00000", "#faa307", "#c75a12"]),
    "sakura":  dict(sky=("#79b4ea", "#b6daf6", "#fde6ef"), ground="grass", trees="leaf",
                    foliage=["#ffb3c8", "#ffc2d4", "#ff9fbd", "#ffd6e3"]),
    "summer":  dict(label="Літній день", sky=("#3f8fdc", "#86c1f0", "#d7eefc"), ground="grass", trees="leaf",
                    foliage=["#3f8f3a", "#4ea345", "#2f7a32", "#5bb04f"]),
}
WALLPAPERS = ["noon", "gold", "summer", "autumn", "night", "morning", "aurora", "dusk"]


def _ellipse_tint(pic, cx, cy, rx, ry, col, a, steps=6):
    """М'яка еліптична пляма (тінь або пляма світла): кілька вкладених еліпсів дають плавний край."""
    if rx < 1 or ry < 0.5 or a <= 0.004:
        return
    for k in range(steps):
        sc = 1.0 - k * 0.8 / steps
        ak = a / steps * 1.5
        rxx, ryy = rx * sc, max(0.6, ry * sc)
        for yy in range(int(cy - ryy) - 1, int(cy + ryy) + 2):
            t = 1 - ((yy + 0.5 - cy) / ryy) ** 2
            if t > 0:
                hw = rxx * math.sqrt(t)
                x0, x1 = int(cx - hw), int(cx + hw) + 1
                if x1 > x0:
                    pic.tint_span(yy, x0, x1, col, ak)


def _ground_shadow(pic, x, base, length, thick, direction, col, a):
    """Падаюча на землю тінь: витягнута від джерела світла."""
    if length < 2:
        return
    _ellipse_tint(pic, x + direction * length * 0.42, base, length * 0.55 + thick, thick, col, a)


def _pine(pic, cx, base, ht, snowy, night, green=False):
    trunk, trunk_l = (58, 36, 24), (92, 62, 42)
    tw = max(1.0, ht * 0.045)
    for y in range(int(base - ht * 0.16), int(base)):
        pic.span(y, cx - tw, cx + tw * 0.1, trunk)
        pic.span(y, cx + tw * 0.1, cx + tw, trunk_l)
    if night:
        dark, light = (14, 38, 40), (24, 58, 58)
    elif green:
        dark, light = (24, 70, 48), (38, 98, 64)
    else:
        dark, light = (22, 64, 56), (36, 92, 78)
    top, tiers, body = base - ht, 4, ht * 0.88
    s_lit = _mix(SNOW_LIT, (150, 170, 215), 0.35) if night else SNOW_LIT
    s_sh = _mix(SNOW_SHADE, (60, 80, 130), 0.4) if night else SNOW_SHADE
    s_mid = _mix(s_sh, s_lit, 0.5)
    sin = math.sin
    fq = min(1.0, 140.0 / max(1.0, ht))              # на великих деревах «лапи» довші, а не частіші
    for y in range(int(top), int(top + body)):
        rel = (y - top) / body
        tier = min(tiers - 1, int(rel * tiers))
        f = rel * tiers - tier
        maxw = ht * 0.33 * (0.42 + 0.58 * (tier + 1) / tiers)
        half = maxw * (f if tier == 0 else 0.22 + 0.78 * f)
        # лапи гілок: нерівний край, помітніший ближче до низу ярусу
        k = (1.0 if tier else 0.4) * (0.03 + 0.11 * f)
        hl = half * (1 - k * (0.5 + 0.5 * sin(y * 1.9 * fq + cx * 0.31)))
        hr = half * (1 - k * (0.5 + 0.5 * sin(y * 2.3 * fq + cx * 0.17 + 1.3)))
        under = f * f * 0.24                          # низ ярусу в тіні верхнього
        dk, md, lt = (_mix(dark, (0, 0, 0), under), _mix(_mix(dark, light, 0.55), (0, 0, 0), under),
                      _mix(light, (0, 0, 0), under * 0.8))
        cap = snowy and f < 0.3
        edge = snowy and not cap and (f > 0.86 or (f > 0.42 and sin(y * 0.9 * fq + cx * 0.7 + tier * 2.1) > 0.55))
        if cap:
            pic.span(y, cx - hl, cx - hl * 0.15, s_sh)
            pic.span(y, cx - hl * 0.15, cx + hr * 0.3, s_mid)
            pic.span(y, cx + hr * 0.3, cx + hr, s_lit)
        else:
            pic.span(y, cx - hl, cx - hl * 0.2, dk)
            pic.span(y, cx - hl * 0.2, cx + hr * 0.35, md)
            pic.span(y, cx + hr * 0.35, cx + hr, lt)
            if edge:                                   # сніг на кінчиках лап
                pic.span(y, cx - hl, cx - hl * 0.58, s_sh)
                pic.span(y, cx + hr * 0.52, cx + hr, s_lit)


def _leafy(pic, cx, base, ht, colors, rnd):
    trunk, trunk_d = (86, 52, 30), (58, 34, 20)
    tw = max(1.0, ht * 0.05)
    ty = base - ht * 0.6
    for y in range(int(ty), int(base)):                       # стовбур, що розширюється до кореня
        f = (y - ty) / max(1.0, base - ty)
        w_ = tw * (0.75 + 0.5 * f ** 2)
        pic.span(y, cx - w_, cx + w_ * 0.15, trunk_d)
        pic.span(y, cx + w_ * 0.15, cx + w_, trunk)
    for sg in (-1, 1):                                        # дві головні гілки
        n_ = max(4, int(ht * 0.16))
        for k in range(n_):
            t = k / n_
            pic.disc(cx + sg * t * ht * 0.12, ty + ht * 0.03 - t * ht * 0.1,
                     max(0.8, tw * 0.6 * (1 - t * 0.55)), trunk)
    balls = []
    for _ in range(10):                                        # кулі розкидані по куполу, а не стовпчиком
        a_, u_ = rnd.uniform(0, math.tau), math.sqrt(rnd.random())
        bx = cx + math.cos(a_) * ht * 0.27 * u_
        by = base - ht * 0.76 + math.sin(a_) * ht * 0.2 * u_
        r = ht * rnd.uniform(0.12, 0.2)
        balls.append((by, bx, r, _h2c(rnd.choice(colors))))
    balls.sort(reverse=True)                                  # знизу вгору: верхні кулі — світліші й поверх
    pic.disc(cx, base - ht * 0.66, ht * 0.25, (20, 40, 30), 0.16)   # ambient-тінь під кроною
    for by, bx, r, c in balls:
        pic.disc(bx + r * 0.1, by + r * 0.14, r, _mix(c, (0, 8, 24), 0.38))
        pic.disc(bx, by, r * 0.96, _mix(c, (0, 0, 0), 0.12))
        pic.disc(bx + r * 0.16, by - r * 0.18, r * 0.76, c)
        pic.disc(bx + r * 0.3, by - r * 0.32, r * 0.36, _mix(c, (255, 255, 255), 0.28))
        for _ in range(3):                                    # окремі «листочки» по краю
            a = rnd.uniform(0, math.tau)
            pic.disc(bx + math.cos(a) * r * 0.98, by + math.sin(a) * r * 0.98, max(0.9, r * 0.09),
                     _mix(c, (255, 255, 255) if math.sin(a) < 0 else (0, 0, 0), 0.18))


def _cabin(pic, x0, base, cw, ch, snowy, lit, night):
    wall, plank, wall_l = (112, 64, 38), (80, 44, 25), (140, 86, 52)
    if night:
        wall, plank, wall_l = (_mix(wall, (20, 20, 50), 0.35), _mix(plank, (10, 10, 30), 0.35),
                               _mix(wall_l, (20, 20, 50), 0.35))
    wt = base - ch
    cx = x0 + cw / 2
    rh, ov = ch * 0.8, cw * 0.1
    step = max(2.0, ch / 7)
    sn_l = _mix(SNOW_LIT, (150, 170, 215), 0.3 if night else 0)
    sn_s = _mix(SNOW_SHADE, (60, 80, 130), 0.35 if night else 0)
    # димар із цегляними швами
    c0, c1 = cx + cw * 0.18, cx + cw * 0.28
    cy0, cy1 = int(wt - rh * 0.85), int(wt - rh * 0.2)
    for y in range(cy0, cy1):
        pic.span(y, c0, (c0 + c1) / 2, (104, 50, 36))
        pic.span(y, (c0 + c1) / 2, c1, (128, 62, 46))
        if (y - cy0) % 3 == 0:
            pic.span(y, c0, c1, (86, 40, 30))
    pic.span(cy0 - 1, c0 - 1, c1 + 1, (70, 34, 26))
    if snowy:
        pic.span(cy0 - 2, c0 - 1, c1 + 1, sn_l)
    # колоди: світла верхня грань, темний шов, торці, що виступають на кутах
    for y in range(int(wt), int(base)):
        ph = (y - wt) % step
        pic.span(y, x0, x0 + cw, plank if ph < max(1, step * 0.18) else (wall_l if ph < step * 0.4 else wall))
    for kk in range(int(ch / step)):
        yc = wt + (kk + 0.5) * step
        for xe in (x0, x0 + cw):
            pic.disc(xe, yc, step * 0.46, plank)
            pic.disc(xe, yc, step * 0.38, wall)
            pic.disc(xe - step * 0.04, yc - step * 0.05, step * 0.16, wall_l)
    roof = (128, 44, 34)
    for y in range(int(wt - rh), int(wt) + 1):
        f = (y - (wt - rh)) / rh
        half = (cw / 2 + ov) * f
        if snowy:
            pic.span(y, cx - half, cx, sn_s)
            pic.span(y, cx, cx + half, sn_l)
        else:
            pic.span(y, cx - half, cx, _mix(roof, (40, 10, 10), 0.18))
            pic.span(y, cx, cx + half, roof)
    if snowy:   # товстий сніг на краю даху + бурульки
        for y in range(int(wt), int(wt + ch * 0.07) + 1):
            pic.span(y, x0 - ov, x0 + cw + ov, sn_l)
        yb = int(wt + ch * 0.07) + 1
        xx = int(x0 - ov * 0.8)
        while xx < x0 + cw + ov * 0.8:
            ln = 1 + (xx * 7) % 4
            for k in range(int(ln * max(1.0, ch * 0.012))):
                pic.blend(xx, yb + k, (222, 238, 252), 0.85 - k * 0.08)
            xx += max(3, int(cw * 0.035))
    pic.tint_span(int(wt + ch * 0.075) + 2, int(x0), int(x0 + cw), (24, 10, 6), 0.34)   # тінь під стріхою
    pic.tint_span(int(wt + ch * 0.075) + 3, int(x0), int(x0 + cw), (24, 10, 6), 0.16)
    # вікна: градієнт скла, рама, хрестовина, підвіконня
    frame, frame_l = (60, 34, 20), (96, 58, 34)
    ww, wh = cw * 0.22, ch * 0.36
    wy = wt + ch * 0.28
    glass_a, glass_b = ((255, 220, 140), (255, 168, 78)) if lit else ((96, 112, 144), (58, 70, 98))
    wxs = (x0 + cw * 0.1, x0 + cw * 0.68)
    for wx in wxs:
        for y in range(int(wy), int(wy + wh)):
            pic.span(y, wx, wx + ww, _mix(glass_a, glass_b, (y - wy) / wh))
        for y in range(int(wy), int(wy + wh)):
            pic.span(y, wx + ww / 2 - 0.6, wx + ww / 2 + 0.6, frame)
            pic.span(y, wx - 0.7, wx + 0.5, frame)
            pic.span(y, wx + ww - 0.5, wx + ww + 0.7, frame)
        pic.span(wy + wh / 2, wx, wx + ww, frame)
        pic.span(wy - 0.7, wx - 0.7, wx + ww + 0.7, frame)
        pic.span(wy + wh, wx - ww * 0.1, wx + ww * 1.1, sn_l if snowy else frame_l)
        pic.span(wy + wh + 1, wx - ww * 0.1, wx + ww * 1.1, sn_s if snowy else frame)
    # двері з филенкою й ручкою
    dx0, dx1, dy0 = x0 + cw * 0.41, x0 + cw * 0.59, wt + ch * 0.3
    for y in range(int(dy0), int(base)):
        pic.span(y, dx0, dx1, (66, 36, 20))
        pic.span(y, dx0, dx0 + 0.9, (96, 56, 32))
    pic.span(dy0 + (base - dy0) * 0.5, dx0, dx1, (48, 26, 14))
    pic.disc(dx1 - (dx1 - dx0) * 0.2, dy0 + (base - dy0) * 0.58, max(0.8, cw * 0.008), (232, 190, 110))
    if snowy:   # замет біля фундаменту
        hh = max(2.0, ch * 0.1)
        hw0 = cw / 2 + ov * 0.7
        for k in range(int(hh)):
            hw = hw0 * math.sqrt(max(0.0, 1 - (k / hh) ** 2.2))
            pic.span(base - k, cx - hw, cx - hw * 0.1, sn_s)
            pic.span(base - k, cx - hw * 0.1, cx + hw * 0.35, _mix(sn_s, sn_l, 0.55))
            pic.span(base - k, cx + hw * 0.35, cx + hw, sn_l)
    if lit:
        for wx in wxs:
            pic.glow(wx + ww / 2, wy + wh / 2, ch * 0.9, (255, 170, 80), 0.35)
            _ellipse_tint(pic, wx + ww / 2, base + ch * 0.06, ww * 1.5, ch * 0.07, (255, 190, 110), 0.14)
        pic.glow(cx, base + ch * 0.15, cw * 0.75, (255, 180, 100), 0.22)
    # дим
    for i in range(5):
        pic.glow(cx + cw * 0.23 + i * cw * 0.05, wt - rh * 0.95 - i * ch * 0.22,
                 ch * (0.14 + i * 0.05), (210, 214, 228), 0.18 - i * 0.025)


CLOUDS = {"noon": (3, (255, 255, 255), 0.6), "gold": (4, (255, 214, 160), 0.55),
          "morning": (5, (255, 251, 246), 0.55), "dusk": (4, (255, 190, 168), 0.5),
          "rain": (11, (84, 94, 108), 0.75), "autumn": (4, (255, 248, 236), 0.55),
          "sakura": (3, (255, 255, 255), 0.6), "summer": (5, (255, 255, 255), 0.6)}


def _cloud(pic, cx, cy, s, col, a):
    shade = _mix(col, (120, 140, 175), 0.35)
    puffs = [(-1.6, 0.25, 0.65), (-0.8, -0.15, 0.85), (0.1, -0.45, 1.0), (1.0, -0.1, 0.8),
             (1.7, 0.2, 0.6), (0.0, 0.2, 0.9)]
    pic.glow(cx, cy, s * 3.3, col, a * 0.3)
    for dx, dy, r in puffs:
        pic.disc(cx + dx * s, cy + dy * s + s * 0.16, r * s, shade, a * 0.55)
    for dx, dy, r in puffs:
        pic.disc(cx + dx * s, cy + dy * s, r * s, col, a)
    hi = _mix(col, (255, 255, 255), 0.6)                               # верхні відблиски
    for dx, dy, r in puffs[1:4]:
        pic.disc(cx + (dx + 0.12) * s, cy + (dy - 0.2) * s, r * s * 0.66, hi, a * 0.45)


def _lamp(pic, x, base, ht, lit):
    pw = max(1.0, ht * 0.025)
    dark, dark_l = (34, 38, 48), (74, 82, 98)
    top_y = base - ht
    if lit:                                                   # пляма світла на снігу
        _ellipse_tint(pic, x, base + ht * 0.02, ht * 0.85, ht * 0.07, (255, 196, 110), 0.18)
    for y in range(int(base - ht * 0.07), int(base)):         # цоколь
        pic.span(y, x - pw * 2.1, x + pw * 2.1, dark)
    for y in range(int(top_y), int(base)):                    # стовп з відблиском
        pic.span(y, x - pw, x + pw * 0.2, dark)
        pic.span(y, x + pw * 0.2, x + pw, dark_l)
    lw_ = pw * 2.7
    g0, g1 = top_y - ht * 0.075, top_y + ht * 0.012           # скляний плафон
    cap_h = ht * 0.045
    if lit:
        pic.glow(x, (g0 + g1) / 2, ht * 1.4, (255, 190, 100), 0.5)
    glass = (255, 226, 160) if lit else (214, 222, 236)
    for y in range(int(g0), int(g1) + 1):
        pic.span(y, x - lw_ * 0.72, x + lw_ * 0.72, _mix(glass, (255, 255, 255), 0.35) if y < g0 + (g1 - g0) * 0.4 else glass)
        pic.span(y, x - lw_ * 0.72, x - lw_ * 0.5, dark)
        pic.span(y, x + lw_ * 0.5, x + lw_ * 0.72, dark)
    pic.span(g1 + 1, x - lw_ * 0.9, x + lw_ * 0.9, dark)
    for y in range(int(g0 - cap_h), int(g0) + 1):             # ковпак
        f = (y - (g0 - cap_h)) / cap_h
        half = lw_ * (0.25 + 0.85 * f)
        pic.span(y, x - half, x + half, dark)
    pic.span(g0 - cap_h - 1, x - lw_ * 0.35, x + lw_ * 0.35, (236, 244, 255) if lit or True else dark)   # шапка снігу
    if lit:
        pic.disc(x, (g0 + g1) / 2 + ht * 0.005, max(1.1, pw * 1.15), (255, 246, 214))


def _snowman(pic, x, base, h, night):
    lit_c, shade_c, bounce = (253, 254, 255), (166, 186, 224), (206, 222, 250)
    if night:
        lit_c, shade_c = _mix(lit_c, (150, 170, 215), 0.4), _mix(shade_c, (50, 65, 120), 0.5)
        bounce = _mix(bounce, (90, 110, 170), 0.5)
    r1, r2, r3 = h * 0.036, h * 0.026, h * 0.019
    y1 = base - r1
    y2 = y1 - r1 * 0.82 - r2 * 0.82
    y3 = y2 - r2 * 0.8 - r3 * 0.8
    sh = max(2, int(r1 * 0.3))
    LT = (0.5, -0.65, 0.58)                                       # світло праворуч-зверху
    pic.soft_ellipse(x - r1 * 0.75, base - sh * 0.1, r1 * 1.75, max(1.5, sh * 0.8),
                     (36, 52, 104) if night else (84, 104, 158), 0.34)    # тінь падає вліво
    dark = _mix(shade_c, (60, 80, 130), 0.45)
    ink = (30, 34, 44)

    def ellipse(cx, cy, rx, ry, c, a=1.0):
        for yy in range(int(cy - ry) - 1, int(cy + ry) + 2):
            t = 1 - ((yy + 0.5 - cy) / ry) ** 2
            if t > 0:
                hw = rx * math.sqrt(t)
                for xx in range(int(cx - hw), int(cx + hw) + 1):
                    pic.blend(xx, yy, c, a)

    pic.sphere(x, y1, r1, lit_c, shade_c, bounce, light=LT)
    ellipse(x, base - r1 * 0.04, r1 * 1.08, r1 * 0.17, _mix(lit_c, shade_c, 0.3), 0.95)   # ямка снігу
    ellipse(x + r1 * 0.2, base - r1 * 0.1, r1 * 0.7, r1 * 0.08, lit_c, 0.7)
    ellipse(x, base - r1 * 0.1, r1 * 1.3, r1 * 0.2, _mix(shade_c, lit_c, 0.55), 0.85)   # замет навколо основи
    ellipse(x + r1 * 0.15, base - r1 * 0.17, r1 * 1.0, r1 * 0.13, lit_c, 0.7)
    ellipse(x, y1 - r1 * 0.97, r2 * 0.62, r2 * 0.2, dark, 0.7)          # тінь від середньої
    pic.sphere(x, y2, r2, lit_c, shade_c, bounce, light=LT)
    ellipse(x, y2 - r2 * 0.97, r3 * 0.62, r3 * 0.2, dark, 0.7)          # тінь від голови
    pic.sphere(x, y3, r3, lit_c, shade_c, bounce, light=LT)

    # руки-гілки: вигнуті, потовщені, з пальцями-гілочками
    arm, arm_d, arm_l = (92, 58, 32), (56, 34, 18), (140, 96, 56)
    aw = max(0.9, h * 0.0026)

    def stroke(p0, p1, p2, w0, w1, n=22):
        for i in range(n + 1):
            t = i / n
            px = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            py = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            w = w0 + (w1 - w0) * t
            pic.disc(px + 0.4, py + 0.7, w, arm_d)
            pic.disc(px, py, w * 0.9, arm)
            pic.disc(px + w * 0.2, py - w * 0.3, w * 0.35, arm_l, 0.8)
    for sg in (-1, 1):
        p0 = (x + sg * r2 * 0.7, y2 + r2 * 0.05)
        p1 = (x + sg * r2 * 1.85, y2 + r2 * 0.1)
        p2 = (x + sg * r2 * 2.45, y2 - r2 * 1.05)
        stroke(p0, p1, p2, aw * 1.15, aw * 0.8)
        for ang, ln in ((-58, 0.5), (-8, 0.42), (-100, 0.34)):
            a = math.radians(ang if sg > 0 else 180 - ang)
            stroke(p2, (p2[0] + math.cos(a) * r2 * ln * 0.55, p2[1] + math.sin(a) * r2 * ln * 0.55),
                   (p2[0] + math.cos(a) * r2 * ln, p2[1] + math.sin(a) * r2 * ln),
                   aw * 0.6, aw * 0.35, 8)

    # шарф: смуга з тінню й смужками + кінець, що звисає
    sc, scd, scl = (214, 40, 40), (150, 22, 30), (240, 96, 90)
    yj = y2 - r2 * 0.83
    tb = max(1.6, r2 * 0.3)
    wd = r2 * 0.66
    N = max(12, int(wd * 2.4))
    for i in range(N + 1):
        u = i / N * 2 - 1
        px, py = x + u * wd, yj + r3 * 0.22 * (1 - u * u)
        pic.disc(px, py + tb * 0.28, tb * 0.52, scd)
        pic.disc(px, py, tb * 0.5, sc)
        pic.disc(px - tb * 0.05, py - tb * 0.24, tb * 0.2, scl, 0.8)
    tl, tw = r2 * 0.95, r2 * 0.34
    for k in range(int(tl)):
        x0 = x + r2 * 0.16 + k * 0.05
        c = scd if (tl * 0.42 < k < tl * 0.55) else sc
        pic.span(yj + tb * 0.3 + k, x0, x0 + tw, c)
        pic.blend(int(x0), int(yj + tb * 0.3 + k), scd, 0.8)
    for j in range(4):                                               # бахрома
        fx = x + r2 * 0.18 + tw * (j + 0.5) / 4 + tl * 0.05
        for k in range(max(1, int(r2 * 0.16))):
            pic.blend(int(fx), int(yj + tb * 0.3 + tl + k), scd, 0.95)

    # обличчя: очі з блиском, рум'янець, усмішка з вугликів, морквина
    for ex in (-0.4, 0.4):
        pic.disc(x + ex * r3, y3 - r3 * 0.22, max(0.7, r3 * 0.14), ink)
        pic.disc(x + ex * r3 + r3 * 0.04, y3 - r3 * 0.27, max(0.35, r3 * 0.05), (255, 255, 255))
        pic.disc(x + ex * r3 * 1.55, y3 + r3 * 0.2, r3 * 0.17, (255, 150, 160), 0.45)
    for i in range(5):
        a = math.radians(32 + i * 29)
        pic.disc(x + r3 * 0.05 + math.cos(a) * r3 * 0.52, y3 + r3 * 0.08 + math.sin(a) * r3 * 0.5,
                 max(0.5, r3 * 0.075), ink)
    nl = int(max(4, r3 * 0.9))
    for i in range(nl):
        t = i / nl
        rad = max(0.5, r3 * 0.17 * (1 - t * 0.85))
        px, py = x + r3 * 0.05 + t * r3 * 0.95, y3 + r3 * 0.1 + t * r3 * 0.05
        pic.disc(px, py + rad * 0.3, rad, (214, 98, 8))
        pic.disc(px, py - rad * 0.1, rad * 0.8, (255, 150, 44))
    for k in range(3):                                               # ґудзики з блиском
        by = y2 - r2 * 0.05 + k * r2 * 0.4
        pic.disc(x, by, max(0.7, r2 * 0.1), ink)
        pic.disc(x + r2 * 0.03, by - r2 * 0.035, max(0.3, r2 * 0.035), (150, 158, 180))

    # циліндр з відблиском і червоною стрічкою
    hat, hat_l = (22, 22, 29), (62, 62, 74)
    by_ = y3 - r3 * 0.85
    ellipse(x, by_, r3 * 1.2, max(1.0, r3 * 0.2), hat)
    for yy in range(int(y3 - r3 * 1.85), int(by_)):
        pic.span(yy, x - r3 * 0.7, x + r3 * 0.7, hat)
        pic.span(yy, x + r3 * 0.38, x + r3 * 0.55, hat_l)
    ellipse(x, y3 - r3 * 1.85, r3 * 0.7, max(0.8, r3 * 0.14), (40, 40, 50))
    for yy in range(int(y3 - r3 * 1.22), int(y3 - r3 * 0.98)):
        pic.span(yy, x - r3 * 0.7, x + r3 * 0.7, (200, 40, 40))
    ellipse(x - r3 * 0.05, y3 - r3 * 1.87, r3 * 0.6, max(0.6, r3 * 0.1), lit_c, 0.9)     # сніг на циліндрі


def _tree_lights(pic, bx, base, ht):
    cols = [(255, 90, 80), (255, 214, 90), (110, 200, 255), (140, 255, 160)]
    top = base - ht
    n = max(6, int(ht / 14))
    for k in range(n):
        rel = 0.15 + 0.8 * k / n
        yy = top + ht * 0.88 * rel
        half = ht * 0.3 * (0.15 + 0.85 * rel) * 0.8
        xx = bx + math.sin(k * 2.4) * half
        c = cols[k % 4]
        pic.glow(xx, yy, max(2.0, ht * 0.045), c, 0.55)
        pic.disc(xx, yy, max(0.7, ht * 0.007), c)


def _falling(pic, rnd, key, w, h):
    s = max(0.6, h / 720)
    if key == "rain":
        for _ in range(w * h // 1400):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            ln = int(h * 0.05 * rnd.uniform(0.6, 1.2))
            for t in range(ln):
                pic.blend(int(x + t * 0.22), int(y + t), (205, 220, 240), 0.38 * t / ln)
        return
    if key in ("sakura", "autumn"):
        cols = ([(255, 196, 214), (255, 214, 227), (255, 170, 197)] if key == "sakura"
                else [(232, 93, 4), (244, 140, 6), (208, 0, 0), (250, 163, 7)])
        for _ in range(w * h // 5000):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.95)
            r = max(0.8, rnd.uniform(1.4, 3.0) * s)
            c = rnd.choice(cols)
            pic.disc(x, y, r, c, 0.9)
            pic.disc(x + r * 0.7, y - r * 0.3, r * 0.7, c, 0.8)
        return
    if key in ("night", "morning", "dusk", "aurora", "noon", "gold"):
        night = SCENES[key].get("night", False)
        col = (225, 236, 255) if night else (255, 255, 255)
        for _ in range(w * h // 2200):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.97)
            pic.disc(x, y, max(0.6, rnd.uniform(0.7, 1.5) * s), col, rnd.uniform(0.5, 0.9))
        for _ in range(max(2, w * h // 24000)):                 # великі «розфокусовані»
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            pic.disc(x, y, rnd.uniform(2.4, 4.2) * s, col, 0.28)


def _vignette(pic, strength):
    h, w = pic.h, pic.w
    cache = {}

    def tbl_for(f):
        tbl = cache.get(f)
        if tbl is None:
            tbl = cache[f] = bytes(int(i * f) for i in range(256))
        return tbl
    for y in range(h):
        u = y / h
        f = 1.0
        if u < 0.16:
            f = 1 - strength * (1 - u / 0.16) ** 1.5
        elif u > 0.9:
            f = 1 - strength * 0.7 * ((u - 0.9) / 0.1) ** 1.5
        f = round(f, 3)
        if f < 0.997:
            pic.rows[y][:] = pic.rows[y].translate(tbl_for(f))
    # боки: лагідне затемнення країв, без смуг (24 тонкі кроки по ~1 %)
    bands, edge_w = 24, max(2, int(w * 0.12))
    for b in range(bands):
        x0, x1 = int(b * edge_w / bands), int((b + 1) * edge_w / bands)
        if x1 <= x0:
            continue
        f = round(1 - strength * 0.55 * (1 - (b + 0.5) / bands) ** 2, 3)
        tbl = tbl_for(f)
        for y in range(h):
            row = pic.rows[y]
            row[x0 * 3:x1 * 3] = row[x0 * 3:x1 * 3].translate(tbl)
            row[(w - x1) * 3:(w - x0) * 3] = row[(w - x1) * 3:(w - x0) * 3].translate(tbl)


def paint_scene(w, h, key, seed=3):
    p = SCENES[key]
    rnd = random.Random(seed)
    rnd2 = random.Random(seed + 11)       # окремо для прикрас, щоб решта лишалась як була
    pic = Pic(w, h)
    # Розміри предметів і частота «хвиль» (гори, сяйво, пагорби) рахуються від кадру 16:9,
    # а не від усієї ширини. Тоді широка картинка (обкладинка) — це просто ширший краєвид,
    # а не розтягнутий: хатинка й гори не сплюснуті. Для кадрів до 16:9 нічого не змінюється.
    ws = min(float(w), h * 16 / 9)
    top, mid, hor = (_h2c(c) for c in p["sky"])
    hz = int(h * 0.64)                 # дальній берег озера
    sky = []
    for y in range(h):
        t = min(1.0, y / hz)
        c = _mix(top, mid, t / 0.55) if t < 0.55 else _mix(mid, hor, (t - 0.55) / 0.45)
        sky.append(c)
        pic.fill_row(y, c)
    night = p.get("night", False)
    snowy = p.get("ground", "snow") == "snow"

    if p.get("aurora"):
        g1, g2 = (77, 255, 176), (150, 90, 255)
        for x in range(w):
            u = x / ws
            base = h * (0.31 + 0.07 * math.sin(u * 5.5 + 0.8) + 0.03 * math.sin(u * 15 + 2))
            ht = h * (0.17 + 0.05 * math.sin(u * 9 + 1))
            streak = 0.45 + 0.55 * math.sin(u * 70 + 3 * math.sin(u * 11)) ** 2
            rows_ = pic.rows
            i3 = x * 3
            for y in range(max(0, int(base - ht)), min(h, int(base))):
                k = min(1.0, (base - y) / ht)
                al = 0.6 * streak * (1 - k) ** 1.4
                if al <= 0.004:
                    continue
                t_ = k * 1.2
                if t_ <= 0:
                    q0, q1, q2 = g1
                elif t_ >= 1:
                    q0, q1, q2 = g2
                else:
                    q0 = int(g1[0] + (g2[0] - g1[0]) * t_)
                    q1 = int(g1[1] + (g2[1] - g1[1]) * t_)
                    q2 = int(g1[2] + (g2[2] - g1[2]) * t_)
                r_ = rows_[y]
                if al >= 1:
                    r_[i3], r_[i3 + 1], r_[i3 + 2] = q0, q1, q2
                else:
                    r_[i3] = int(r_[i3] + (q0 - r_[i3]) * al)
                    r_[i3 + 1] = int(r_[i3 + 1] + (q1 - r_[i3 + 1]) * al)
                    r_[i3 + 2] = int(r_[i3 + 2] + (q2 - r_[i3 + 2]) * al)
    if night:
        for _ in range(w * h // 700):
            x, y = rnd.randrange(w), rnd.randrange(int(hz * 0.85))
            b = rnd.random()
            pic.blend(x, y, (255, 255, 255), 0.25 + 0.75 * b ** 3)
            if b > 0.985 and w > 400:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    pic.blend(x + dx, y + dy, (220, 230, 255), 0.5)
        mx, my, mr = w * 0.84, h * 0.15, h * 0.07
        pic.glow(mx, my, mr * 5, (170, 190, 255), 0.3)
        pic.disc(mx, my, mr, (255, 246, 222))
        for ox, oy, rr in ((-0.3, -0.2, 0.22), (0.25, 0.15, 0.16), (-0.05, 0.4, 0.12)):
            pic.disc(mx + ox * mr, my + oy * mr, rr * mr, (236, 224, 196), 0.6)
    elif p.get("sun", True):
        mx, my, mr = w * 0.8, h * (0.5 if p.get("sun_low") else 0.2), h * 0.06
        pic.glow(mx, my, mr * 7, (255, 220, 160), 0.45)
        pic.disc(mx, my, mr, (255, 244, 205))
    else:
        mx, my, mr = w * 0.8, h * 0.2, h * 0.06
    cl = CLOUDS.get(key)
    if cl and not night:
        cnt, ccol, ca = cl
        heavy = key == "rain"
        for _ in range(cnt):
            _cloud(pic, rnd2.uniform(-0.05, 1.05) * w,
                   rnd2.uniform(0.06, 0.38 if heavy else 0.27) * h,
                   h * rnd2.uniform(0.06, 0.11) if heavy else h * rnd2.uniform(0.032, 0.062),
                   ccol, ca)

    # гори
    def tri(v):
        v = v % 1.0
        return 1 - 2 * abs(v - 0.5)

    far = [hz - h * (0.1 + 0.13 * tri(x / ws * 2.6 + 0.15) ** 1.3 + 0.06 * tri(x / ws * 6.1 + 0.4)
                     + 0.02 * tri(x / ws * 17 + 0.3) + 0.006 * tri(x / ws * 53))
           for x in range(w + 1)]
    near = [hz - h * (0.03 + 0.06 * tri(x / ws * 4.3 + 0.7) ** 1.2 + 0.02 * tri(x / ws * 11 + 0.1)
                      + 0.005 * tri(x / ws * 41)) for x in range(w + 1)]
    fcol = _mix(mid, (30, 40, 70) if night else (88, 108, 150), 0.55)
    ncol = _mix(fcol, (16, 26, 40) if night else (52, 70, 98), 0.5)
    cap_l = _mix(SNOW_LIT, (120, 140, 200), 0.45) if night else _mix(SNOW_LIT, hor, 0.2)
    cap_s = _mix(SNOW_SHADE, (40, 55, 100), 0.5) if night else _mix(SNOW_SHADE, mid, 0.25)
    for ridge, col, capk in ((far, fcol, 1.0), (near, ncol, 0.7)):
        body_l = _mix(col, (255, 255, 255), 0.16)
        dx = max(1, int(ws) // 70)
        raw = [(ridge[min(w, x + dx)] - ridge[max(0, x - dx)]) / (2 * dx) * ws / h
               for x in range(w)]
        kw = max(2, int(ws) // 90)
        pre = [0.0]
        for v in raw:
            pre.append(pre[-1] + v)
        for x in range(w):
            a0, a1 = max(0, x - kw), min(w, x + kw + 1)
            slope = (pre[a1] - pre[a0]) / (a1 - a0)
            s = max(0.0, min(1.0, 0.5 + slope * 1.2))       # 1 — схил до місяця
            body = _mix(col, body_l, s)
            capc = _mix(cap_s, cap_l, s)
            ytop = ridge[x]
            depth = max(1.0, hz - ytop)
            cap = ((hz - ytop - h * 0.11) * 0.45 + h * 0.008 * math.sin(x / ws * 140)) * capk \
                if snowy else -1
            rows_ = pic.rows
            i3 = x * 3
            b0, b1, b2 = body
            k0, k1, k2 = col
            h0, h1, h2 = hor
            frac_a = 1 - ytop % 1
            for y in range(max(0, int(ytop)), hz):
                d = y - ytop
                if d < cap:
                    c0, c1, c2 = capc
                else:
                    t_ = min(1.0, d / depth * 1.3) * 0.85
                    if t_ <= 0:
                        c0, c1, c2 = b0, b1, b2
                    else:
                        c0 = int(b0 + (k0 - b0) * t_)
                        c1 = int(b1 + (k1 - b1) * t_)
                        c2 = int(b2 + (k2 - b2) * t_)
                t2 = 0.5 * d / depth
                if t2 > 0:
                    c0 = int(c0 + (h0 - c0) * t2)
                    c1 = int(c1 + (h1 - c1) * t2)
                    c2 = int(c2 + (h2 - c2) * t2)
                al = 1.0 if d >= 1 else frac_a
                if al <= 0.004:
                    continue
                r_ = rows_[y]
                if al >= 1:
                    r_[i3], r_[i3 + 1], r_[i3 + 2] = c0, c1, c2
                else:
                    r_[i3] = int(r_[i3] + (c0 - r_[i3]) * al)
                    r_[i3 + 1] = int(r_[i3 + 1] + (c1 - r_[i3 + 1]) * al)
                    r_[i3 + 2] = int(r_[i3 + 2] + (c2 - r_[i3 + 2]) * al)

    mist = _mix(mid, (90, 110, 170), 0.5) if night else _mix(hor, (255, 255, 255), 0.3)
    band = max(3, int(h * 0.09))
    for y in range(hz - band, hz):
        a = 0.4 * ((y - (hz - band)) / band) ** 1.6
        pic.tint_span(y, 0, w, mist, a)

    # озеро з відображенням
    lake = _mix((150, 172, 205), (40, 52, 80), 0.6) if night else (150, 175, 205)
    for y in range(hz, h):
        ry = max(0, int(hz - (y - hz) * 1.4))
        c = _mix(sky[ry], (10, 14, 30), 0.3)
        if snowy:
            c = _mix(c, lake, 0.3)
        pic.fill_row(y, c)
        span_w = mr * (0.5 + (y - hz) / h * 4)
        row_ = pic.rows[y]
        sy_ = y * 1.3
        for x in range(max(0, int(mx - span_w)), min(w, int(mx + span_w))):
            a = (1 - abs(x - mx) / span_w) * (0.5 + 0.5 * math.sin(sy_ + x * 0.07))
            al = 0.45 * a
            if al <= 0.004:
                continue
            i3 = x * 3
            if al >= 1:
                row_[i3], row_[i3 + 1], row_[i3 + 2] = 255, 240, 210
            else:
                row_[i3] = int(row_[i3] + (255 - row_[i3]) * al)
                row_[i3 + 1] = int(row_[i3 + 1] + (240 - row_[i3 + 1]) * al)
                row_[i3 + 2] = int(row_[i3 + 2] + (210 - row_[i3 + 2]) * al)
    for x in range(w):                     # гори відбиваються в озері
        depth = int(min((hz - far[x]) * 0.4, h * 0.12))
        rows_ = pic.rows
        i3 = x * 3
        f0, f1, f2 = fcol
        sx_ = x * 0.02
        for d in range(depth):
            y = hz + d
            if y >= h:
                break
            al = 0.34 * (1 - d / depth) * (0.7 + 0.3 * math.sin(d * 0.9 + sx_))
            if al <= 0.004:
                continue
            r_ = rows_[y]
            if al >= 1:
                r_[i3], r_[i3 + 1], r_[i3 + 2] = fcol
            else:
                r_[i3] = int(r_[i3] + (f0 - r_[i3]) * al)
                r_[i3 + 1] = int(r_[i3 + 1] + (f1 - r_[i3 + 1]) * al)
                r_[i3 + 2] = int(r_[i3 + 2] + (f2 - r_[i3 + 2]) * al)
    rip = (150, 170, 230) if night else (255, 255, 255)
    for _ in range(w * max(1, h - hz) // 1500):          # брижі
        ry = rnd2.randint(hz + 1, h - 1)
        rx = rnd2.uniform(0, w)
        ln = ws * rnd2.uniform(0.01, 0.045) * (0.4 + (ry - hz) / max(1, h - hz))
        for xx in range(int(rx), int(rx + ln)):
            pic.blend(xx, ry, rip, 0.11)
    # ліс на дальньому березі: два плани ялинок із повітряною перспективою та зубчастими лапами
    tl = _mix(ncol, (0, 0, 0), 0.45)
    for kk, lcol in ((1.3, _mix(tl, mist, 0.42)), (0.9, tl)):
        x = rnd.uniform(0, 3)
        while x < w:
            ht = h * rnd.uniform(0.018, 0.045) * kk
            tip = hz - ht
            for y in range(int(tip), hz + 1):
                half = ht * 0.28 * (y - tip) / ht * (0.78 + 0.22 * ((int(y) * 5 + int(x)) % 3) / 2)
                pic.span(y, x - half, x + half + 0.5, lcol)
            x += max(1.5, ws * rnd.uniform(0.004, 0.01))
    pic.tint_span(hz, 0, w, (10, 16, 30) if night else (60, 80, 110), 0.18)     # лінія берега

    # передній сніг / трава
    gy = []
    for x in range(w):
        u, ur = x / ws, (w - x) / ws        # відстань від лівого й від правого краю
        g = h * 0.87 + h * 0.022 * math.sin(u * 4.2 + 1) + h * 0.012 * math.sin(u * 13 + 0.5)
        g -= h * 0.17 * max(0.0, 1 - u / 0.4) ** 1.2
        g -= h * 0.12 * max(0.0, 1 - ur / 0.3) ** 1.3
        gy.append(g)
    kind = p.get("ground", "snow")
    if kind == "snow":
        ga, gb = (SNOW_LIT, (176, 194, 226))
        if night:
            ga, gb = _mix(ga, (130, 150, 210), 0.4), _mix(gb, (40, 55, 105), 0.55)
    elif kind == "autumn":
        ga, gb = (176, 112, 50), (98, 58, 28)
    else:
        ga, gb = (104, 150, 72), (48, 84, 40)
    snow_ground = kind == "snow"
    a0_, a1_, a2_ = ga
    g0_, g1_, g2_ = gb
    rows_ = pic.rows
    sin_ = math.sin
    for x in range(w):
        g = gy[x]
        i3 = x * 3
        span_h = max(1.0, h - g)
        xk = x / ws * 22
        frac_a = 1 - (g % 1)
        for y in range(max(0, int(g)), h):
            t = (y - g) / span_h
            if t <= 0:
                c0, c1, c2 = a0_, a1_, a2_
            elif t >= 1:
                c0, c1, c2 = g0_, g1_, g2_
            else:
                c0 = int(a0_ + (g0_ - a0_) * t)
                c1 = int(a1_ + (g1_ - a1_) * t)
                c2 = int(a2_ + (g2_ - a2_) * t)
            if snow_ground:
                t3 = 0.12 * (0.5 + 0.5 * sin_(xk + t * 9))
                if t3 > 0:
                    c0 = int(c0 + (g0_ - c0) * t3)
                    c1 = int(c1 + (g1_ - c1) * t3)
                    c2 = int(c2 + (g2_ - c2) * t3)
            al = 1.0 if y > g else frac_a
            if al <= 0.004:
                continue
            r_ = rows_[y]
            if al >= 1:
                r_[i3], r_[i3 + 1], r_[i3 + 2] = c0, c1, c2
            else:
                r_[i3] = int(r_[i3] + (c0 - r_[i3]) * al)
                r_[i3 + 1] = int(r_[i3 + 1] + (c1 - r_[i3 + 1]) * al)
                r_[i3 + 2] = int(r_[i3 + 2] + (c2 - r_[i3 + 2]) * al)
    if kind == "autumn":
        for _ in range(w * h // 300):
            x = rnd.randrange(w)
            y = rnd.randrange(int(gy[x]) + 1, h) if gy[x] + 1 < h else h - 1
            pic.blend(x, y, _h2c(rnd.choice(p["foliage"])), 0.8)

    if kind == "snow":
        spark = (170, 190, 255) if night else (255, 255, 255)
        for _ in range(w * h // 1300):
            x = rnd2.randrange(w)
            y = rnd2.randrange(max(0, int(gy[x])), h)
            pic.blend(x, y, spark, rnd2.uniform(0.5, 1.0))
            if rnd2.random() < 0.06 and w > 400:
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    pic.blend(x + ddx, y + ddy, spark, 0.4)

    def ground(u):
        return gy[min(w - 1, max(0, int(u * w)))]

    # тіні падають від місяця/сонця; довші ввечері й уночі
    shc = _mix(gb, (10, 18, 48), 0.5)
    sh_k = 0.6 if (night or p.get("sun_low")) else 0.24
    sh_a = 0.34 if night else 0.3

    def shadow(u, length, thick):
        x_ = u * w
        _ground_shadow(pic, x_, ground(u) + h * 0.008, length, thick, 1 if x_ > mx else -1, shc, sh_a)

    def tree(u, k):
        ht = h * k
        shadow(u, ht * sh_k, max(2.0, ht * 0.035))
        if p.get("trees") == "leaf":
            _leafy(pic, u * w, ground(u) + h * 0.01, ht, p["foliage"], rnd)
        else:
            _pine(pic, u * w, ground(u) + h * 0.01, ht, snowy, night, p.get("green"))
            if p.get("lit") and (night or p.get("sun_low")) and ht > h * 0.15:
                _tree_lights(pic, u * w, ground(u) + h * 0.01, ht)

    for u, k in ((0.035, 0.34), (0.27, 0.27), (0.33, 0.2)):
        tree(u, k)
    shadow(0.16, ws * 0.15 * (0.9 if sh_k > 0.5 else 0.45), h * 0.012)
    _cabin(pic, w * 0.16 - ws * 0.075, ground(0.16) + h * 0.012, ws * 0.15, h * 0.11, snowy,
           p.get("lit", False), night)
    shadow(0.50, h * 0.2 * sh_k * 0.6, h * 0.006)
    _lamp(pic, w * 0.50, ground(0.50) + h * 0.008, h * 0.2, p.get("lit", False))
    if snowy:
        shadow(0.60, h * 0.1 * sh_k * 2.2, h * 0.008)
        _snowman(pic, w * 0.60, ground(0.60) + h * 0.012, h, night)
    for u, k in ((0.0, 0.5), (0.79, 0.27), (0.87, 0.37), (0.94, 0.3), (0.995, 0.46)):
        tree(u, k)
    _falling(pic, rnd2, key, w, h)
    _vignette(pic, 0.34 if night else 0.16)
    return pic


def round_pic_corners(pic, r, bg, line):
    """Заокруглює кути готової картинки: поза кутами — колір тла bg, по краю — рамка line (1 px)."""
    W, H = pic.w, pic.h
    bgc, lnc = _h2c(bg), _h2c(line)
    rows = pic.rows
    r = max(0, min(int(r), W // 2, H // 2))

    def put(x, y, d):
        row, j = rows[y], x * 3
        t = max(0.0, min(1.0, d + 1.5))            # рамка завтовшки 1 px
        a = max(0.0, min(1.0, 0.5 - d))            # покриття: 1 — всередині картинки
        for k in range(3):
            base = row[j + k] * (1 - t) + lnc[k] * t
            row[j + k] = int(bgc[k] * (1 - a) + base * a + 0.5)

    for cx, cy, xs, ys in ((r, r, 0, 0), (W - r, r, W - r, 0),
                           (r, H - r, 0, H - r), (W - r, H - r, W - r, H - r)):
        for y in range(ys, ys + r):
            for x in range(xs, xs + r):
                put(x, y, math.hypot(x + 0.5 - cx, y + 0.5 - cy) - r)
    for x in range(r, W - r):
        put(x, 0, -0.5)
        put(x, H - 1, -0.5)
    for y in range(r, H - r):
        put(0, y, -0.5)
        put(W - 1, y, -0.5)


def pic_to_photo(pic, master=None):
    """Pic → PhotoImage. Швидкий шлях: бінарний PPM (P6) віддаємо Tk одним шматком, без
    мільйонів рядків «#rrggbb». Якщо збірка Tk його не прийме — старий (повільний) шлях."""
    kw = {"master": master} if master is not None else {}
    try:
        data = b"P6 %d %d 255\n" % (pic.w, pic.h) + b"".join(pic.rows)
        img = tk.PhotoImage(data=data, **kw)
        if img.width() == pic.w and img.height() == pic.h:
            return img
    except tk.TclError:
        pass
    img = tk.PhotoImage(width=pic.w, height=pic.h, **kw)
    rows = []
    for row in pic.rows:
        hx = row.hex()
        rows.append("{" + " ".join("#" + hx[i:i + 6] for i in range(0, len(hx), 6)) + "}")
    img.put(" ".join(rows))
    return img


def save_bmp(path, pic):
    w, h = pic.w, pic.h
    pad = (4 - w * 3 % 4) % 4
    size = (w * 3 + pad) * h
    with open(path, "wb") as f:
        f.write(b"BM" + struct.pack("<IHHI", 54 + size, 0, 0, 54))
        f.write(struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, size, 2835, 2835, 0, 0))
        padding = b"\0" * pad
        chunk = []
        for row in reversed(pic.rows):
            b = bytearray(row)
            b[0::3], b[2::3] = row[2::3], row[0::3]
            chunk.append(bytes(b) + padding)
            if len(chunk) >= 64:                    # пишемо пачками, а не рядок за рядком
                f.write(b"".join(chunk))
                chunk = []
        if chunk:
            f.write(b"".join(chunk))


def process_mem_mb():
    """Робочий набір процесу в МБ — те саме число, що в Диспетчері завдань. Поза Windows — None."""
    if sys.platform != "win32":
        return None
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return pmc.WorkingSetSize / 1048576
    except Exception:
        pass
    return None


def trim_memory():
    """Збирає сміття й просить Windows забрати з робочого набору сторінки, до яких програма
    зараз не звертається (вони підтягнуться назад, лише якщо знадобляться). Повертає МБ."""
    gc.collect()
    if sys.platform == "win32":
        try:
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                                                     ctypes.c_size_t]
            k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1),
                                         ctypes.c_size_t(-1))
        except Exception:
            pass
    return process_mem_mb()


def paint_icon(n):
    """Чітка іконка: малюємо в k разів більшою й усереднюємо."""
    k = 4 if n <= 64 else 2 if n <= 128 else 1
    big, ba = _paint_icon_raw(n * k, simple=n <= 24)
    if k == 1:
        return big, ba
    pic, alpha, q = Pic(n, n), [], k * k
    for y in range(n):
        row = []
        for x in range(n):
            for ch in range(3):
                pic.rows[y][x * 3 + ch] = sum(
                    sum(big.rows[y * k + j][x * k * 3 + ch:(x + 1) * k * 3:3])
                    for j in range(k)) // q
            row.append(sum(sum(ba[y * k + j][x * k:(x + 1) * k]) for j in range(k)) / q)
        alpha.append(row)
    return pic, alpha


def _paint_icon_raw(n, simple=False):
    """Іконка Nimbo: сонна хмарка під місяцем і сніжинками на нічному синьому квадраті.
    Повертає (Pic, alpha) — alpha[y][x] від 0 до 1 для заокруглених кутів."""
    pic = Pic(n, n)
    u = n / 64.0
    purple = ICON_STYLE["purple"]
    top, bot = ((164, 104, 246), (48, 18, 108)) if purple else ((66, 140, 232), (14, 38, 100))
    glow = (206, 168, 255) if purple else (170, 215, 255)
    halo = (196, 156, 255) if purple else (150, 205, 255)
    shade = (190, 162, 238) if purple else (150, 186, 236)
    for y in range(n):
        pic.fill_row(y, _mix(top, bot, y / n))
    for y in range(int(n * 0.5)):                       # м'який глянцевий відблиск зверху
        pic.tint_span(y, 0, n, (255, 255, 255), 0.09 * (1 - y / (n * 0.5)) ** 1.5)
    rad = 15 * u
    alpha = []
    edge = int(rad) + 2                                # поза кутами заокруглення alpha == 1
    for y in range(n):
        if edge <= y < n - edge:
            alpha.append([1.0] * n)
            continue
        row = []
        for x in range(n):
            cx = min(max(x + 0.5, rad), n - rad)
            cy = min(max(y + 0.5, rad), n - rad)
            d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            row.append(max(0.0, min(1.0, rad - d + 0.5)))
        alpha.append(row)
    # скляний відблиск зверху-ліворуч і тонкий світлий кант по краю плитки
    pic.glow(n * 0.26, n * 0.1, n * 0.85, (255, 255, 255), 0.11)
    bw = max(1.0, 1.3 * u)
    for y in range(n):
        xs = range(n) if (y < rad or y >= n - rad) else \
            itertools.chain(range(0, int(bw) + 2), range(n - int(bw) - 2, n))
        for x in xs:
            cx_ = min(max(x + 0.5, rad), n - rad)
            cy_ = min(max(y + 0.5, rad), n - rad)
            depth = rad - math.hypot(x + 0.5 - cx_, y + 0.5 - cy_)
            if 0 < depth < bw:
                pic.blend(x, y, (255, 255, 255), (0.22 if y < n / 2 else 0.07) * (1 - depth / bw))
    # зірочки
    for sx_, sy_, sr in ((12, 12, 1.1), (24, 8, 0.9), (54, 30, 1.0), (9, 30, 0.8))[:0 if simple else None]:
        pic.disc(sx_ * u, sy_ * u, max(0.5, sr * u), (225, 240, 255), 0.85)
    # місяць-серпанок
    mx, my = 47 * u, 17 * u
    pic.glow(mx, my, 20 * u, glow, 0.45)
    bx, by, br = mx + 4.4 * u, my - 2.8 * u, 8.2 * u          # «виїмка» серпанка
    for y in range(max(0, int(my - 11 * u)), min(n, int(my + 11 * u) + 1)):
        for x in range(max(0, int(mx - 11 * u)), min(n, int(mx + 11 * u) + 1)):
            inside = max(0.0, min(1.0, 9 * u - math.hypot(x + 0.5 - mx, y + 0.5 - my) + 0.5))
            outside = max(0.0, min(1.0, math.hypot(x + 0.5 - bx, y + 0.5 - by) - br + 0.5))
            if inside * outside > 0:
                pic.blend(x, y, (255, 241, 190), inside * outside)
    # м'яке сяйво за хмаркою
    pic.glow(31 * u, 41 * u, 26 * u, halo, 0.35)
    pic.glow(31 * u, 52 * u, 18 * u, (30, 10, 70) if purple else (10, 28, 80), 0.3)   # тінь під хмаркою
    puffs = ((20, 41, 10), (31, 34, 13), (43, 40, 10.5), (14, 47, 7.5), (49, 47, 7), (31, 47, 11))
    for cx, cy, r in puffs:                       # тінь знизу
        pic.disc(cx * u, (cy + 1.8) * u, r * u, shade)
    for cx, cy, r in puffs:
        pic.disc(cx * u, cy * u, r * u, (255, 255, 255))
    for cx, cy, r in puffs[:3]:                   # м'яке холодне затінення для об'єму
        pic.glow((cx + 1.2) * u, (cy + 2.2) * u, r * 1.05 * u, (214, 230, 255), 0.4)
    pic.span(int(47 * u), 14 * u, 49 * u, (255, 255, 255))
    # заплющені очі-дужки, усмішка й рум'янець
    for ex in (25, 37):
        for i in range(9):
            a = math.pi * i / 8
            pic.disc((ex + math.cos(a) * 2.8) * u, (41 + math.sin(a) * 2.2) * u,
                     (1.7 if simple else 0.95) * u, (55, 70, 112))
    for i in range(0 if simple else 7):
        a = math.pi * (0.15 + 0.7 * i / 6)
        pic.disc((31 + math.cos(a) * 2.6) * u, (44.5 + math.sin(a) * 1.6) * u,
                 max(0.5, 0.7 * u), (110, 124, 160))
    pic.disc(21 * u, 45 * u, 2.4 * u, (255, 176, 200), 0.9)
    pic.disc(41 * u, 45 * u, 2.4 * u, (255, 176, 200), 0.9)
    # сніжинки, що падають із хмарки
    for fx, fy, fr in ((17, 57, 1.7), (31, 59.5, 1.9), (45, 56.5, 1.6), (24, 61, 1.1), (38, 62, 1.2))[:3 if simple else None]:
        if not simple:
            pic.glow(fx * u, fy * u, fr * 3.4 * u, (255, 255, 255), 0.2)
        pic.disc(fx * u, fy * u, fr * (1.6 if simple else 1) * u, (255, 255, 255), 0.95)
    return pic, alpha


def icon_photo(n):
    pic, alpha = paint_icon(n)
    img = pic_to_photo(pic)
    for y, row in enumerate(alpha):
        for x, a in enumerate(row):
            if a < 0.5:
                img.transparency_set(x, y, True)
    return img


PS_MEDIA_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
try {
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  [Console]::OutputEncoding = $utf8
  [Console]::InputEncoding = $utf8
} catch {}
function Say($s) { [Console]::Out.WriteLine($s); [Console]::Out.Flush() }
function B64($t) { [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($t)) }
function Oneline($e) { ([string]$e.Exception.Message).Replace("`r", ' ').Replace("`n", ' ') }
try {
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName System.Drawing
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); if (-not $t.Wait(8000)) { throw 'WinRT: тайм-аут' }; $t.Result }
$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$propType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]
function Crop($mem, $sz) {
  $src = [System.Drawing.Image]::FromStream($mem)
  try {
    $side = [Math]::Min($src.Width, $src.Height)
    if ($sz -le 0) { $sz = $side }
    $bmp = New-Object System.Drawing.Bitmap($sz, $sz)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = 'HighQualityBicubic'
    $g.SmoothingMode = 'HighQuality'
    $g.PixelOffsetMode = 'HighQuality'
    $dest = New-Object System.Drawing.Rectangle(0, 0, $sz, $sz)
    $g.DrawImage($src, $dest, [int](($src.Width - $side) / 2), [int](($src.Height - $side) / 2), $side, $side, [System.Drawing.GraphicsUnit]::Pixel)
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $out = [Convert]::ToBase64String($ms.ToArray())
    $g.Dispose(); $bmp.Dispose(); $ms.Dispose()
    return $out
  } finally { $src.Dispose() }
}
$mgr = Await ($mgrType::RequestAsync()) $mgrType
Say 'READY'
} catch { Say ('ERR|' + (Oneline $_)); exit 1 }
while ($true) {
  $line = [Console]::In.ReadLine()
  if ($null -eq $line) { break }
  if ($line.StartsWith('R|')) {
    try {
      $parts = $line.Split('|', 3)
      $mem = New-Object System.IO.MemoryStream(, [Convert]::FromBase64String($parts[2]))
      Say (Crop $mem ([int]$parts[1]))
      $mem.Dispose()
    } catch { Say ('ERR|' + (Oneline $_)) }
    continue
  }
  try {
    $s = $mgr.GetCurrentSession()
    if ($null -eq $s) { if ($line -eq 'I') { Say (B64 '{"none":1}') } else { Say '' }; continue }
    if ($line.StartsWith('S|')) {
      $sec = [double]::Parse($line.Substring(2), [System.Globalization.CultureInfo]::InvariantCulture)
      $start = 0.0
      try { $start = $s.GetTimelineProperties().StartTime.TotalSeconds } catch {}
      $ok = Await ($s.TryChangePlaybackPositionAsync([long](($start + $sec) * 10000000))) ([bool])
      Say ([string]$ok)
      continue
    }
    $p = Await ($s.TryGetMediaPropertiesAsync()) $propType
    if ($line -eq 'I') {
      $playing = ([int]$s.GetPlaybackInfo().PlaybackStatus -eq 4)
      $pos = $null; $dur = $null
      try {
        $tl = $s.GetTimelineProperties()
        $dur = ($tl.EndTime - $tl.StartTime).TotalSeconds
        $pos = ($tl.Position - $tl.StartTime).TotalSeconds
        if ($playing) { $pos += [Math]::Max(0, ([DateTimeOffset]::UtcNow - $tl.LastUpdatedTime).TotalSeconds) }
      } catch { $pos = $null; $dur = $null }
      Say (B64 (ConvertTo-Json -Compress @{ title = [string]$p.Title; artist = [string]$p.Artist; playing = $playing; pos = $pos; dur = $dur }))
    } elseif ($line.StartsWith('C|')) {
      $sz = [int]$line.Substring(2)
      if ($null -eq $p.Thumbnail) { Say ''; continue }
      $st = Await ($p.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
      $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st)
      $mem = New-Object System.IO.MemoryStream
      $net.CopyTo($mem)
      if ($mem.Length -eq 0) { $net.Dispose(); Say ''; continue }
      $mem.Position = 0
      Say (Crop $mem $sz)
      $net.Dispose(); $mem.Dispose()
    } else { Say '' }
  } catch { Say ('ERR|' + (Oneline $_)) }
}
'''


@functools.lru_cache(maxsize=16)
def _circle_spans(n):
    """Для кожного рядка кола n×n: (де закінчується ліве тло, де починається праве,
    ((x, покриття), …) для згладжених крайніх пікселів). Результат кешується."""
    r = n / 2.0
    rows = []
    for y in range(n):
        dy = y + 0.5 - r
        if abs(dy) >= r:
            rows.append((None, None, ()))
            continue
        half = math.sqrt(r * r - dy * dy)
        x0, x1 = r - half, r + half
        ia, ib = int(math.ceil(x0)), int(math.floor(x1))
        rows.append((ia - 1, ib + 1, ((ia - 1, ia - x0), (ib, x1 - ib))))
    return tuple(rows)


# ---------- заокруглені елементи (згладжування без Pillow) ----------
_ROUND_CACHE = {}


def mix_hex(a, b, t):
    """Колір a, змішаний із b: t=0 — чистий a, t=1 — чистий b."""
    return "#%02x%02x%02x" % tuple(
        int(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t + 0.5) for i in (1, 3, 5))


def round_image(master, w, h, r, outer, fill=None, border=None, bw=1, glow=None, pad=0, pic=None,
                glow_a=0.55, glow_dy=0):
    """Заокруглений прямокутник на тлі outer. pad — місце під світіння glow;
    glow_a — яскравість світіння біля краю, glow_dy — на скільки px воно зсунуте вниз
    (знизу світіння густіше — виходить м'яка тінь); pic — картинка, яку вставити
    всередину замість суцільної заливки."""
    key = (str(master.winfo_toplevel()), w, h, r, outer, fill, border, bw, glow, pad, id(pic),
           glow_a, glow_dy)
    if key in _ROUND_CACHE:
        return _ROUND_CACHE[key]
    rgb = lambda c: (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))
    out, fil = rgb(outer), rgb(fill or outer)
    brd, glw = rgb(border) if border else None, rgb(glow) if glow else None
    iw, ih = w - 2 * pad, h - 2 * pad
    r = max(0.0, min(r, iw / 2, ih / 2))

    def pixel(x, y):
        qx = abs(x + 0.5 - w / 2) - (iw / 2 - r)
        qy = abs(y + 0.5 - h / 2) - (ih / 2 - r)
        d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
        col = out
        if glw and pad and d > 0:
            if glow_dy:                      # світіння трохи «сповзає» вниз, як тінь
                qy2 = abs(y + 0.5 - glow_dy - h / 2) - (ih / 2 - r)
                dg = max(0.0, math.hypot(max(qx, 0), max(qy2, 0)) + min(max(qx, qy2), 0) - r)
            else:
                dg = d
            a = glow_a * max(0.0, 1 - dg / pad) ** 2
            col = tuple(o * (1 - a) + g * a for o, g in zip(out, glw))
        base = fil
        if pic is not None and d < 0.5:
            px, py = min(max(x - pad, 0), pic.w - 1), min(max(y - pad, 0), pic.h - 1)
            base = pic.rows[py][px * 3:px * 3 + 3]
        if brd:
            t = max(0.0, min(1.0, d + bw + 0.5))
            base = tuple(f * (1 - t) + b * t for f, b in zip(base, brd))
        a = max(0.0, min(1.0, 0.5 - d))
        return bytes(int(c * (1 - a) + f * a + 0.5) for c, f in zip(col, base))

    edge = int(pad + max(r, bw) + 2)
    rows = []
    for y in range(h):
        row = bytearray()
        inner = edge <= y < h - edge
        x = 0
        while x < w:
            # середина рядка однорідна — копіюємо її шматком
            if x == edge and w - 2 * edge > 0:
                n = w - 2 * edge
                if pic is not None and pad + bw + 1 <= y < h - pad - bw - 1:
                    row += pic.rows[y - pad][(x - pad) * 3:(x - pad + n) * 3]
                else:
                    row += b"".join(pixel(i, y) for i in range(x, x + n)) if pic is not None \
                        else pixel(x, y) * n
                x += n
            elif inner and x == 0:
                row += b"".join(pixel(i, y) for i in range(min(edge, w)))
                x = min(edge, w)
            else:
                row += pixel(x, y)
                x += 1
        rows.append(row)
    pic_out = Pic.__new__(Pic)
    pic_out.w, pic_out.h, pic_out.rows = w, h, rows
    img = _ROUND_CACHE[key] = pic_to_photo(pic_out, master)
    return img


def round_corners(frame, r, outer, fill, border):
    """Заокруглює звичайний Frame: чотири кутики й чотири тонкі краї поверх нього."""
    parts = getattr(frame, "_round", None)
    if parts is None:
        parts = frame._round = [tk.Label(frame, bd=0, padx=0, pady=0) for _ in range(4)] + \
                               [tk.Frame(frame) for _ in range(4)]
        frame.bind("<Configure>", lambda e: [tk.Misc.tkraise(p) for p in parts], add="+")
    img = round_image(frame, 4 * r, 4 * r, r, outer, fill, border)
    for lb, (rx, ry, anchor, sx, sy) in zip(parts, ((0, 0, "nw", 0, 0), (1, 0, "ne", 3 * r, 0),
                                                   (0, 1, "sw", 0, 3 * r), (1, 1, "se", 3 * r, 3 * r))):
        part = tk.PhotoImage(master=frame)
        part.tk.call(part, "copy", img, "-from", sx, sy, sx + r, sy + r)
        lb.img = part
        lb.config(image=part, bg=outer)
        lb.place(relx=rx, rely=ry, anchor=anchor)
    e = parts[4:]
    for line in e:
        line.config(bg=border)
    e[0].place(x=r, y=0, relwidth=1, width=-2 * r, height=1)
    e[1].place(x=r, rely=1, y=-1, relwidth=1, width=-2 * r, height=1)
    e[2].place(x=0, y=r, width=1, relheight=1, height=-2 * r)
    e[3].place(relx=1, x=-1, y=r, width=1, relheight=1, height=-2 * r)
    for p in parts:
        tk.Misc.tkraise(p)


class RoundButton(tk.Button):
    """tk.Button із заокругленим тлом і світінням. config(text=…, state=…) працює як звично."""

    def __init__(self, parent, C, font, accent=False, radius=8, px=16, py=7, glow=3,
                 min_w=0, quiet=False, **kw):
        self.look = dict(C=C, accent=accent, r=radius, px=px, py=py, g=glow, min_w=min_w,
                         quiet=quiet, on=False, hover=False, focus=False)
        self.outer = parent["bg"]
        super().__init__(parent, font=font, compound="center", relief="flat", overrelief="flat",
                         bd=0, padx=0, pady=0, highlightthickness=0, cursor="hand2",
                         takefocus=True, bg=self.outer, activebackground=self.outer,
                         disabledforeground=C["muted"], **kw)
        for seq, k, v in (("<Enter>", "hover", True), ("<Leave>", "hover", False),
                          ("<FocusIn>", "focus", True), ("<FocusOut>", "focus", False)):
            self.bind(seq, lambda e, k=k, v=v: self.set_look(**{k: v}), add="+")
        self.bind("<Return>", lambda e: self.invoke())
        self.redraw()

    def set_look(self, **kw):
        self.look.update(kw)
        self.redraw()

    def configure(self, cnf=None, **kw):
        res = super().configure(cnf, **kw)
        if kw.keys() & {"text", "font", "state"}:
            self.redraw()
        return res

    config = configure

    def redraw(self):
        L, C = self.look, self.look["C"]
        f = tkfont.Font(root=self, font=self["font"])
        g = L["g"]
        w = max(L["min_w"], f.measure(self["text"]) + 2 * L["px"]) + 2 * g
        h = f.metrics("linespace") + 2 * L["py"] + 2 * g
        live = str(self["state"]) != "disabled"
        hover, on = L["hover"] and live, L["on"]
        lit = on or L["focus"]
        if L["accent"]:
            fill = C["accent_hover"] if hover else C["accent"]
            border, fg = fill, C["accent_fg"]
        elif on:
            fill, border, fg = mix_hex(C["card"], C["accent"], 0.24), C["accent"], C["fg"]
        else:
            fill = C["btn_hover"] if hover else (self.outer if L["quiet"] else C["btn"])
            border = mix_hex(C["line"], C["accent"], 0.55) if hover else (
                fill if L["quiet"] else C["line"])
            fg = C["muted"] if L["quiet"] and not hover else C["fg"]
        if L["focus"]:
            border = C["fg"] if L["accent"] else C["accent"]
        img = round_image(self, w, h, L["r"], self.outer, fill, border, 1,
                          C["accent"] if (hover or lit) else None, g)
        tk.Button.configure(self, image=img, fg=fg, activeforeground=fg)


class SlimScroll(tk.Canvas):
    """Тонка смуга прокрутки в кольорах теми (рідна смуга Windows кольорів не слухається)."""

    def __init__(self, master, command, track, thumb, thumb_hover, width=10):
        super().__init__(master, width=width, bg=track, highlightthickness=0, bd=0)
        self._command = command
        self._thumb, self._hover_c = thumb, thumb_hover
        self._first, self._last = 0.0, 1.0
        self._grab = None
        self._over = False
        self.bind("<Configure>", lambda e: self._paint())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", lambda e: self._set_over(True))
        self.bind("<Leave>", lambda e: self._set_over(False))

    def set(self, first, last):
        first, last = float(first), float(last)
        if (first, last) == (self._first, self._last):
            return                                   # нічого не змінилось — не перемальовуємо
        self._first, self._last = first, last
        self._paint()

    def _set_over(self, v):
        self._over = v
        self._paint()

    def _bounds(self):
        H = max(1, self.winfo_height())
        y0, y1 = self._first * H, self._last * H
        if y1 - y0 < 28:                              # бігунок не тоншає за 28 px
            if y0 + 28 <= H:
                y1 = y0 + 28
            else:
                y0 = max(0.0, y1 - 28)
        return H, y0, y1

    def _paint(self):
        try:
            self.delete("all")
            if self._last - self._first >= 0.999:
                return
            _, y0, y1 = self._bounds()
            w = int(float(self.cget("width")))
            lw = max(4, w - 4)
            col = self._hover_c if (self._over or self._grab is not None) else self._thumb
            self.create_line(w / 2, y0 + lw / 2, w / 2, max(y0 + lw / 2, y1 - lw / 2),
                             width=lw, capstyle="round", fill=col)
        except tk.TclError:
            pass

    def _press(self, e):
        if self._last - self._first >= 0.999:
            return
        H, y0, y1 = self._bounds()
        if y0 <= e.y <= y1:
            self._grab = (e.y, self._first)
        else:                                         # клік повз бігунок — стрибок на сторінку
            size = self._last - self._first
            self._command("moveto", max(0.0, min(1.0 - size, e.y / H - size / 2)))
        self._paint()

    def _move(self, e):
        if self._grab is None:
            return
        H = max(1, self.winfo_height())
        size = self._last - self._first
        pos = self._grab[1] + (e.y - self._grab[0]) / H
        self._command("moveto", max(0.0, min(1.0 - size, pos)))

    def _release(self, e):
        self._grab = None
        self._paint()


class WindowWatcher:
    """EnumWindows + DWM на кожне вікно — дорогі виклики. Періодично їх робить цей потік,
    а головний потік Tk лише забирає готовий знімок (під замком). Потік спить, коли
    знімок давно ніхто не просив."""

    def __init__(self, interval=0.4):
        self.interval = interval
        self._lock = threading.Lock()
        self._skip = frozenset()
        self._wins = None
        self._used = time.monotonic()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self._stop.is_set():
            self._wake.wait(self.interval if time.monotonic() - self._used < 3 else 1.0)
            self._wake.clear()
            if self._stop.is_set():
                return
            if time.monotonic() - self._used >= 3:
                continue
            with self._lock:
                skip = self._skip
            try:
                wins = list_windows(skip)
            except Exception:
                continue
            with self._lock:
                self._wins = wins

    def set_skip(self, skip):
        with self._lock:
            self._skip = frozenset(skip)

    def publish(self, wins):
        with self._lock:
            self._wins = list(wins)

    def snapshot(self):
        with self._lock:
            self._used = time.monotonic()
            return list(self._wins) if self._wins is not None else None

    def stop(self):
        self._stop.set()
        self._wake.set()


class Ledge:
    """Сніг на верхньому краї одного вікна."""
    __slots__ = ("hwnd", "left", "top", "right", "bins", "visible", "z")


class Flake:
    __slots__ = ("item", "extras", "x", "y", "vy", "size", "phase", "amp", "kind",
                 "shape", "rot", "spin", "hid")


class Chunk:
    hid = False                    # сховано під вікном програми
    soft = False                   # дрібний сніг від приберальника: над програмами не показуємо


class Obj:
    __slots__ = ("tag", "kind", "x", "y", "snow", "r", "angle", "hid", "under", "radii", "style",
                 "ledge", "lx", "material")


def screen_metrics():
    """Розмір основного екрана й віртуального робочого столу (None не у Windows)."""
    if sys.platform != "win32":
        return None
    u = ctypes.windll.user32
    return tuple(u.GetSystemMetrics(i) for i in (0, 1, 76, 77, 78, 79))


@functools.lru_cache(maxsize=1)
def winrt_manager():
    for root in ("winsdk", "winrt"):
        try:
            mod = importlib.import_module(root + ".windows.media.control")
            return mod.GlobalSystemMediaTransportControlsSessionManager
        except ImportError:
            continue
    return None


class SnowApp:
    _heap_pending = False          # кучугура змінилась, але ще не перемальована
    _heap_drawn = -99              # кадр останнього перемальовування

    def __init__(self):
        # ---------- панель керування ----------
        self.root = tk.Tk()
        self.root.title(f"Nimbo · збірка {BUILD}")
        try:                                             # щоб нова збірка впізнала цю копію
            with open(os.path.join(data_dir(), "running.txt"), "w", encoding="utf-8") as f:
                f.write(f"{BUILD}|{os.getpid()}")
        except Exception:
            pass
        if get_autostart():                              # автозапуск — саме цього файлу
            set_autostart(True)
        try:                                             # масштаб Windows — до будь-яких розмірів у пікселях
            self._dpi = max(1.0, min(3.0, self.root.winfo_fpixels("1i") / 96.0))
        except tk.TclError:
            self._dpi = 1.0
        _sw, _sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        _gw = min(int(960 * self._dpi), int(_sw * 0.92))
        _gh = min(int(700 * self._dpi), int(_sh * 0.9))
        self.root.minsize(min(int(900 * self._dpi), _gw), min(int(560 * self._dpi), _gh))
        self.root.protocol("WM_DELETE_WINDOW", self.close_panel)
        self.root.geometry(f"{_gw}x{_gh}+{int(40 * self._dpi)}+{int(40 * self._dpi)}")

        self.W = self.root.winfo_screenwidth()
        self.H = self.root.winfo_screenheight()

        # ---------- прозоре вікно зі снігом (кліки проходять крізь нього) ----------
        self.overlay = tk.Toplevel(self.root)
        self.overlay.overrideredirect(True)
        self.overlay.geometry(f"{self.W}x{self.H}+0+0")
        self.overlay.configure(bg=KEY)
        try:
            self.overlay.attributes("-transparentcolor", KEY)
        except tk.TclError:
            self.overlay.attributes("-alpha", 0.6)
        self.overlay.attributes("-topmost", True)
        self.canvas = tk.Canvas(self.overlay, bg=KEY, highlightthickness=0,
                                width=self.W, height=self.H)
        self.canvas.pack(fill="both", expand=True)
        self.overlay.update_idletasks()

        # ---------- «зона гри»: майже невидиме вікно, яке ловить клацання ----------
        self.catcher = tk.Toplevel(self.root)
        self.catcher.overrideredirect(True)
        self.catcher.configure(bg="#000000")
        try:
            self.catcher.attributes("-alpha", 0.01)
        except tk.TclError:
            pass
        self.catcher.attributes("-topmost", True)
        self.catcher.geometry("1x1+0+0")
        self.catcher.withdraw()
        self.catcher_geo = None
        self.catcher_sig = None
        self.catcher_hwnd = None

        # ---------- стан ----------
        self.theme = tk.StringVar(value="snow")
        self.count = tk.IntVar(value=180)
        self.wind = tk.DoubleVar(value=0.0)
        self.speed = tk.DoubleVar(value=1.0)           # швидкість падіння
        self.flake_size = tk.DoubleVar(value=1.0)      # розмір сніжинок
        self.pile_rate = tk.DoubleVar(value=PILE_RATE)  # як швидко сніг лягає
        self.pile_depth = tk.DoubleVar(value=PILE_DEPTH)  # висота кучугур
        self.rate, self.depth = PILE_RATE, PILE_DEPTH
        self.plow_on = tk.BooleanVar(value=False)       # снігоприбиральна машина
        self.sm_hat = tk.StringVar(value="top")         # вбрання сніговика
        self.sm_scarf = tk.StringVar(value="red")
        self.sm_extra = tk.StringVar(value="none")
        self.plow = None
        self.plow_timer = 60
        self.fox_on = tk.BooleanVar(value=False)        # лисиця, що біжить за курсором
        self.fox = None
        self.fox_timer = 0
        self.flights = []                               # кулі, що летять до екрана
        self.splats = []                                # тріщини зі снігом
        self._trail = []
        self._moved = 0
        self.heap_dirty = True
        self._heap_sum = 0.0
        self._fg_sig = None
        self.game = tk.BooleanVar(value=True)      # гра завжди ввімкнена
        self.tool = tk.StringVar(value="roll")
        self.status = tk.StringVar(value="")
        self.on_windows = tk.BooleanVar(value=True)
        self.on_taskbar = tk.BooleanVar(value=True)
        self.over_apps = tk.BooleanVar(value=False)  # показувати поверх програм
        self.no_pile = tk.BooleanVar(value=False)    # не накопичувати сніг
        self.lights = tk.BooleanVar(value=True)      # гірлянди на вікнах
        self.light_style = tk.StringVar(value="classic")
        self.name_text = tk.StringVar(value="")      # ім'я вогниками на панелі завдань
        self.name_pos = tk.StringVar(value="right")
        self.name_on = tk.BooleanVar(value=True)       # вогники можна вимкнути, не стираючи ім'я
        self.name_size = tk.StringVar(value="m")
        self.name_color = tk.StringVar(value="style")  # style / rainbow / колір
        self.name_fx = tk.StringVar(value="glow")      # glow / wave / blink / steady
        self.name_cyr = tk.BooleanVar(value=True)      # справжні українські літери
        self.name_auto = tk.BooleanVar(value=False)    # вітання на свята замість імені
        self.fx_stars = tk.BooleanVar(value=False)     # падаючі зірки
        self.fx_santa = tk.BooleanVar(value=False)     # Санта з оленями
        self.fx_fire = tk.StringVar(value="off")       # off / ny / on
        self.quiet_on = tk.BooleanVar(value=True)      # ховатись під повноекранні програми
        self.eco_on = tk.BooleanVar(value=True)        # менше кадрів від акумулятора
        self.hotkeys_on = tk.BooleanVar(value=True)
        self.chime_on = tk.BooleanVar(value=False)
        self.ui_language = tk.StringVar(value="uk")
        self._name_box = None
        self._name_blocked = None
        self.aurora = tk.BooleanVar(value=False)     # північне сяйво
        self.panel_dark = tk.BooleanVar(value=True)  # темна тема панелі
        self.panel_purple = tk.BooleanVar(value=False)  # фіолетова тема панелі
        self.avatar_purple = tk.BooleanVar(value=False)  # фіолетова аватарка
        self.countdown_on = tk.BooleanVar(value=True)
        self.countdown_palette = tk.StringVar(value="winter")
        self.countdown_pinned = tk.BooleanVar(value=False)
        self.countdown_x = tk.IntVar(value=-1)
        self.countdown_y = tk.IntVar(value=24)
        self.countdown_size = tk.StringVar(value="m")
        self.custom_holiday_name = tk.StringVar(value="")
        self.custom_holiday_at = tk.StringVar(value="")
        self._countdown_drag = None
        self._countdown_key = None
        self._countdown_position = None
        self.countdown_window = None
        self.countdown_hwnd = None
        self.countdown_canvas = None
        self.custom_edit_name = tk.StringVar(value="")   # поля в налаштуваннях (ще не збережено)
        self.custom_edit_at = tk.StringVar(value="")
        self._cd_scale = 1.0
        self.cd_w, self.cd_h = COUNTDOWN_WIDTH, COUNTDOWN_HEIGHT
        self._cd_bounds = None
        self._cd_btn_hover = False
        self._cd_press_pin = False
        self._cd_drag_moved = False
        self._cd_pending_pos = None
        self._cd_move_after = None
        self._cd_refresh_after = None
        self._cd_tick_id = None
        self._cd_stopped = False
        self._cd_shown = False
        self._cd_mode = None
        self._cd_cursor = None
        self._cd_texts = {}
        self._cd_palette_key = None
        self._pick_vars = {}
        self.countdown_note = tk.StringVar(value="")
        self._cd_note_after = None
        self.wins = []                        # останній список вікон
        self.elves_on = tk.BooleanVar(value=False)   # елфи ставлять ялинку
        self.elf = None                              # ялинка, яку зараз ставлять
        self.elf_timer = ELF_FIRST_DELAY
        # нова панель
        self._traces = []
        self.ui = None
        self.page = "weather"
        self.seen_build = ""
        self.no_weather = False          # картка «Без погоди»
        self._aurora_card = False        # сяйво ввімкнене карткою «Сяйво»
        self._card_imgs = {}
        self._wall_imgs = {}
        self.wall_scene = tk.StringVar(value="night")
        self.wall_text = tk.StringVar(value="")
        self.wall_on = tk.BooleanVar(value=True)      # зимовий фон ставиться сам
        self._wall_again = False
        self.piling = tk.BooleanVar(value=True)       # сніг накопичується
        self.old_wall = None
        self._wall_busy = False
        self._wall_box = None
        self.snow_tint = tk.StringVar(value="white")
        self.wind_text = tk.StringVar(value="")
        self.state_text = tk.StringVar(value="")
        self.autostart = tk.BooleanVar(value=get_autostart())
        self._save_after = None
        self._break_after = None
        self.pause_btn = None
        self.break_link = None

        self.floor = self.H
        self.tb_rect = None                   # панель завдань (для вирізання з зони кліків)
        self.cover = []                       # прямокутники вікон, що закривають сніг
        self.ledges = {}
        self.overlay_hwnd = None

        self.flakes = []
        self.chunks = []
        self.objects = {}
        self.obj_counter = 0
        self.ncols = self.W // BIN + 2
        self.heap = [0.0] * self.ncols
        self.heap_vis = [True] * self.ncols
        # скільки снігу в кожному стовпчику можна показати/накопичити, не залазячи
        # під вікно програми (1e9 — без обмежень)
        self.heap_cap = [1e9] * self.ncols
        # перевикористовувані canvas-об'єкти (замість delete/create щокадру)
        self._heap_items = []          # [(id, shown)]
        self._heap_fill = None
        self._litter_key = None
        self._ledge_items = []
        self._ledge_style = None
        self._ledge_sig = None
        self._lights_key = None
        self._lights_bulbs = []
        self._light_cache = {}
        self._name_key = None
        self._name_letters = []
        self._fx = []
        self._fx_new = []
        self._fx_id = 0
        self._fx_due = {"star": 120, "santa": 600, "fire": 60}
        self._quiet = False
        self._quiet_t = 0.0
        self._on_battery = False
        self._load_level = 0                 # 0 — повна плавність; вище — рідші кадри
        self._load_votes = 0
        self._load_bounces = 0
        self._load_t = time.perf_counter()
        self._load_cpu = time.process_time()
        self._hk_state = {}
        self._chime_last = None
        self._aurora_items = []
        self.frame = 0
        self.running = True
        self.after_id = None
        self.last_x = None
        self.dragging = None
        self.press = None
        self.raking = False
        self.rolling = None
        self._rebuild_pending = None
        self._status_after = None

        # годинник і прогноз погоди на робочому столі
        self.clock_on = tk.BooleanVar(value=False)
        self.clock_lang = tk.StringVar(value="en")
        self.clock_pos = tk.StringVar(value="center")
        self.clock_size = tk.StringVar(value="m")
        self.clock_style = tk.StringVar(value="photo")   # старе налаштування (не використовується)
        self.clock_font = tk.StringVar(value="vector")    # див. CLOCK_FONTS
        self.clock_font_custom = tk.StringVar(value="")   # шрифт, вибраний у списку
        self.clock_font_note = tk.StringVar(value="")
        self.widget_bg = tk.StringVar(value="outline")   # outline / shadow / card
        self.clock_color = tk.StringVar(value="white")
        self.forecast_on = tk.BooleanVar(value=False)
        self.forecast_city = tk.StringVar(value="Київ")
        self.forecast_text = tk.StringVar(value="Вимкнено")
        self._fc = None
        self._fc_result = None
        self._fc_busy = False
        self._fc_next = 0.0
        self._fc_idx = 0                          # яке з перелічених міст показуємо
        self._fc_cache = {}                       # місто → (дані, час)
        self._fc_city = ""
        self._fc_alerted = set()                  # про що вже сповістили
        self._storm = False                       # гроза: час від часу б'є блискавка
        self._wx_base_theme = None                # тема до того, як її змінила погода
        self.weather_sync = tk.BooleanVar(value=False)
        self.clock_win = None
        self.clock_cv = None
        self.clock_hwnd = None
        self._clock_sig = None
        self._clock_rect = None
        self.music_on = tk.BooleanVar(value=False)
        self.music_style = tk.StringVar(value="float")   # float — без фону, card — картка
        self._music_tl = None         # (позиція, тривалість, коли) для смужки прогресу
        self._cover_key = None        # (назва, виконавець) трека, чия обкладинка завантажена
        self._cover_raw = None        # байти обкладинки з Windows
        self._cover_img = None
        self._cover_sig = None
        self.music_note = tk.StringVar(value="")
        self._music = None            # (назва, виконавець, грає?) або None
        self._music_result = None
        self._music_busy = False
        self._music_next = 0.0
        self._music_sig = None
        self._music_rect = None
        self.music_win = None
        self.music_cv = None
        self.music_hwnd = None
        # перетягування / закріплення годинника й плеєра (x,y < 0 — стандартне місце)
        self.clock_pinned = tk.BooleanVar(value=False)
        self.clock_x = tk.IntVar(value=-1)
        self.clock_y = tk.IntVar(value=-1)
        self.music_pinned = tk.BooleanVar(value=False)
        self.music_x = tk.IntVar(value=-1)
        self.music_y = tk.IntVar(value=-1)
        self.music_size = tk.StringVar(value="m")
        # прогноз — окремий віджет: свій розмір, своє місце, своя шпилька
        self.forecast_size = tk.StringVar(value="m")
        self.forecast_pinned = tk.BooleanVar(value=False)
        self.forecast_x = tk.IntVar(value=-1)
        self.forecast_y = tk.IntVar(value=-1)
        self.forecast_win = None
        self.forecast_cv = None
        self.forecast_hwnd = None
        self._forecast_sig = None
        self._forecast_rect = None
        self._forecast_k = 1.0
        self._wfade = {}
        self._cover_tried = set()     # треки, для яких уже шукали обкладинку в інтернеті
        self._cover_net = None        # (ключ треку, байти PNG/JPEG) з фонового пошуку
        self._wdrag = None
        self._wlive = {}
        self._wsize = {}
        self._wchip_on = set()
        self._wchip_after = {}
        self._wmoved_pending = set()
        self._wpress_pin = False
        self._music_k = 1.0
        self._cover_want = 96
        self._cover_ps_size = None
        self._ps = None
        self._ps_q = None
        self._music_err = ""
        self._ps_lock = threading.Lock()

        self.update_floor()
        self.overlay_hwnd = self.apply_exstyle(self.overlay, True)
        self.trace_once(self.theme, "self_update_state_text", lambda *a: self.update_state_text())
        self.load_choices()
        for v in self.saved_vars().values():
            self.trace_once(v, "self_schedule_save", lambda *a: self.schedule_save())
        self.root.bind("<Escape>", lambda e: self.close_panel())
        self.root.after(400, self.panel_composited)
        self.root.bind_all("<MouseWheel>", self.on_wheel)
        self.root.bind_all("<B1-Motion>", self.panel_busy, add="+")   # повзунки й смуга прокрутки
        self.root.bind("<Configure>", self.on_window_move, add="+")   # вікно тягнуть по екрану
        self.root.bind_all("<Button-4>", self.on_wheel)
        self.root.bind_all("<Button-5>", self.on_wheel)
        ICON_STYLE["purple"] = self.avatar_purple.get()
        self.logo_img = icon_photo(self.ui_px(44))
        self.app_icons = [icon_photo(64), icon_photo(32)]
        self.root.iconphoto(True, *self.app_icons)
        try:                                   # DPI потрібен уже панелі: Tk масштабує лише шрифти
            self._dpi = max(1.0, min(3.0, self.root.winfo_fpixels("1i") / 96.0))
        except tk.TclError:
            self._dpi = 1.0
        self.build_panel()
        self.build_countdown_widget()
        self.trace_once(self.countdown_size, "rebuild_countdown",
                        lambda *a: self.root.after_idle(self.rebuild_countdown_widget))
        self.build_clock_widget()
        self.build_forecast_widget()
        for v in (self.name_on, self.name_size, self.name_color, self.name_fx,
                  self.name_cyr, self.name_auto):
            self.trace_once(v, "self_root_after_idle_self_on_name_change", lambda *a: self.root.after_idle(self.on_name_change))
        self.trace_once(self.over_apps, "self_root_after_idle_self_widgets_to_desktop", lambda *a: self.root.after_idle(self.widgets_to_desktop))
        self.build_music_widget()
        self.root.after(300, self.clock_tick)
        for var in (self.countdown_on, self.countdown_palette, self.countdown_pinned,
                    self.custom_holiday_name, self.custom_holiday_at, self.over_apps):
            self.trace_once(var, "countdown_refresh", self.request_countdown_refresh)
        self.root.after(50, self.countdown_tick)       # власний щосекундний таймер картки
        if self.wall_on.get():
            self.root.after(300, self.set_wall)       # фон — одразу після запуску
        if self.autostart.get():
            set_autostart(True)                       # оновити шлях, якщо файл перенесли
        self.tray = None
        self._tray_hint = False
        if Tray is not None:
            try:
                self.tray = Tray(f"Nimbo — погода на робочому столі (збірка {BUILD})")
                if not self.tray.hwnd:
                    self.tray = None
            except Exception:
                self.tray = None
        self.root.after(200, self.poll_tray)
        self.root.after(500, self.poll_hotkeys)
        self.root.after(20000, self.chime_tick)
        if "--background" in sys.argv:              # після ввімкнення ПК — лише погода
            if self.tray:
                self._tray_hint = True
                self.root.withdraw()
            else:
                self.root.iconify()
        if self.seen_build != BUILD:                 # після оновлення — один раз «Що нового»
            self.seen_build = BUILD
            self.show_page("whatsnew")
            self.schedule_save()
        self.root.after(400, self.toggle_game)        # гра працює весь час
        self.bind_mouse()
        self.rebuild()
        self._screen_sig = screen_metrics()
        self._display_due = 0.0
        self.root.after(1000, self.display_tick)
        self.root.after(1200, lambda: self.ensure_play_snow(fill=True))
        self.root.after(2500, self.play_snow_tick)
        self.loop()

    # ---------- зміна роздільної здатності ----------
    def display_tick(self):
        try:
            sig = screen_metrics()
            if sig is not None:
                now = time.monotonic()
                if sig != self._screen_sig:
                    self._screen_sig = sig
                    self._display_due = now + 1.0
                elif self._display_due and now >= self._display_due:
                    self._display_due = 0.0
                    self.apply_display_change(sig)
        except Exception:
            self.log_error("display_tick")
        self.root.after(1000, self.display_tick)

    _display_busy = False

    def apply_display_change(self, sig):
        w, h = sig[0], sig[1]
        if (w, h) == (self.W, self.H) or self._display_busy:
            return
        self._display_busy = True
        try:
            self._apply_display_change(w, h)
        finally:
            self._display_busy = False

    def _apply_display_change(self, w, h):
        self.W, self.H = w, h
        self.overlay.geometry(f"{w}x{h}+0+0")
        self.canvas.configure(width=w, height=h)
        n = w // BIN + 2
        self.ncols = n
        self.heap = (self.heap + [0.0] * n)[:n]
        self.heap_vis = (self.heap_vis + [True] * n)[:n]
        self.heap_cap = (self.heap_cap + [1e9] * n)[:n]
        for f in self.flakes:
            if f.x > w:
                f.x = random.uniform(0, w)
            if f.y > h:
                self.reset_flake(f)
        for o in self.objects.values():
            if not getattr(o, "ledge", None) and o.x > w - 20:
                self.canvas.move(o.tag, w - 20 - o.x, 0)
                o.x = w - 20
        self.ledges.clear()
        self.reset_ledge_items()
        watcher = self.__dict__.get("_win_watcher")
        if watcher is not None:
            watcher.publish([])               # застарілий знімок вікон не потрібен
        self._fg_sig = None
        self.catcher_geo = None
        self.catcher_sig = None
        self.update_floor()
        self.refresh_windows()
        self.update_catcher()
        self._litter_key = ()
        self.heap_dirty = True
        self.draw_heap()
        # віджети й картка відліку: перемалювати й повернути в межі екрана
        self._countdown_position = None
        for step in (lambda: self.clock_redraw(force=True),
                     lambda: self.forecast_redraw(force=True),
                     lambda: self.music_redraw(force=True),
                     lambda: self.countdown_bounds(refresh=True),
                     self.sync_countdown):
            try:
                step()
            except Exception:
                self.log_error("display_change")

    # ---------- стилі вікон Windows ----------
    def apply_exstyle(self, win, transparent):
        """Не в Alt+Tab, не забирає фокус; transparent=True — кліки проходять наскрізь."""
        if sys.platform != "win32":
            return None
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
            style = u.GetWindowLongW(hwnd, -20)
            style |= 0x80000 | 0x80 | 0x08000000   # LAYERED | TOOLWINDOW | NOACTIVATE
            if transparent:
                style |= 0x20
            else:
                style &= ~0x20
            u.SetWindowLongW(hwnd, -20, style)
            return int(hwnd)
        except Exception:
            return None

    # ---------- допоміжне про тему ----------
    def pile_theme(self):
        """Тема, з якої беремо кучугури: у режимі «Без погоди» це завжди сніг."""
        return "snow" if self.no_weather else self.theme.get()

    def snow_mode(self):
        """Чи можна ліпити зі снігу: тема «Сніг» або картка «Без погоди»."""
        return self.no_weather or self.theme.get() == "snow"

    def piles(self):
        return not self.no_pile.get() and THEME[self.pile_theme()]["pile"] is not None

    def pc(self):
        return THEME[self.pile_theme()]["pile"] or "#ffffff"

    def pe(self):
        return THEME[self.pile_theme()]["edge"]

    def ensure_play_snow(self, fill=False):
        """«Без погоди»: сніжинки не падають, тож сніг для гри лежить одразу
        й потроху повертається після лопати, куль чи машини."""
        if not self.no_weather or not self.running or not self.heap_on():
            return
        goal = self.pile_depth.get() * 1.2
        heap, cap = self.heap, self.heap_cap
        same = len(cap) == len(heap)
        changed = False
        for i in range(len(heap)):
            top = min(goal, cap[i]) if same else goal
            if heap[i] < top:
                heap[i] = top if fill else min(top, heap[i] + 0.7)
                changed = True
        if changed:
            self.heap_dirty = True
            self._heap_pending = True
            if fill:
                self.draw_heap()

    def play_snow_tick(self):
        try:
            if not (self.rolling or self.dragging):
                self.ensure_play_snow()
        except Exception:
            pass
        try:
            self.root.after(1500, self.play_snow_tick)
        except tk.TclError:
            pass

    def heap_on(self):
        return self.piles() and (self.game.get() or self.on_taskbar.get())

    def under_window(self, x, y):
        """Точка лежить над вікном якоїсь програми (а не над робочим столом)."""
        for (_, l, t_, r, b_) in self.wins:
            if l <= x < r and t_ <= y < b_:
                return True
        return False

    def covered(self, x, y):
        for l, t, r, b in self.cover:
            if l <= x < r and t <= y < b:
                return True
        return False

    def occlude(self, mask_tag, items_tag, above, top_pad=0, box=None, grid=0):
        """Вікна програм лягають ПОВЕРХ об'єкта (він «позаду»): частини вікон над ним заливаємо
        прозорим кольором оверлея, і крізь них видно саме вікно. Об'єкт не зникає, а лише
        ховається за вікном там, де воно його перекриває.
        top_pad — на скільки px опустити верхній край вікна для маски (щоб істота, що стоїть
        на краю вікна, не відрізалась по лапах).
        box — готовий прямокутник об'єкта (без дорогого cv.bbox по сотнях елементів);
        grid — округлити його назовні до сітки, щоб маска не перебудовувалась щокадру.
        Маска перебудовується лише коли змінилась область або список вікон, а в інші кадри
        її лише піднімають над об'єктом — це майже безкоштовно для ЦП."""
        cv = self.canvas
        occ = self.__dict__.setdefault("_occ", {})
        if not self.wins or self.over_apps.get():
            if occ.pop(mask_tag, None) is not None:
                cv.delete(mask_tag)
            return
        if box is None:
            box = cv.bbox(*items_tag) if isinstance(items_tag, tuple) else cv.bbox(items_tag)
        if not box:
            if occ.pop(mask_tag, None) is not None:
                cv.delete(mask_tag)
            return
        x0, y0, x1, y1 = box
        if grid:
            x0, y0 = math.floor(x0 / grid) * grid, math.floor(y0 / grid) * grid
            x1, y1 = math.ceil(x1 / grid) * grid, math.ceil(y1 / grid) * grid
        key = (x0, y0, x1, y1, top_pad)
        st = occ.get(mask_tag)
        if st and st[0] == key and st[1] is self.wins:
            if not st[2]:
                return                              # вікна не перекривають — маска не потрібна
            if cv.find_withtag(mask_tag):
                cv.tag_raise(mask_tag, above)       # лише тримаємо маску над об'єктом
                return
        cv.delete(mask_tag)
        made = False
        for (_, l, t, r, b) in self.wins:
            t += top_pad
            a, c, d, e = max(l, x0), max(t, y0), min(r, x1), min(b, y1)
            if a < d and c < e:
                cv.create_rectangle(a, c, d, e, fill=KEY, outline="", tags=(mask_tag,))
                made = True
        occ[mask_tag] = (key, self.wins, made)
        if made:
            cv.tag_raise(mask_tag, above)

    def box_under_window(self, x0, y0, x1, y1):
        """Прямокутник (x0, y0)-(x1, y1) хоч трохи перекритий вікном програми.
        Машина, лисиця тощо живуть лише на робочому столі, тож ховаємо їх повністю,
        щойно будь-яке вікно залазить на них (а не лише вікно над їхнім центром)."""
        if x0 > x1:
            x0, x1 = x1, x0
        for (_, l, t, r, b) in self.wins:
            if l < x1 and x0 < r and t < y1 and y0 < b:
                return True
        if not self.over_apps.get():
            for (l, t, r, b) in self.cover:
                if l < x1 and x0 < r and t < y1 and y0 < b:
                    return True
        return False

    def widget_layer(self, win):
        """Віджет на рівні робочого столу: будь-яке вікно (і панель Nimbo) лягає ЗВЕРХУ.
        Лише з «поверх програм» віджети тримаються над усім."""
        if win is None:
            return
        top = bool(self.over_apps.get())
        try:
            if not win.winfo_ismapped():
                return
            if bool(int(win.attributes("-topmost"))) != top:
                win.attributes("-topmost", top)
        except (tk.TclError, ValueError):
            return
        if top or sys.platform != "win32":
            return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
            # HWND_BOTTOM, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
            u.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        except Exception:
            pass

    def widgets_to_desktop(self):
        for w_ in (self.clock_win, self.forecast_win, self.music_win,
                   self.countdown_window if self._cd_shown else None):
            self.widget_layer(w_)

    def widget_blocked(self, rect, dragging=False):
        """Віджети не ховаються біля вікон і під ними — завжди лишаються на місці."""
        return False

    def widget_fade(self, win, key, near):
        """Під час перетягування біля вікна віджет напівпрозорий — підказка, що він сховається."""
        a = 0.35 if near else 1.0
        if self._wfade.get(key) == a:
            return
        self._wfade[key] = a
        try:
            win.attributes("-alpha", a)
        except tk.TclError:
            pass

    def window_at(self, x, y):
        """Індекс найвищого (у Z-order) вікна програми, що містить точку (x, y), або None.
        self.wins відсортовано зверху вниз, тож перше влучання — і є верхнє вікно."""
        for i, (_, l, t, r, b) in enumerate(self.wins):
            if l <= x < r and t <= y < b:
                return i
        return None

    def blocked_above(self, x, y, z):
        """Точку (x, y) закриває вікно, що лежить ВИЩЕ за вікно з індексом z."""
        i = self.window_at(x, y)
        return i is not None and i < z

    def blocked_above_box(self, x0, y0, x1, y1, z):
        """Чи перекриває ділянку снігу вікно, що лежить вище за цільове."""
        for i, (_, l, t, r, b) in enumerate(self.wins):
            if i < z and l < x1 and x0 < r and t < y1 and y0 < b:
                return True
        return False

    # ---------- панель (у стилі Nimbo: бокове меню + картки) ----------
    def ui_font(self, size=10, bold=False):
        fam = self.__dict__.get("_ui_family")
        if fam is None:
            here = os.path.dirname(os.path.abspath(__file__))
            if os.name == "nt":                     # Inter поруч із програмою (.ttf) — без встановлення
                for name in os.listdir(here):
                    if name.lower().startswith("inter") and name.lower().endswith((".ttf", ".otf")):
                        ctypes.windll.gdi32.AddFontResourceExW(os.path.join(here, name), 0x10, 0)
            have = set(tkfont.families(self.root))
            fam = self._ui_family = next((n for n in ("Inter", "Inter 18pt") if n in have), "")
        if fam:
            return (fam, size, "bold") if bold else (fam, size)
        return ("Segoe UI Semibold" if bold else "Segoe UI", size)

    def trace_once(self, var, key, fn):
        """Підписка «write», що не дублюється: повторний виклик з тим самим key
        замінює попередню, а не додає ще одну."""
        reg = self.__dict__.setdefault("_trace_reg", {})
        k = (str(var), key)
        old = reg.pop(k, None)
        if old is not None:
            try:
                old[0].trace_remove("write", old[1])
            except tk.TclError:
                pass
        reg[k] = (var, var.trace_add("write", fn))

    def watch(self, var, fn):
        tid = var.trace_add("write", lambda *a: fn())
        self._traces.append((var, tid))

    def ui_px(self, v):
        """Піксельний розмір із урахуванням DPI (Tk масштабує лише шрифти, не фрейми й канви)."""
        return max(1, int(round(v * getattr(self, "_dpi", 1.0))))

    def ui_group(self, parent, title=None):
        C = self.C
        if title:
            head = tk.Frame(parent, bg=C["bg"])
            head.pack(fill="x", padx=24, pady=(26, 9))          # заголовок вирівняний по лівому краю картки
            tk.Frame(head, bg=C["accent"], width=self.ui_px(4)).pack(side="left", fill="y",
                                                                    padx=(2, 9), pady=3)
            tk.Label(head, text=title, bg=C["bg"], fg=C["fg"], font=self.ui_font(12, True),
                     anchor="w").pack(side="left")
            self.ui_fade_line(head).pack(side="left", fill="x", expand=True, padx=(12, 2))
        g = tk.Frame(parent, bg=C["card"])
        round_corners(g, self.ui_px(14), parent["bg"], C["card"], C["line"])
        g.pack(fill="x", padx=24, pady=(0 if title else 14, 0))
        g._rows = 0
        return g

    def ui_fade_line(self, parent):
        """Тонка лінія, що плавно згасає від акценту до тла (заголовки груп)."""
        C = self.C
        h = max(2, self.ui_px(2))
        cv = tk.Canvas(parent, height=h, bg=parent["bg"], highlightthickness=0)

        def draw(_e=None):
            w = cv.winfo_width()
            cv.delete("all")
            if w < 8:
                return
            n = 24
            for i in range(n):
                col = mix_hex(C["accent"], C["bg"], min(1.0, 0.35 + 0.65 * i / (n - 1)))
                cv.create_rectangle(w * i / n, 0, w * (i + 1) / n + 1, h, fill=col, outline="")
        cv.bind("<Configure>", draw)
        return cv

    def ui_row(self, group, title, sub=None, subvar=None):
        C = self.C
        if group._rows:
            tk.Frame(group, bg=C["line"], height=1).pack(fill="x", padx=18)
        group._rows += 1
        row = tk.Frame(group, bg=C["card"], padx=18, pady=10)
        row.pack(fill="x")
        left = tk.Frame(row, bg=C["card"])
        left.pack(side="left", fill="y")
        tk.Label(left, text=title, bg=C["card"], fg=C["fg"], font=self.ui_font(10, True),
                 anchor="w").pack(anchor="w")
        if sub or subvar:
            tk.Label(left, text=sub or "", textvariable=subvar, bg=C["card"], fg=C["muted"],
                     font=self.ui_font(9), anchor="w", justify="left",
                     wraplength=self.ui_px(330)).pack(anchor="w", pady=(2, 0))
        right = tk.Frame(row, bg=C["card"])
        right.pack(side="right", padx=(12, 0))
        return right

    def ui_block(self, group):
        """Рядок на всю ширину (для сітки кнопок, тексту тощо)."""
        C = self.C
        if group._rows:
            tk.Frame(group, bg=C["line"], height=1).pack(fill="x", padx=18)
        group._rows += 1
        f = tk.Frame(group, bg=C["card"], padx=18, pady=12)       # ті самі 18 px, що й у ui_row
        f.pack(fill="x")
        return f

    def ui_chips(self, parent, options, get, put, watch=(), cols=None):
        """Сегментований вибір у капсулі: активний пункт залитий блакитним відтінком."""
        C, s = self.C, self.ui_px
        cols = cols or len(options)
        box = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, takefocus=False)
        inner = tk.Frame(box, bg=C["seg"])
        bold = tkfont.Font(root=box, font=self.ui_font(9, True))
        widths = [max((bold.measure(t) for i, (_, t) in enumerate(options) if i % cols == c),
                      default=0) + 2 * s(12) for c in range(cols)]
        buttons = {}

        def refresh():
            cur = get()
            for k, b in buttons.items():
                b.look["on"] = k == cur
                b.config(font=self.ui_font(9, k == cur))

        for i, (key, text) in enumerate(options):
            b = RoundButton(inner, C, self.ui_font(9), radius=99, px=s(12), py=s(4), glow=s(2),
                            min_w=widths[i % cols], quiet=True, text=text,
                            command=lambda k=key: (put(k), refresh()))
            b.grid(row=i // cols, column=i % cols, sticky="ew")
            buttons[key] = b
        for v in watch:
            self.watch(v, refresh)
        refresh()
        inner.update_idletasks()
        p = s(5)
        W, H = inner.winfo_reqwidth() + 2 * p, inner.winfo_reqheight() + 2 * p
        box.config(width=W, height=H)
        box.create_image(0, 0, anchor="nw", image=round_image(
            box, W, H, s(18), parent["bg"], C["seg"], C["seg_line"]))
        box.create_window(p, p, window=inner, anchor="nw")
        return box

    def ui_switch(self, parent, var, command=None):
        C, s = self.C, self.ui_px
        W, H, g, k = s(52), s(30), s(3), s(18)
        bg = parent["bg"]
        cv = tk.Canvas(parent, width=W, height=H, bg=bg, highlightthickness=0,
                       cursor="hand2", takefocus=True)
        track = cv.create_image(0, 0, anchor="nw")
        knob = cv.create_image(0, 0)
        st = {"hover": False, "focus": False}

        def draw(*_):
            on = bool(var.get())
            fill = (C["accent_hover"] if st["hover"] else C["accent"]) if on else C["seg"]
            border = fill if on else C["muted"]
            glow = C["accent"] if (st["hover"] or st["focus"]) else None
            cv.itemconfigure(track, image=round_image(cv, W, H, H, bg, fill, border, 1, glow, g))
            dot = C["accent_fg"] if on else C["muted"]
            cv.itemconfigure(knob, image=round_image(cv, k, k, k, fill, dot))
            cv.coords(knob, W - H / 2 if on else H / 2, H / 2)

        def click(e=None):
            var.set(not var.get())
            if command:
                command()
            return "break"

        def set_state(**kw):
            st.update(kw)
            draw()

        for seq in ("<Button-1>", "<space>", "<Return>"):
            cv.bind(seq, click)
        cv.bind("<Enter>", lambda e: set_state(hover=True))
        cv.bind("<Leave>", lambda e: set_state(hover=False))
        cv.bind("<FocusIn>", lambda e: set_state(focus=True))
        cv.bind("<FocusOut>", lambda e: set_state(focus=False))
        self.watch(var, draw)
        draw()
        return cv

    def ui_slider(self, parent, var, lo, hi, command=None, width=200):
        C = self.C
        s = self.ui_px
        width, height = s(width), s(28)
        cv = tk.Canvas(parent, width=width, height=height, bg=parent["bg"],
                       highlightthickness=0, cursor="hand2", takefocus=True)
        pad, cy, kr = s(12), height / 2, s(7)
        cv.create_line(pad, cy, width - pad, cy, width=s(4), capstyle="round", fill=C["track"])
        fill_ = cv.create_line(pad, cy, pad, cy, width=s(4), capstyle="round", fill=C["accent"],
                               state="hidden")
        ring = cv.create_oval(0, 0, 0, 0, outline=C["ring"], width=s(2), state="hidden")   # фокус
        knob = cv.create_oval(0, 0, 0, 0, fill=C["accent"], outline=parent["bg"], width=s(2))
        st = {"hover": False, "focus": False}

        def draw(*_):
            try:
                t = (float(var.get()) - lo) / (hi - lo)
            except (tk.TclError, ValueError):
                return
            t = max(0.0, min(1.0, t))
            x = pad + t * (width - 2 * pad)
            r = kr + (s(1) if st["hover"] else 0)
            cv.coords(fill_, pad, cy, x, cy)
            cv.itemconfigure(fill_, state="normal" if x > pad else "hidden")
            cv.coords(knob, x - r, cy - r, x + r, cy + r)
            rr = r + s(3)
            cv.coords(ring, x - rr, cy - rr, x + rr, cy + rr)
            cv.itemconfigure(ring, state="normal" if st["focus"] or st["hover"] else "hidden",
                             outline=C["ring"] if st["focus"]
                             else mix_hex(parent["bg"], C["accent"], 0.4), width=s(3))

        def assign(v, motion=False):
            nv = int(round(v)) if isinstance(var, tk.IntVar) else v
            if motion and isinstance(var, tk.IntVar) and var.get() == nv:
                return                       # те саме ціле значення — не смикаємо налаштування
            var.set(nv)
            if command:
                command(v)

        def drag(e, motion=False):
            t = max(0.0, min(1.0, (e.x - pad) / (width - 2 * pad)))
            assign(lo + t * (hi - lo), motion)

        cv.bind("<Button-1>", lambda e: drag(e))
        cv.bind("<B1-Motion>", lambda e: drag(e, True))

        def adjust_key(event):
            current = float(var.get())
            if event.keysym == "Home":
                value = lo
            elif event.keysym == "End":
                value = hi
            else:
                big = event.keysym in ("Prior", "Next")
                direction = -1 if event.keysym in ("Left", "Down", "Next") else 1
                value = current + direction * (hi - lo) / (10 if big else 100)
            value = max(lo, min(hi, value))
            assign(value)
            return "break"

        for key in ("Left", "Down", "Right", "Up", "Home", "End", "Prior", "Next"):
            cv.bind(f"<{key}>", adjust_key)

        def set_state(**kw):
            st.update(kw)
            draw()

        cv.bind("<Enter>", lambda e: set_state(hover=True))
        cv.bind("<Leave>", lambda e: set_state(hover=False))
        cv.bind("<FocusIn>", lambda e: set_state(focus=True))
        cv.bind("<FocusOut>", lambda e: set_state(focus=False))
        self.watch(var, draw)
        draw()
        return cv

    def ui_slider_row(self, group, title, var, lo, hi, formatter, command=None):
        """Додати повзунок із поточним значенням у спільному рядку налаштувань."""
        value = tk.StringVar()
        row = self.ui_row(group, title)
        tk.Label(row, textvariable=value, width=10, anchor="e", bg=row["bg"],
                 fg=self.C["accent"], font=self.ui_font(10, True)).pack(side="right")
        self.ui_slider(row, var, lo, hi, command=command).pack(side="right")
        self.watch(var, lambda: value.set(formatter(var.get())))
        value.set(formatter(var.get()))

    def ui_button(self, parent, text, command, accent=False):
        s = self.ui_px
        return RoundButton(parent, self.C, self.ui_font(9, True), accent=accent, radius=s(8),
                           px=s(16), py=s(6), glow=s(3), text=text, command=command)

    def ui_entry(self, parent, var, width=20):
        C = self.C
        return tk.Entry(parent, textvariable=var, width=width, bg=C["seg"], fg=C["fg"],
                        insertbackground=C["fg"], relief="flat", bd=5,
                        highlightthickness=1, highlightbackground=C["seg_line"],
                        highlightcolor=C["accent"], font=self.ui_font(10))

    def ui_note(self, parent, text=None, var=None, err=False):
        C = self.C
        return tk.Label(parent, text=text or "", textvariable=var, bg=parent["bg"],
                        fg=C["err"] if err else C["muted"], font=self.ui_font(9),
                        justify="left", anchor="w", wraplength=self.ui_px(560))

    def draw_logo(self, parent):
        px = self.ui_px
        cv = tk.Canvas(parent, width=px(196), height=px(60), bg=self.C["side"], highlightthickness=0)
        cv.create_image(px(6), px(8), image=self.logo_img, anchor="nw")
        cv.create_text(px(60), px(31), text="nimbo", anchor="w",
                       fill=self.C["accent"] if self.C is not UI_LIGHT else "#1676b8",
                       font=self.ui_font(22, True))
        return cv

    def nav_icon(self, parent, color, glyph, bg, size=26, active=False):
        """Плитка у власному кольорі розділу: напівпрозора в меню, яскрава — коли розділ відкрито."""
        size = self.ui_px(size)
        cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0)
        r, n = max(6, size * 0.3), size
        pts = [r, 0, n - r, 0, n, 0, n, r, n, n - r, n, n, n - r, n, r, n,
               0, n, 0, n - r, 0, r, 0, 0]
        cv.create_polygon(pts, smooth=True, outline="", tags="tile")
        cv.create_text(n / 2, n / 2, text=glyph, font=("Segoe UI Symbol", 11 if size < self.ui_px(34) else 16),
                       tags="glyph")
        cv._tint = color
        self.nav_icon_paint(cv, active)
        return cv

    def nav_icon_paint(self, cv, active):
        C = self.C
        color = getattr(cv, "_tint", C["accent"])
        light = C is UI_LIGHT
        if active:
            fill, glyph = color, "#ffffff"
        else:
            fill = mix_hex(color, C["side"], 0.86 if light else 0.78)
            glyph = mix_hex(color, "#000000", 0.25) if light else mix_hex(color, "#ffffff", 0.25)
        if getattr(cv, "_state", None) != (fill, glyph):
            cv._state = (fill, glyph)
            cv.itemconfigure("tile", fill=fill)
            cv.itemconfigure("glyph", fill=glyph)

    def greeting(self):
        hr = datetime.datetime.now().hour
        hi = ("Доброго ранку!" if 5 <= hr < 12 else "Доброго дня!" if hr < 18
              else "Доброго вечора!" if hr < 23 else "Доброї ночі!")
        return hi + " Свіжий сніг чи щось сонячніше?"

    _panel_job = None
    _panel_building = False

    def schedule_panel_rebuild(self, delay=10):
        """Кілька швидких кліків (тема, мова, аватарка) дають ОДНУ перебудову панелі."""
        if self._panel_job is None:
            self._panel_job = self.root.after(delay, self._run_panel_rebuild)

    def _run_panel_rebuild(self):
        self._panel_job = None
        if self._panel_building or not getattr(self, "running", True):
            return
        self._panel_building = True
        try:
            self.build_panel()
        finally:
            self._panel_building = False

    def build_panel(self):
        self.C = (UI_PURPLE if self.panel_purple.get() else
                  UI_DARK if self.panel_dark.get() else UI_LIGHT)
        C = self.C
        for var, tid in self._traces:
            try:
                var.trace_remove("write", tid)
            except tk.TclError:
                pass
        self._traces = []
        if getattr(self, "ui", None) is not None:
            self.ui.destroy()
            root_name = str(self.root)               # картинки старої панелі більше не потрібні
            for k in [k for k in _ROUND_CACHE if k[0] == root_name]:
                del _ROUND_CACHE[k]
        self.root.configure(bg=C["bg"])
        self.ui = tk.Frame(self.root, bg=C["bg"])
        self.ui.pack(fill="both", expand=True)

        # --- бокове меню ---
        side = tk.Frame(self.ui, bg=C["side"], width=self.ui_px(224),
                        highlightthickness=0)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(self.ui, bg=C["line"], width=1).pack(side="left", fill="y")   # тонка межа
        self.draw_logo(side).pack(anchor="w", padx=12, pady=(14, 12))
        self.build_search(side)
        self.nav = {}
        self.nav_ind = {}
        self.nav_halo = {}
        self._nav_hov = None
        gp, inset = self.ui_px(NAV_GLOW), self.ui_px(NAV_INSET)
        for key, (title, _, color, glyph) in PAGES.items():
            title = self.page_title_text(key, title)
            # підкладка: на ній малюється заокруглена плитка зі світінням навколо
            holder = tk.Frame(side, bg=C["side"], cursor="hand2")
            holder.pack(fill="x", padx=max(0, self.ui_px(10) - gp), pady=0)
            halo = tk.Label(holder, bd=0, padx=0, pady=0, bg=C["side"], cursor="hand2")
            halo.place(x=0, y=0, relwidth=1, relheight=1)
            item = tk.Frame(holder, bg=C["side"], cursor="hand2", padx=6, pady=0,
                            takefocus=True)
            item.pack(fill="x", padx=gp + inset, pady=gp + inset)
            holder._size = None
            holder.bind("<Configure>", lambda e, k=key: self.nav_resized(k, e.width, e.height))
            self.nav_halo[key] = (holder, halo)
            ind = tk.Frame(item, bg=C["side"], width=3)          # смужка активної вкладки
            ind.pack(side="left", fill="y", padx=(0, 8))
            self.nav_ind[key] = ind
            ic = self.nav_icon(item, color, glyph, C["side"])
            ic.pack(side="left")
            lb = tk.Label(item, text=title, bg=C["side"], fg=C["fg"], font=self.ui_font(10),
                          padx=10)
            lb.pack(side="left")
            for w in (holder, halo, item, ic, lb):
                w.bind("<Button-1>", lambda e, k=key: self.show_page(k))
                w.bind("<Return>", lambda e, k=key: self.show_page(k))
                w.bind("<space>", lambda e, k=key: self.show_page(k))
                w.bind("<Enter>", lambda e, k=key: self.nav_hover(k, True))
                w.bind("<Leave>", lambda e, k=key: self.nav_hover(k, False))
            self.nav[key] = (item, ic, lb)
        foot = tk.Frame(side, bg=C["side"])
        foot.pack(side="bottom", fill="x", padx=14, pady=16)
        pill = tk.Frame(foot, bg=C["soft"], padx=12, pady=8, highlightthickness=1,
                        highlightbackground=C["line"])
        pill.pack(fill="x", pady=(0, 6))
        tk.Label(pill, text="●", bg=C["soft"], fg=C["ok"],
                 font=self.ui_font(8)).pack(side="left", padx=(0, 7))
        tk.Label(pill, textvariable=self.state_text, bg=C["soft"], fg=C["fg"],
                 font=self.ui_font(10, True), anchor="w").pack(side="left")
        tk.Label(foot, text=f"Nimbo · {BUILD}", bg=C["side"], fg=C["muted"],
                 font=self.ui_font(9), anchor="w").pack(fill="x", pady=(4, 0))
        if not hasattr(self, "mem_text"):
            self.mem_text = tk.StringVar(value="")
        mb0 = process_mem_mb()
        if mb0 is not None and not self.mem_text.get():
            self.mem_text.set(f"ОЗП: {mb0:.0f} МБ")
        tk.Label(foot, textvariable=self.mem_text, bg=C["side"], fg=C["muted"],
                 font=self.ui_font(9), anchor="w").pack(fill="x", pady=(0, 4))
        self.update_badge = tk.Label(foot, text="", bg=C["side"], fg=C["accent"], cursor="hand2",
                                     font=self.ui_font(9, True), anchor="w")
        self.update_badge.bind("<Button-1>", lambda e: self.show_page("update"))
        self.update_badge_sync()
        self.break_link = tk.Label(foot, text="", bg=C["side"], fg=C["muted"], cursor="hand2",
                                   font=self.ui_font(9), anchor="w")
        self.break_link.pack(anchor="w")
        self.break_link.bind("<Button-1>", lambda e: self.take_break())
        self.break_link.bind("<Enter>", lambda e: self.break_link.config(fg=C["accent"]))
        self.break_link.bind("<Leave>", lambda e: self.break_link.config(fg=C["muted"]))

        # --- права частина з прокруткою ---
        main = tk.Frame(self.ui, bg=C["bg"])
        main.pack(side="left", fill="both", expand=True)
        # yscrollincrement=1: прокрутка по пікселях, тож колесо можна анімувати плавно
        self.scroll = tk.Canvas(main, bg=C["bg"], highlightthickness=0, yscrollincrement=1)
        self.scrollbar = SlimScroll(main, self.panel_yview, C["bg"], C["track"], C["accent"],
                                    width=self.ui_px(12))
        self.scrollbar.pack(side="right", fill="y")
        self.scroll.configure(yscrollcommand=self.scrollbar.set)
        self.scroll.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(self.scroll, bg=C["bg"])
        win = self.scroll.create_window((0, 0), window=inner, anchor="nw")
        self._region_job = None
        self._scroll_w = None
        self._scroll_goal = None

        max_w = self.ui_px(PANEL_MAX_W)

        def sync_scroll(*_):
            self._region_job = None
            try:
                if self._scroll_w:
                    # на широкому екрані вміст — охайна колонка по центру, а не розтягнутий до країв
                    w = min(self._scroll_w, max_w)
                    self.scroll.itemconfigure(win, width=w)
                    self.scroll.coords(win, (self._scroll_w - w) // 2, 0)
                box = self.scroll.bbox("all")
                if box:
                    self.scroll.configure(scrollregion=(0, box[1], max(self._scroll_w or 0, box[2]),
                                                        box[3]))
            except tk.TclError:
                pass

        def queue_sync(e=None):            # при зміні розміру подій багато — перебудова раз за цикл
            if e is not None and e.widget is self.scroll:
                self._scroll_w = e.width
            if self._region_job is None:
                self._region_job = self.root.after_idle(sync_scroll)

        inner.bind("<Configure>", queue_sync)
        self.scroll.bind("<Configure>", queue_sync)
        self.banner = tk.Canvas(inner, height=BANNER_H, width=1, bg=C["bg"], highlightthickness=0)
        self.banner.pack(fill="x", padx=24, pady=(16, 0))
        def banner_resized(e):
            self.banner.coords("pic", e.width // 2, 0)
            if e.width != getattr(self, "_banner_w", None):
                job = getattr(self, "_banner_job", None)
                if job:
                    self.root.after_cancel(job)
                self._banner_job = self.root.after(200, self._banner_refit)

        self.banner.bind("<Configure>", banner_resized)
        head = tk.Frame(inner, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(16, 0))
        self.page_icon_box = tk.Frame(head, bg=C["bg"])
        self.page_icon_box.pack(side="left", padx=(0, 14))
        self.page_icon = None
        # швидкі дії — під рукою на кожній сторінці
        quick = tk.Frame(head, bg=C["bg"])
        quick.pack(side="right", anchor="n", pady=(2, 0))
        self.quick_snow = self.ui_button(quick, "Насипати снігу", self.add_snow, accent=True)
        self.quick_snow.pack(side="right")
        self.quick_weather = self.ui_button(quick, "Без погоди", self.quick_weather_toggle)
        self.quick_weather.pack(side="right", padx=6)
        self.quick_pause = self.ui_button(quick, "Пауза", self.toggle_pause)
        self.quick_pause.pack(side="right")
        titles = tk.Frame(head, bg=C["bg"])
        titles.pack(side="left", fill="x", expand=True)
        self.page_title = tk.Label(titles, bg=C["bg"], fg=C["fg"], font=self.ui_font(20, True),
                                   anchor="w")
        self.page_title.pack(anchor="w")
        self.page_sub = tk.Label(titles, bg=C["bg"], fg=C["muted"], font=self.ui_font(10),
                                 anchor="w")
        self.page_sub.pack(anchor="w", pady=(3, 0))
        titles.bind("<Configure>", lambda e: self.page_sub.configure(wraplength=max(120, e.width), justify="left"))
        self.pages = {}
        for key in PAGES:
            f = tk.Frame(inner, bg=C["bg"])
            getattr(self, "page_" + key)(f)
            tk.Frame(f, bg=C["bg"], height=24).pack()
            self.pages[key] = f
        self.show_page(self.page)
        self.refresh_pause_ui()
        self.dark_titlebar()

    def build_search(self, side):
        C = self.C
        row = tk.Frame(side, bg=C["soft"], highlightthickness=1,
                       highlightbackground=C["line"], highlightcolor=C["accent"])
        row.pack(fill="x", padx=14, pady=(0, 10))
        tk.Label(row, text="⌕", bg=C["soft"], fg=C["muted"],
                 font=self.ui_font(12)).pack(side="left", padx=(8, 4))
        ent = tk.Entry(row, bg=C["soft"], fg=C["fg"], insertbackground=C["fg"], bd=0,
                       highlightthickness=0, font=self.ui_font(10))
        ent.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))
        state = {"q": "", "i": -1}

        def text_of(w):
            try:
                if isinstance(w, tk.Canvas):
                    return " ".join(w.itemcget(i, "text") for i in w.find_all()
                                    if w.type(i) == "text")
                return str(w.cget("text"))
            except tk.TclError:
                return ""

        def walk(w):
            yield w
            for child in w.winfo_children():
                yield from walk(child)

        def find(_e=None):
            q = ent.get().strip().casefold()
            if not q:
                return
            hits = [(k, w) for k, f in self.pages.items() for w in walk(f)
                    if q in text_of(w).casefold()]
            if not hits:
                row.config(highlightbackground="#e5484d")
                return
            row.config(highlightbackground=C["line"])
            state["i"] = (state["i"] + 1) % len(hits) if q == state["q"] else 0
            state["q"] = q
            key, w = hits[state["i"]]
            self.show_page(key)
            self.root.update_idletasks()
            inner = self.pages[key].master
            y = w.winfo_rooty() - inner.winfo_rooty() - 80
            self.scroll.yview_moveto(max(0, y) / max(1, inner.winfo_height()))
            flash(w)

        def flash(w):
            try:
                keys = ("highlightthickness", "highlightbackground", "highlightcolor")
                old = {k: w.cget(k) for k in keys}
                w.config(highlightthickness=2, highlightbackground=C["accent"],
                         highlightcolor=C["accent"])
                self.root.after(1200, lambda: w.winfo_exists() and w.config(**old))
            except tk.TclError:
                pass

        ent.bind("<Return>", find)
        ent.bind("<Escape>", lambda e: ent.delete(0, "end"))
        self.root.bind("<Control-f>", lambda e: ent.focus_set())

    def on_wheel(self, e):
        if getattr(self, "scroll", None) is None:
            return
        try:
            if str(e.widget.winfo_toplevel()) != str(self.root):
                return
        except (tk.TclError, AttributeError):
            return
        step = -1 if (getattr(e, "num", 0) == 4 or e.delta > 0) else 1
        self.panel_busy()
        self.scroll_by(step * self.ui_px(60))        # одразу, без очікування: клацання складаються в ціль

    def flush_wheel(self):
        steps, self._wheel_steps = getattr(self, "_wheel_steps", 0), 0
        if steps:
            self.scroll_by(steps * self.ui_px(60))

    def panel_yview(self, *args):
        """Команда смуги прокрутки. Тягнення повзунка — як є, стрілки й клік у жолобі — плавно
        (канва має yscrollincrement=1, тож «unit» — це піксель)."""
        if len(args) >= 3 and args[0] == "scroll":
            n = int(args[1])
            self.scroll_by(n * (self.ui_px(40) if args[2] == "units"
                                else max(40, int(self.scroll.winfo_height() * 0.9))))
            return
        self._scroll_goal = None
        self.scroll.yview(*args)

    def scroll_by(self, dy):
        """Плавна прокрутка: ціль накопичується, а кожен кадр проходить ~50 % залишку."""
        self.panel_busy()                  # сніг іде далі, лише без дорогих опитувань вікон
        cv = self.scroll
        try:
            box = cv.bbox("all")
            if not box:
                return
            cur = cv.canvasy(0) - box[1]
            maxy = max(0, box[3] - box[1] - cv.winfo_height())
        except tk.TclError:
            return
        goal = self._scroll_goal if self._scroll_goal is not None else cur
        self._scroll_goal = max(0.0, min(float(maxy), goal + dy))
        if getattr(self, "_scroll_job", None) is None:
            self._scroll_job = None
            self._scroll_tick()                       # перший крок — одразу, без черги подій

    def _scroll_tick(self):
        self._scroll_job = None
        goal, cv = self._scroll_goal, getattr(self, "scroll", None)
        if goal is None or cv is None:
            return
        try:
            box = cv.bbox("all")
            top0 = box[1] if box else 0
            cur = cv.canvasy(0) - top0
            diff = goal - cur
            step = diff * 0.65
            step = int(step) if abs(step) >= 1 else (1 if diff >= 1 else -1 if diff <= -1 else 0)
            if step:
                cv.yview_scroll(step, "units")
            moved = abs(cv.canvasy(0) - top0 - cur) >= 1
            left = abs(goal - (cv.canvasy(0) - top0))
        except tk.TclError:
            self._scroll_goal = None
            return
        if step and moved and left >= 1:
            self.panel_busy()
            self._scroll_job = self.root.after(16, self._scroll_tick)
        else:
            self._scroll_goal = None

    def on_window_move(self, e):
        if e.widget is not self.root:
            return                      # це подія віджета всередині вікна
        pos = (e.x, e.y, e.width, e.height)
        if pos != getattr(self, "_win_pos", None):
            self._win_pos = pos
            self.panel_busy()

    def panel_composited(self):
        """WS_EX_COMPOSITED: Windows малює вікно панелі разом з усіма віджетами в буфер і показує
        кадр цілком — прибирає «лінії» й розриви під час прокрутки."""
        if sys.platform != "win32":
            return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            style = u.GetWindowLongW(hwnd, -20)
            if not style & 0x02000000:
                u.SetWindowLongW(hwnd, -20, style | 0x02000000)
        except Exception:
            pass

    def panel_busy(self, e=None):
        """Панель крутять або листають: на мить рідше опитуємо вікна."""
        if e is not None:
            try:
                if str(e.widget.winfo_toplevel()) != str(self.root):
                    return
            except (tk.TclError, AttributeError):
                return
        self._busy_until = time.monotonic() + 0.25

    def nav_paint(self, key, hover=False):
        C = self.C
        item, ic, lb = self.nav[key]
        on = key == self.page
        color = PAGES[key][2]                      # кожен розділ підсвічується власним кольором
        light = C is UI_LIGHT
        bg = (mix_hex(color, C["side"], 0.86 if light else 0.8) if on
              else (C["nav_hover"] if hover else C["side"]))
        for w in (item, ic, lb):
            w.config(bg=bg)
        ind = getattr(self, "nav_ind", {}).get(key)
        if ind is not None:
            ind.config(bg=color if on else bg)
        lb.config(font=self.ui_font(10, on),
                  fg=C["fg"] if on or hover else mix_hex(C["fg"], C["side"], 0.22))
        ic.config(highlightthickness=0)
        self.nav_icon_paint(ic, on)
        self.nav_halo_paint(key, bg, on, hover, color)

    def nav_hover(self, key, on):
        self._nav_hov = key if on else (None if self._nav_hov == key else self._nav_hov)
        self.nav_paint(key, hover=on)

    def nav_resized(self, key, w, h):
        """Підкладка вкладки отримала розмір — малюємо її заокруглену плитку зі світінням."""
        holder = self.nav_halo[key][0]
        if getattr(holder, "_size", None) != (w, h) and w > 1 and h > 1:
            holder._size = (w, h)
            self.nav_paint(key, hover=self._nav_hov == key)

    def nav_halo_paint(self, key, fill, on, hover, color):
        """Вибрана вкладка світиться власним кольором і кидає м'яку тінь; наведення — лише рамка."""
        C = self.C
        holder, halo = self.nav_halo[key]
        size = getattr(holder, "_size", None)
        if size is None or not (on or hover):
            halo.config(image="", bg=C["side"])
            halo.img = None
            return
        gp, light = self.ui_px(NAV_GLOW), C is UI_LIGHT
        if on:
            border = mix_hex(color, fill, 0.45)
            glow, alpha, dy = color, (0.5 if light else 0.85), max(1, gp // 4)
        else:
            border, glow, alpha, dy = C["line"], None, 0, 0
        img = round_image(halo, size[0], size[1], self.ui_px(NAV_R), C["side"], fill, border, 1,
                          glow, gp, glow_a=alpha, glow_dy=dy)
        halo.config(image=img, bg=C["side"])
        halo.img = img

    def show_page(self, key):
        self.panel_busy()
        self.page = key
        for k, f in self.pages.items():
            f.pack_forget()
        self.pages[key].pack(fill="x")
        title, sub, color, glyph = PAGES[key]
        title = self.page_title_text(key, title)
        if key == "settings" and self.ui_language.get() == "en":
            sub = "Panel appearance and app behavior."
        elif key == "settings" and self.ui_language.get() == "pl":
            sub = "Wygląd panelu i działanie aplikacji."
        if getattr(self, "page_icon", None) is not None:
            self.page_icon.destroy()
        self.page_icon = self.nav_icon(self.page_icon_box, color, glyph, self.C["bg"], size=44,
                                       active=True)
        self.page_icon.pack()
        self.page_title.config(text=title)
        self.show_banner(key)
        self.page_sub.config(text=sub)
        for k in self.nav:
            self.nav_paint(k)
        self._scroll_goal = None
        self.scroll.yview_moveto(0)

    def dark_titlebar(self):
        if sys.platform != "win32":
            return
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            want = 1 if self.panel_dark.get() else 0
            val = ctypes.c_int(want)
            for attr in (20, 19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                    break
            same = want == getattr(self, "_tb_dark", None)
            self._tb_dark = want
            if same and self.root.winfo_viewable():
                return                 # тема рамки не змінилась — без блимання вікна
            self.root.withdraw()       # щоб Windows перемалювала рамку
            self.root.deiconify()
        except Exception:
            pass

    # --- сторінка «Погода» ---
    def card_key(self):
        if self.no_weather:
            return "none"
        if self.aurora.get() and self.theme.get() == "snow" and self._aurora_card:
            return "aurora"
        return self.theme.get()

    def pick_card(self, key):
        if key == "none":
            self.no_weather = True
            self.rebuild()
            self.ensure_play_snow(fill=True)
        else:
            self.no_weather = False
            want_aurora = key == "aurora"
            if want_aurora or self._aurora_card:
                self._aurora_card = want_aurora
                if self.aurora.get() != want_aurora:
                    self.aurora.set(want_aurora)
                    self.toggle_aurora()
            self.theme.set("snow" if want_aurora else key)
            self.pick_theme()
        self.refresh_cards()
        self.update_state_text()
        self.schedule_save()

    def card_image(self, key):
        if key not in self._card_imgs:
            scene = CARD_SCENE.get(key, "morning")
            self._card_imgs[key] = pic_to_photo(paint_scene(CARD_W, CARD_H, scene, seed=5))
        return self._card_imgs[key]

    def draw_card_particles(self, cv, key):
        rnd = random.Random(key)
        T = THEME.get(key if key != "aurora" else "snow")
        for _ in range(26):
            x, y = rnd.uniform(4, CARD_W - 4), rnd.uniform(4, CARD_H - 6)
            if key == "none":
                return
            if key == "rain":
                cv.create_line(x, y, x - 2, y + 7, fill="#cfe4ff", width=1)
            elif key in ("snow", "aurora"):
                r = rnd.uniform(0.8, 2.0)
                cv.create_oval(x - r, y - r, x + r, y + r, fill="#ffffff", outline="")
            elif key == "embers":
                r = rnd.uniform(0.8, 1.6)
                cv.create_oval(x - r, y - r, x + r, y + r, fill=rnd.choice(T["colors"]),
                               outline="")
            else:   # листя й пелюстки
                cv.create_oval(x - 2.5, y - 1.5, x + 2.5, y + 1.5,
                               fill=rnd.choice(T["colors"]), outline="")

    def card_frame(self, cv, key, w, h, scene, on, hover):
        """Картка з кутами 14px; активна — з блакитною рамкою та світінням."""
        C, s = self.C, 6
        pics = self.__dict__.setdefault("_card_pics", {})
        if (key, w) not in pics:
            pics[key, w] = scene()
        border = C["ring"] if on else (mix_hex(C["line"], C["ring"], 0.6) if hover else C["line"])
        img = round_image(cv, w + 2 * s, h + 2 * s, self.ui_px(14), C["bg"], C["card"], border,
                          2 if on else 1, C["ring"] if (on or hover) else None, s, pics[key, w])
        cv.itemconfigure("face", image=img)

    def refresh_cards(self, hover=None):
        C = self.C
        cur = self.card_key()
        for key, (cv, lb) in self.cards.items():
            on = key == cur
            scene = lambda k=key: paint_scene(CARD_W, CARD_H, CARD_SCENE.get(k, "morning"), seed=5)
            self.card_frame(cv, key, CARD_W, CARD_H, scene, on, key == hover)
            lb.config(font=self.ui_font(9, on), fg=C["fg"] if on else C["muted"])

    def cover_photo(self, W):
        """Нічний пейзаж для обкладинки шириною W (висота 280): зліва затемнений під текст,
        кути заокруглені під колір тла. Сам пейзаж малюється лише при зміні ширини, а кути —
        ще й при зміні теми. Окремі змінні _hero_*: _cover_img належить обкладинці треку в плеєрі."""
        C, H = self.C, 280
        base = getattr(self, "_hero_base", None)
        if base is None or base[0] != W:
            pic = paint_scene(W, H, "aurora")
            shade, reach = (6, 16, 30), min(W, 470)            # затемнення зліва — під текст
            for y in range(H):
                row = pic.rows[y]
                for x in range(reach):
                    k = 0.72 * (1 - x / reach) ** 1.4
                    j = x * 3
                    row[j] = int(row[j] + (shade[0] - row[j]) * k)
                    row[j + 1] = int(row[j + 1] + (shade[1] - row[j + 1]) * k)
                    row[j + 2] = int(row[j + 2] + (shade[2] - row[j + 2]) * k)
            base = self._hero_base = (W, pic)
            self._hero_key = None
        r = self.ui_px(18)
        key = (W, C["bg"], C["line"], r)
        if getattr(self, "_hero_key", None) != key:
            src = base[1]
            pic = Pic.__new__(Pic)
            pic.w, pic.h = src.w, src.h
            pic.rows = [bytearray(row) for row in src.rows]
            round_pic_corners(pic, r, C["bg"], C["line"])
            self._hero_img = pic_to_photo(pic)
            self._hero_key = key
        self._hero_w = W
        return self._hero_img

    def build_cover(self, f):
        """Обкладинка зверху сторінки «Погода»: нічний пейзаж із заокругленими кутами,
        іконка, назва з тінню, вітання, «скляні» чіпи з датою й станом та лагідний сніг.
        Пейзаж малюється рівно під ширину обкладинки (не сплюснутий) й тихо перемальовується,
        коли вікно змінює розмір."""
        C, s, H = self.C, self.ui_px, 280
        if getattr(self, "_cover_icon", None) is None:
            self._cover_icon = icon_photo(64)
        cv = tk.Canvas(f, width=400, height=H, bg=C["bg"], highlightthickness=0)
        cv.pack(fill="x", padx=26, pady=(18, 0))
        start_w = getattr(self, "_hero_w", None) or 680      # приблизно ширина при 960 px вікна
        pic_id = cv.create_image(0, 0, image=self.cover_photo(start_w), anchor="nw")

        # сніг іде за текстом, але перед пейзажем
        rnd = random.Random()
        flakes = []
        for _ in range(26):
            rad = rnd.uniform(0.9, 2.5)
            x, y = rnd.uniform(0, 900), rnd.uniform(0, H * 0.84)
            it = cv.create_oval(x - rad, y - rad, x + rad, y + rad, outline="",
                                fill=rnd.choice(("#ffffff", "#e6f2ff", "#cfe6fb")), tags="flake")
            flakes.append([it, x, y, rad, rnd.uniform(0.3, 1.0), rnd.uniform(0, 6.28),
                           rnd.uniform(0.01, 0.03)])

        cv.create_image(28, 34, image=self._cover_icon, anchor="nw")

        def shadowed(x, y, text, font, fill, anchor, depth=2):
            for d, col in ((depth + 1, "#07111f"), (depth, "#0a1a30")):    # м'яка тінь у два шари
                cv.create_text(x + d, y + d, text=text, anchor=anchor, fill=col, font=font)
            cv.create_text(x, y, text=text, anchor=anchor, fill=fill, font=font)

        shadowed(110, 50, "nimbo", ("Segoe UI Black", 30), "#ffffff", "w")
        hi, _, rest = self.greeting().partition("! ")      # «Доброго дня!» + решта окремим рядком
        shadowed(112, 86, hi + "!" if rest else hi, self.ui_font(13, True), "#ffffff", "nw", 1)
        if rest:
            shadowed(112, 112, rest, self.ui_font(10), "#cfe6fb", "nw", 1)

        def draw_chips(*_):
            """Дві «скляні» пігулки під привітанням: дата й що зараз відбувається."""
            try:
                cv.delete("chip")
                now = datetime.datetime.now()
                date = f"{WEEKDAYS_UA[now.weekday()].capitalize()}, {now.day} {MONTHS_UA[now.month - 1]}"
                font = self.ui_font(9)
                fm = tkfont.Font(root=cv, font=font)
                h, pad, x = s(28), s(13), s(28)
                y0 = s(150)                           # під привітанням, щоб не закривати хатинку
                for text, dot in ((date, None), (self.state_text.get() or "Готово", C["ok"])):
                    dw = s(14) if dot else 0
                    w = fm.measure(text) + 2 * pad + dw
                    r_ = h / 2
                    pts = [x + r_, y0, x + w - r_, y0, x + w, y0, x + w, y0 + r_, x + w, y0 + h - r_,
                           x + w, y0 + h, x + w - r_, y0 + h, x + r_, y0 + h, x, y0 + h,
                           x, y0 + h - r_, x, y0 + r_, x, y0]
                    cv.create_polygon(pts, smooth=True, fill="#0d192d", outline="#2a3f66",
                                      tags="chip")
                    if dot:
                        cv.create_oval(x + pad, y0 + h / 2 - 3, x + pad + 6, y0 + h / 2 + 3,
                                       fill=dot, outline="", tags="chip")
                    cv.create_text(x + pad + dw, y0 + h / 2, text=text, anchor="w", font=font,
                                   fill="#dbe7ff", tags="chip")
                    x += w + s(8)
            except tk.TclError:
                pass

        draw_chips()
        self.watch(self.state_text, draw_chips)

        def drift():
            """Сніжинки повільно спадають, поки обкладинку видно; на акумуляторі — рідше."""
            try:
                if not cv.winfo_exists():
                    return
                live = getattr(self, "running", True) and cv.winfo_ismapped()
                if live:
                    W = max(cv.winfo_width(), 100)
                    for fl in flakes:
                        it, x, y, rad, v, ph, w = fl
                        y += v
                        fl[5] = ph = ph + w
                        if y > H * 0.86:
                            y, fl[1] = -4.0, rnd.uniform(0, W)
                            x = fl[1]
                        fl[2] = y
                        px = x + math.sin(ph) * 9
                        cv.coords(it, px - rad, y - rad, px + rad, y + rad)
                light = getattr(self, "_on_battery", False) or getattr(self, "_load_level", 0)
                delay = (90 if light else 45) if live else 500
                cv.after(delay, drift)
            except tk.TclError:
                pass

        cv.after(60, drift)

        def refit():
            self._cover_job = None
            try:
                if not cv.winfo_exists() or not cv.winfo_ismapped():
                    return
                W = min(2400, -(-cv.winfo_width() // 40) * 40)   # кратно 40 — рідше перемальовувати
                if W > 40 and W != self._hero_w:
                    cv.itemconfigure(pic_id, image=self.cover_photo(W))
            except tk.TclError:
                pass

        def on_resize(e=None):
            job = getattr(self, "_cover_job", None)
            if job:
                self.root.after_cancel(job)
            self._cover_job = self.root.after(250, refit)   # чекаємо, поки розмір устоїться

        cv.bind("<Configure>", on_resize)
        cv.bind("<Map>", on_resize)
        return cv

    def page_weather(self, f):
        C = self.C
        self.build_cover(f)
        grid = tk.Frame(f, bg=C["bg"])
        grid.pack(fill="x", padx=20, pady=(14, 0))
        self.cards = {}
        cells = []

        def relayout(e=None):
            """Вузьке вікно — 4 колонки, розгорнуте — усі картки в ряд (або скільки влізе)."""
            wd = grid.winfo_width()
            if wd <= 1:
                return
            cols = max(3, min(len(cells), wd // (CARD_W + 12 + 28)))
            if getattr(grid, "_cols", None) == cols:
                return
            grid._cols = cols
            for c in range(len(cells) + 1):
                grid.columnconfigure(c, weight=0, uniform="")
            for i, cell in enumerate(cells):
                cell.grid(row=i // cols, column=i % cols, padx=4, pady=4, sticky="w")
            for c in range(cols):
                grid.columnconfigure(c, weight=1, uniform="cards")

        grid.bind("<Configure>", relayout)
        for i, (key, title) in enumerate(CARDS):
            cell = tk.Frame(grid, bg=C["bg"], cursor="hand2")
            cell.grid(row=i // 4, column=i % 4, padx=4, pady=4, sticky="w")
            cells.append(cell)
            cv = tk.Canvas(cell, width=CARD_W + 12, height=CARD_H + 12, bg=C["bg"],
                           highlightthickness=0)
            cv.pack()
            cv.create_image(0, 0, anchor="nw", tags="face")
            self.draw_card_particles(cv, key)
            lb = tk.Label(cell, text=title, bg=C["bg"], fg=C["muted"], anchor="w",
                          font=self.ui_font(9))
            lb.pack(anchor="w", padx=3)
            for w in (cell, cv, lb):
                w.bind("<Button-1>", lambda e, k=key: self.pick_card(k))
            self.cards[key] = (cv, lb)
            cell.bind("<Enter>", lambda e, k=key: self.refresh_cards(k))
            cell.bind("<Leave>", lambda e: self.refresh_cards())
        self.watch(self.theme, self.refresh_cards)
        self.watch(self.aurora, self.refresh_cards)
        self.refresh_cards()

        g = self.ui_group(f)
        self.ui_chips(self.ui_row(g, "Скільки"), [(80, "Трохи"), (180, "Помірно"), (420, "Багато")],
                      get=lambda: min((80, 180, 420), key=lambda k: abs(k - self.count.get())),
                      put=lambda k: (self.count.set(k), self.adjust_count()),
                      watch=(self.count,)).pack()
        self.ui_chips(self.ui_row(g, "Колір снігу"),
                      [(k, v[0]) for k, v in SNOW_TINTS.items()],
                      get=self.snow_tint.get, put=self.set_snow_tint,
                      watch=(self.snow_tint,)).pack()
        self.ui_slider(self.ui_row(g, "Вітер", subvar=self.wind_text), self.wind,
                       -4.0, 4.0).pack()
        self.watch(self.wind, self.update_wind_text)
        self.update_wind_text()
        self.ui_switch(self.ui_row(g, "Сніг накопичується",
                                   "Лягає на панель завдань і на верх вікон. Ліва кнопка миші по снігу — лопата "
                                   "(тягнути — котити кулю), права — ялинка чи подарунок"),
                       self.piling, self.toggle_piling).pack()
        b = self.ui_block(g)
        self.ui_button(b, "Насипати снігу", self.add_snow, accent=True).pack(side="left")
        self.ui_button(b, "Прибрати сніг", self.clear_all).pack(side="left", padx=6)
        self.ui_note(f, var=self.status, err=True).pack(anchor="w", padx=26, pady=(6, 0))

    def schedule_rebuild(self):
        if self._rebuild_pending:
            self.root.after_cancel(self._rebuild_pending)
        self._rebuild_pending = self.root.after(200, self.rebuild)

    def reset_snow(self):
        self.count.set(180)
        self.speed.set(1.0)
        self.flake_size.set(1.0)
        self.wind.set(0.0)
        self.pile_rate.set(PILE_RATE)
        self.pile_depth.set(PILE_DEPTH)
        self.adjust_count()
        self.schedule_rebuild()

    def page_snow(self, f):
        g = self.ui_group(f)

        self.ui_slider_row(g, "Кількість сніжинок", self.count, 10, 1200,
                           lambda v: f"{int(v)}", lambda v: self.adjust_count())
        self.ui_slider_row(g, "Швидкість падіння", self.speed, 0.3, 3.0,
                           lambda v: f"×{v:.1f}")
        self.ui_slider_row(g, "Розмір сніжинок", self.flake_size, 0.5, 2.5,
                           lambda v: f"×{v:.1f}", lambda v: self.schedule_rebuild())
        self.ui_slider_row(g, "Вітер", self.wind, -4.0, 4.0,
                           lambda v: "Штиль" if abs(v) < 0.4 else
                           f"{abs(v):.1f} " + ("вліво" if v < 0 else "вправо"))
        self.ui_chips(self.ui_row(g, "Колір снігу"),
                      [(k, v[0]) for k, v in SNOW_TINTS.items()],
                      get=self.snow_tint.get, put=self.set_snow_tint,
                      watch=(self.snow_tint,)).pack()
        g1 = self.ui_group(f, "Накопичення")
        self.ui_slider_row(g1, "Швидкість накопичення", self.pile_rate, 0.5, 10.0,
                           lambda v: f"×{v:.1f}")
        self.ui_slider_row(g1, "Висота кучугур", self.pile_depth, 6, 45,
                           lambda v: f"{int(v)} px")
        self.ui_switch(self.ui_row(g1, "Сніг накопичується",
                                   "Лягає на панель завдань і на верх вікон"),
                       self.piling, self.toggle_piling).pack()
        b = self.ui_block(g1)
        self.ui_button(b, "Насипати снігу", self.add_snow, accent=True).pack(side="left")
        self.ui_button(b, "Прибрати сніг", self.clear_all).pack(side="left", padx=6)
        self.ui_button(b, "Скинути налаштування", self.reset_snow).pack(side="left")

        g2 = self.ui_group(f, "Сніговик")
        self.ui_chips(self.ui_row(g2, "Капелюх"),
                      [("top", "Циліндр"), ("santa", "Санта"), ("beanie", "Шапка"),
                       ("none", "Без")],
                      get=self.sm_hat.get,
                      put=lambda k: (self.sm_hat.set(k), self.restyle_snowmen()),
                      watch=(self.sm_hat,)).pack()
        self.ui_chips(self.ui_row(g2, "Шарф"),
                      [("red", "Червоний"), ("blue", "Синій"), ("green", "Зелений"),
                       ("yellow", "Жовтий"), ("none", "Без")],
                      get=self.sm_scarf.get,
                      put=lambda k: (self.sm_scarf.set(k), self.restyle_snowmen()),
                      watch=(self.sm_scarf,)).pack()
        self.ui_chips(self.ui_row(g2, "Додатково"),
                      [("none", "Нічого"), ("broom", "Мітла"), ("glasses", "Окуляри")],
                      get=self.sm_extra.get,
                      put=lambda k: (self.sm_extra.set(k), self.restyle_snowmen()),
                      watch=(self.sm_extra,)).pack()
        hint = self.ui_block(g2)
        self.ui_note(hint, "Зліпіть три кулі одна на одній — вийде сніговик. Клік по ньому "
                     "міняє капелюх, правий клік розбирає його на три кулі. Якщо різко "
                     "кинути кулю, вона розіб'ється об екран: "
                     "тріщина й сніг лишаються на 5 секунд. Снігові кулі можна ліпити тільки в темі "
                     "«Сніг». Ліпити можна й на вікнах: затисніть біля снігу на верхньому краї "
                     "вікна (сніг має накопичуватись).").pack(anchor="w")

        g3 = self.ui_group(f, "Снігоприбиральна машина")
        self.ui_switch(self.ui_row(g3, "Увімкнути",
                                   "Їздить по низу екрана й розчищає сніг"),
                       self.plow_on, self.toggle_plow).pack()
        self.ui_button(self.ui_row(g3, "Викликати зараз"), "Поїхали", self.call_plow,
                       accent=True).pack()
        g4 = self.ui_group(f, "Лисиця-снігоприбиральник")
        self.ui_switch(self.ui_row(g4, "Увімкнути",
                                   "Бігає за курсором по всьому екрану, стрибає на вікна й розчищає сніг"),
                       self.fox_on, self.toggle_fox).pack()
        self.ui_note(f, var=self.status, err=True).pack(anchor="w", padx=26, pady=(6, 0))

    def update_wind_text(self):
        v = self.wind.get()
        side = "вліво" if v < 0 else "вправо"
        a = abs(v)
        self.wind_text.set("Штиль" if a < 0.4 else f"Легкий, {side}" if a < 1.6
                           else f"Помірний, {side}" if a < 3 else f"Сильний, {side}")

    def set_snow_tint(self, key):
        self.snow_tint.set(key)
        _, colors, pile, edge = SNOW_TINTS[key]
        THEME["snow"].update(colors=colors, pile=pile, edge=edge)
        if self.theme.get() == "snow":
            self.rebuild()

    # --- сторінка «Сніг і гра» ---
    def toggle_piling(self):
        on = self.piling.get()
        self.no_pile.set(not on)
        self.on_windows.set(on)
        self.on_taskbar.set(on)
        self.toggle_windows()
        self.toggle_no_pile()

    # --- сторінка «Різдво» ---
    def page_christmas(self, f):
        C = self.C
        self.build_name_card(f)
        g = self.ui_group(f, "Гірлянди та ялинка")
        self.ui_switch(self.ui_row(g, "Гірлянди", "Мерехтять на верхніх краях вікон"),
                       self.lights, self.toggle_lights).pack()
        b = self.ui_block(g)
        row = tk.Frame(b, bg=C["card"])
        row.pack(anchor="w")
        self.light_cards = {}
        S = self.ui_px
        font, bold = self.ui_font(9), self.ui_font(9, True)
        meter = tkfont.Font(root=row, font=bold)

        def wrap(text):                      # довга назва — у два рядки, без обрізання
            if meter.measure(text) <= S(88):
                return text
            if " " in text:
                return text.replace(" ", "\n", 1)
            return text.replace("-", "-\n", 1)

        names = {k: wrap(v[0]) for k, v in LIGHT_STYLES.items()}
        widest = max(meter.measure(line) for t in names.values() for line in t.split("\n"))
        W = max(S(102), widest + S(20))
        H = S(46) + 2 * meter.metrics("linespace") + S(12)

        def pick(k):
            self.light_style.set(k)
            self.on_light_style()

        for n, (key, (label, cols)) in enumerate(LIGHT_STYLES.items()):
            cv = tk.Canvas(row, width=W, height=H, bg=C["card"], highlightthickness=0,
                           cursor="hand2", takefocus=True)
            cv.grid(row=0, column=n, padx=(0 if n == 0 else S(6), 0))
            face = cv.create_image(0, 0, anchor="nw")
            left, top = (W - S(76)) / 2, S(14)
            cv.create_line(left, top, left + S(38), top + S(7), left + S(76), top,
                           smooth=True, fill=C["muted"])
            for q in range(5):
                x = left + S(8 + q * 15)
                y = top + S(4) * math.sin(math.pi * (8 + q * 15) / 76)
                c = cols[q % len(cols)]
                cv.create_oval(x - S(5), y, x + S(5), y + S(13), fill=mix_hex(C["seg"], c, 0.3),
                               outline="")
                cv.create_oval(x - S(3), y + S(3), x + S(3), y + S(11), fill=c, outline="")
            txt = cv.create_text(W / 2, (S(40) + H - S(6)) / 2, text=names[key], justify="center",
                                 fill=C["muted"], font=font)
            for seq in ("<Button-1>", "<space>", "<Return>"):
                cv.bind(seq, lambda e, k=key: pick(k))
            cv.bind("<Enter>", lambda e, k=key: ref(k))
            cv.bind("<Leave>", lambda e: ref())
            cv.bind("<FocusIn>", lambda e, k=key: ref(k))
            cv.bind("<FocusOut>", lambda e: ref())
            self.light_cards[key] = (cv, face, txt)

        def ref(hover=None):
            for k, (cv, face, txt) in self.light_cards.items():
                on = k == self.light_style.get()
                border = C["ring"] if on else (mix_hex(C["line"], C["ring"], 0.6) if k == hover
                                               else C["line"])
                cv.itemconfigure(face, image=round_image(cv, W, H, S(12), C["card"], C["seg"],
                                                         border, 2 if on else 1))
                cv.itemconfigure(txt, fill=C["fg"] if on else C["muted"], font=bold if on else font)
        self.watch(self.light_style, ref)
        ref()
        self.ui_switch(self.ui_row(g, "Ялинка на панелі завдань",
                                   "Елфи приносять і прикрашають ялинку"),
                       self.elves_on, self.toggle_elves).pack()
        r = self.ui_row(g, "Подарунки", "Поставте й відкрийте — всередині сюрприз")
        self.ui_button(r, "Поставити подарунок", self.gift_tool).pack()

        fx = self.ui_group(f, "Святкові ефекти")
        r = self.ui_row(fx, "Падаючі зірки", "Іноді з'являються в небі")
        self.ui_button(r, "Показати", self.fx_spawn_star).pack(side="right", padx=(10, 0))
        self.ui_switch(r, self.fx_stars).pack(side="right")
        r = self.ui_row(fx, "Санта з оленями", "Раз на хвилину-дві пролітає над екраном")
        self.ui_button(r, "Показати", self.fx_spawn_santa).pack(side="right", padx=(10, 0))
        self.ui_switch(r, self.fx_santa).pack(side="right")
        r = self.ui_row(fx, "Феєрверки", "У новорічну ніч (з 18:00 до 4:00) або завжди")
        self.ui_chips(r, [("off", "Вимкнено"), ("ny", "Новий рік"), ("on", "Завжди")],
                      self.fx_fire.get, self.fx_fire.set, watch=(self.fx_fire,)).pack()
        r = self.ui_row(fx, "Салют зараз", "Кілька залпів для настрою")
        self.ui_button(r, "Запустити", self.fx_salute).pack()

    # --- картка «Ваше ім'я вогниками» ---
    NAME_PV_W, NAME_PV_H = 380, 176

    def name_scene(self):
        """Нічний пейзаж для превʼю (малюється один раз і кешується)."""
        if getattr(self, "_name_scene", None) is None:
            self._name_scene = paint_scene(self.NAME_PV_W, self.NAME_PV_H, "night", seed=7)
        return self._name_scene

    def name_preview_photo(self, box):
        """Пейзаж з притемненою «табличкою» під іменем (box = x0, y0, x1, y1 або None)."""
        base = self.name_scene()
        pic = Pic(base.w, base.h)
        pic.rows = [bytearray(r) for r in base.rows]
        if box:
            x0, y0, x1, y1 = (int(v) for v in box)
            x0, x1 = max(0, x0), min(pic.w, x1)
            for y in range(max(0, y0), min(pic.h, y1)):
                row = pic.rows[y]
                for x in range(x0, x1):
                    # м'які кути: трохи світліше по краях
                    edge = min(x - x0, x1 - 1 - x, y - y0, y1 - 1 - y)
                    k = 0.62 if edge > 1 else 0.4
                    j = x * 3
                    row[j] = int(row[j] * (1 - k) + 20 * k)
                    row[j + 1] = int(row[j + 1] * (1 - k) + 26 * k)
                    row[j + 2] = int(row[j + 2] * (1 - k) + 40 * k)
        return pic_to_photo(pic)

    def build_name_card(self, f):
        C = self.C
        tr = self.ui_text
        dark = C is not UI_LIGHT
        card_bg = "#17284a" if dark else C["card"]
        outer = tk.Frame(f, bg=card_bg, highlightthickness=1, highlightbackground=C["line"])
        outer.pack(fill="x", padx=24, pady=(14, 0))
        body = tk.Frame(outer, bg=card_bg)
        body.pack(fill="x", padx=18, pady=16)

        # ліворуч — текст і поле
        left = tk.Frame(body, bg=card_bg)
        left.pack(side="left", fill="both", expand=True, padx=(4, 18))
        tk.Label(left, text=tr("name_title", "Ваше ім'я вогниками"), bg=card_bg, fg=C["fg"],
                 font=self.ui_font(15, True), anchor="w").pack(anchor="w", pady=(10, 6))
        tk.Label(left, text=tr("name_desc", "Ім'я з маленьких вогників над панеллю завдань (латиницею). "
                            "Наберіть <3 — вийде сердечко. Ховається, коли його "
                            "закриває будь-яке вікно."),
                 bg=card_bg, fg=C["muted"], font=self.ui_font(10), anchor="w", justify="left",
                 wraplength=250).pack(anchor="w")

        # заокруглене поле з підказкою
        fw, fh = 250, 46
        field = tk.Canvas(left, width=fw, height=fh, bg=card_bg, highlightthickness=0)
        field.pack(anchor="w", pady=(18, 4))
        fbg = "#22355a" if dark else C["seg"]
        line, line_on = ("#3b5684", C["accent"]) if dark else (C["seg_line"], C["accent"])
        shape = field.create_polygon(self.round_rect_points(1, 1, fw - 2, fh - 2, 12),
                                     smooth=True, fill=fbg, outline=line, width=1)
        entry = tk.Entry(field, textvariable=self.name_text, bg=fbg, fg=C["fg"],
                         insertbackground=C["fg"], relief="flat", bd=0, highlightthickness=0,
                         font=self.ui_font(11))
        field.create_window(16, fh / 2, window=entry, anchor="w", width=fw - 32)
        hint = field.create_text(16, fh / 2, anchor="w", text=tr("placeholder", "Введіть ім'я латиницею…"),
                                 fill=C["muted"], font=self.ui_font(11))

        def hint_state(*_):
            field.itemconfigure(hint, state="hidden" if self.name_text.get() else "normal")
        field.tag_bind(hint, "<Button-1>", lambda e: entry.focus_set())
        field.bind("<Button-1>", lambda e: entry.focus_set())
        entry.bind("<FocusIn>", lambda e: (field.itemconfigure(shape, outline=line_on, width=2),
                                           field.itemconfigure(hint, state="hidden")))
        entry.bind("<FocusOut>", lambda e: (field.itemconfigure(shape, outline=line, width=1),
                                            hint_state()))

        opts = tk.Frame(left, bg=card_bg)
        opts.pack(anchor="w", pady=(10, 4))
        self.ui_chips(opts, [("left", tr("left", "Ліворуч")), ("center", tr("center", "Центр")),
                             ("right", tr("right", "Праворуч"))],
                      self.name_pos.get,
                      lambda k: (self.name_pos.set(k), self.on_name_change())).pack(side="left")
        clear = tk.Label(opts, text=tr("clear", "Прибрати"), bg=card_bg, fg=C["muted"], cursor="hand2",
                         font=self.ui_font(9), padx=10)
        clear.pack(side="left")
        clear.bind("<Button-1>", lambda e: self.name_text.set(""))
        clear.bind("<Enter>", lambda e: clear.config(fg=C["accent"]))
        clear.bind("<Leave>", lambda e: clear.config(fg=C["muted"]))

        sw = tk.Frame(left, bg=card_bg)
        sw.pack(anchor="w", pady=(10, 2))
        self.ui_switch(sw, self.name_on, self.on_name_change).pack(side="left")
        tk.Label(sw, text=tr("show_lights", "Показувати вогники"), bg=card_bg, fg=C["fg"],
                 font=self.ui_font(10)).pack(side="left", padx=(8, 0))
        sz = tk.Frame(left, bg=card_bg)
        sz.pack(anchor="w", pady=(8, 4))
        tk.Label(sz, text=tr("size", "Розмір"), bg=card_bg, fg=C["muted"],
                 font=self.ui_font(10)).pack(side="left", padx=(0, 10))
        size_chips = [(key, tr(label_key, label)) for (key, label), label_key in
                      zip(SIZE_CHIPS, ("small", "medium", "large", "xl"))]
        self.ui_chips(sz, size_chips, self.name_size.get, self.name_size.set,
                      watch=(self.name_size,)).pack(side="left")
        tk.Label(left, text=tr("name_color", "Колір вогників"), bg=card_bg, fg=C["muted"],
                 font=self.ui_font(10)).pack(anchor="w", pady=(8, 3))
        self.ui_chips(left, [("style", tr("c_style", "Гірлянда")), ("rainbow", tr("c_rainbow", "Веселка")),
                             ("red", tr("c_red", "Червоний")), ("gold", tr("c_gold", "Золотий")),
                             ("white", tr("c_white", "Білий")), ("ice", tr("c_ice", "Льодовий")),
                             ("green", tr("c_green", "Зелений")), ("pink", tr("c_pink", "Рожевий"))],
                      self.name_color.get, self.name_color.set,
                      watch=(self.name_color,), cols=3).pack(anchor="w")
        tk.Label(left, text=tr("name_fx", "Мерехтіння"), bg=card_bg, fg=C["muted"],
                 font=self.ui_font(10)).pack(anchor="w", pady=(8, 3))
        self.ui_chips(left, [("glow", tr("f_glow", "Плавно")), ("wave", tr("f_wave", "Хвиля")),
                             ("blink", tr("f_blink", "Миготіння")), ("steady", tr("f_steady", "Світить"))],
                      self.name_fx.get, self.name_fx.set,
                      watch=(self.name_fx,), cols=2).pack(anchor="w")
        for var, txt in ((self.name_cyr, tr("name_cyr", "Українські літери (не латиницею)")),
                         (self.name_auto, tr("name_auto", "Вітання на свята"))):
            row = tk.Frame(left, bg=card_bg)
            row.pack(anchor="w", pady=(8, 0))
            self.ui_switch(row, var).pack(side="left")
            tk.Label(row, text=txt, bg=card_bg, fg=C["fg"],
                     font=self.ui_font(10)).pack(side="left", padx=(8, 0))

        # праворуч — превʼю з пейзажем, іменем і гірляндою
        PW, PH = self.NAME_PV_W, self.NAME_PV_H
        pv = tk.Canvas(body, width=PW, height=PH, bg=card_bg, highlightthickness=0)
        pv.pack(side="right")
        img_id = pv.create_image(0, 0, anchor="nw")
        # гірлянда внизу
        cols = LIGHT_STYLES[self.light_style.get()][1]
        wire = [(x, PH - 22 + 4 * math.sin(x / 26)) for x in range(-4, PW + 8, 6)]
        pv.create_line(*[c for p in wire for c in p], fill="#14361f", width=2, smooth=True)
        garland = []
        for k, x in enumerate(range(14, PW, 26)):
            y = PH - 22 + 4 * math.sin(x / 26)
            c = cols[k % len(cols)]
            pv.create_rectangle(x - 1.5, y, x + 1.5, y + 3, fill="#2d3b33", outline="")
            garland.append((pv.create_oval(x - 3.5, y + 3, x + 3.5, y + 12, fill=c,
                                           outline=""), c, k))
        # заокруглені кути превʼю
        R = 14
        for cx, cy, a0 in ((R, R, 90), (PW - R, R, 0), (PW - R, PH - R, 270), (R, PH - R, 180)):
            corner_x = 0 if cx == R else PW
            corner_y = 0 if cy == R else PH
            pts = [corner_x, corner_y]
            for i in range(9):
                a = math.radians(a0 + i * 90 / 8)
                pts += [cx + R * math.cos(a), cy - R * math.sin(a)]
            pv.create_polygon(pts, fill=card_bg, outline="", tags="mask")
        self._name_pv = dict(cv=pv, img=img_id, letters=[], garland=garland, photo=None)

        def redraw(*_):
            hint_state()
            pv.delete("dots")
            glyphs = name_glyphs(self.name_text.get(), self.name_cyr.get())
            if not glyphs:
                glyphs = name_glyphs("NAME")
                ghost = True
            else:
                ghost = False
            cols_now = self.name_palette()
            cells = sum(len(rows[0]) + 1 for _, rows in glyphs) - 1
            P = max(3.2, min(7.0, (PW - 60) / max(1, cells)))
            r = P * 0.38
            dots, width = name_layout(glyphs, P)
            x0 = (PW - width) / 2
            y0 = PH / 2 - 3 * P - 8
            pad = 9
            box = (x0 - pad - r, y0 - pad - r, x0 + width + pad + r, y0 + 6 * P + pad + r)
            photo = self.name_preview_photo(box)
            self._name_pv["photo"] = photo
            pv.itemconfigure(img_id, image=photo)
            letters = []
            ci = 0
            for i, (ch, _) in enumerate(glyphs):
                if ch == " ":
                    letters.append(None)
                    continue
                col = NAME_SPECIAL_COLORS.get(ch) or cols_now[ci % len(cols_now)]
                ci += 1
                if ghost:
                    col = self.hxmix(col, "#5a6888", 0.75)
                letters.append(dict(col=col, items=[]))
            hh = r * 1.5
            for x, y, i in dots:                                  # м'яке сяйво під кожним вогником
                L = letters[i]
                if L is not None:
                    pv.create_oval(x0 + x - hh, y0 + y - hh, x0 + x + hh, y0 + y + hh,
                                   fill=self.dim(L["col"], 0.26), outline="", tags="dots")
            for x, y, i in dots:
                L = letters[i]
                if L is None:
                    continue
                cx, cy = x0 + x, y0 + y
                L["items"].append(pv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=L["col"],
                                                 outline=self.dim(L["col"], 0.55),
                                                 tags="dots"))
                pv.create_oval(cx + r * 0.05, cy - r * 0.62, cx + r * 0.55, cy - r * 0.14,
                               fill=self.hxmix(L["col"], "#ffffff", 0.7), outline="", tags="dots")
            self._name_pv["letters"] = [] if ghost else [L for L in letters if L]
            pv.tag_raise("mask")

        self.watch(self.name_text, lambda: (redraw(), self.on_name_change()))
        self.watch(self.light_style, redraw)
        self.watch(self.name_color, redraw)
        self.watch(self.name_cyr, redraw)
        redraw()
        self.animate_name_preview(pv)

    def animate_name_preview(self, cv):
        """Легке мерехтіння у превʼю (лише поки сторінка відкрита)."""
        st = getattr(self, "_name_pv", None)
        if not st or st["cv"] is not cv:
            return                                   # панель перебудували — цей цикл зупиняємо
        try:
            if not cv.winfo_exists():
                return
            shown = cv.winfo_ismapped()
            if shown:
                t = time.time() * 2.2
                for i, L in enumerate(st["letters"]):
                    k = 0.55 + 0.45 * math.sin(t + i * 0.9)
                    fill = self.hxmix(self.dim(L["col"], 0.4), L["col"], k)
                    for it in L["items"]:
                        cv.itemconfigure(it, fill=fill)
                for it, c, k in st["garland"]:
                    lv = 0.5 + 0.5 * math.sin(t * 0.8 + k * 1.3)
                    cv.itemconfigure(it, fill=self.hxmix(self.dim(c, 0.4), c, lv))
        except tk.TclError:
            return
        self.root.after(90 if shown else 500, self.animate_name_preview, cv)

    def gift_tool(self):
        self.tool.set("gift")
        self.update_cursor()
        self.say("Клацніть по снігу внизу екрана, щоб поставити подарунок; клацніть по ньому — відкриється.")

    # --- сторінка «Фон» ---
    def page_background(self, f):
        C = self.C
        g0 = self.ui_group(f)
        self.ui_switch(self.ui_row(g0, "Зимовий фон",
                                   "Вимкніть — повернуться ваші звичайні шпалери"),
                       self.wall_on, self.toggle_wall).pack()
        grid = tk.Frame(f, bg=C["bg"])
        grid.pack(fill="x", padx=20, pady=(14, 0))
        self.wall_cards = {}
        for i, key in enumerate(WALLPAPERS):
            cell = tk.Frame(grid, bg=C["bg"], cursor="hand2")
            cell.grid(row=i // 2, column=i % 2, padx=4, pady=4, sticky="w")
            cv = tk.Canvas(cell, width=WALL_THUMB[0] + 12, height=WALL_THUMB[1] + 12,
                           bg=C["bg"], highlightthickness=0)
            cv.pack()
            cv.create_image(0, 0, anchor="nw", tags="face")
            lb = tk.Label(cell, text=SCENES[key]["label"], bg=C["bg"], fg=C["muted"],
                          font=self.ui_font(9), anchor="w")
            lb.pack(anchor="w", padx=3)
            for w in (cell, cv, lb):
                w.bind("<Button-1>", lambda e, k=key: self.pick_wall(k))
            self.wall_cards[key] = (cv, lb)
            cell.bind("<Enter>", lambda e, k=key: self.refresh_wall_cards(k))
            cell.bind("<Leave>", lambda e: self.refresh_wall_cards())
        self.watch(self.wall_on, self.refresh_wall_cards)
        self.watch(self.wall_scene, self.refresh_wall_cards)
        self.refresh_wall_cards()
        g = self.ui_group(f)
        b = self.ui_block(g)
        self.ui_button(b, "Поставити фон", self.wall_apply, accent=True).pack(side="left")
        self.ui_button(b, "Повернути мої шпалери", self.wall_off).pack(side="left", padx=8)
        self.ui_note(f, var=self.wall_text).pack(anchor="w", padx=26, pady=(6, 0))

    def wall_image(self, key):
        if key not in self._wall_imgs:
            self._wall_imgs[key] = pic_to_photo(paint_scene(*WALL_THUMB, key))
        return self._wall_imgs[key]

    def refresh_wall_cards(self, hover=None):
        C = self.C
        cur = self.wall_scene.get() if self.wall_on.get() else None
        for key, (cv, lb) in self.wall_cards.items():
            on = key == cur
            self.card_frame(cv, key, *WALL_THUMB, lambda k=key: paint_scene(*WALL_THUMB, k),
                            on, key == hover)
            lb.config(font=self.ui_font(9, on), fg=C["fg"] if on else C["muted"])

    def pick_wall(self, key):
        self.wall_scene.set(key)
        self.wall_on.set(True)
        self.set_wall()

    def wall_apply(self):
        self.wall_on.set(True)
        self.set_wall()

    def wall_off(self):
        self.wall_on.set(False)
        self.restore_wall()

    def toggle_wall(self):
        if self.wall_on.get():
            self.set_wall()
        else:
            self.restore_wall()

    def set_wall(self):
        if self._wall_busy:
            self._wall_again = True
            return
        self._wall_busy = True
        self._wall_again = False
        self.wall_text.set("Малюю фон… кілька секунд")
        key = self.wall_scene.get()
        w, h = self.W, self.H
        if w > 2560:
            w, h = 2560, int(self.H * 2560 / self.W)

        def work():
            try:
                path = os.path.join(data_dir(), f"wallpaper_{key}.bmp")
                save_bmp(path, paint_scene(w, h, key))
                self._wall_box = ("ok", path)
            except Exception as ex:
                self._wall_box = ("err", str(ex))

        threading.Thread(target=work, daemon=True).start()
        self.root.after(200, self.poll_wall)

    def poll_wall(self):
        if self._wall_box is None:
            self.root.after(200, self.poll_wall)
            return
        status, payload = self._wall_box
        self._wall_box = None
        self._wall_busy = False
        if self._wall_again:
            self.set_wall()
            return
        if not self.wall_on.get():
            return
        if status != "ok":
            self.wall_text.set("Не вдалося намалювати фон: " + payload)
            return
        self.root.after(1500, self.trim_mem)         # великий малюнок фону вже не потрібен
        if self.old_wall is None:
            cur = get_wallpaper()
            if cur and not is_our_wallpaper(cur[0]):
                self.old_wall = cur
                self.schedule_save()
        def done(ok):
            if ok:
                self.wall_text.set("")
            elif sys.platform == "win32":
                self.wall_text.set("Windows не дала змінити шпалери. Файл: " + payload)
            else:
                self.wall_text.set("Шпалери можна поставити лише у Windows. Файл: " + payload)

        self.set_wallpaper_async((payload,), done)

    def restore_wall(self):
        if self.old_wall is not None:
            self.set_wallpaper_async(
                tuple(self.old_wall),
                lambda ok: self.wall_text.set("Ваші шпалери повернулися." if ok
                                              else "Не вдалося повернути шпалери."))
            self.old_wall = None
            self.schedule_save()
        else:
            self.wall_text.set("Ваші шпалери й так на місці.")

    def queue_wallpaper(self, args):
        """Один потік і черга: шпалери ставляться строго по порядку й не блокують вікна."""
        if getattr(self, "_wp_queue", None) is None:
            self._wp_queue = q = queue.Queue()

            def worker():
                while True:
                    a, box, ready = q.get()
                    try:
                        box.append(set_wallpaper(*a))
                    except Exception:
                        box.append(False)
                    ready.set()
            threading.Thread(target=worker, daemon=True).start()
        box, ready = [], threading.Event()
        self._wp_last = ready
        self._wp_queue.put((args, box, ready))
        return box, ready

    def set_wallpaper_async(self, args, on_done):
        self._wp_seq = seq = getattr(self, "_wp_seq", 0) + 1
        box, ready = self.queue_wallpaper(args)

        def check():
            if not ready.is_set():
                self.root.after(150, check)
            elif seq == self._wp_seq:
                on_done(box[0])
        self.root.after(150, check)

    # --- сторінка «Налаштування» ---
    def page_settings(self, f):
        g = self.ui_group(f)
        tr = self.ui_text
        self.ui_chips(self.ui_row(g, tr("language", "Мова")),
                      [("uk", tr("uk", "Українська")), ("en", tr("en", "English")),
                       ("pl", tr("pl", "Polski"))],
                      get=self.ui_language.get, put=self.set_ui_language,
                      watch=(self.ui_language,)).pack()
        self.ui_chips(self.ui_row(g, tr("theme", "Тема")),
                      [("dark", tr("dark", "Темна")), ("light", tr("light", "Світла")),
                       ("purple", tr("purple", "Фіолетова"))],
                      get=self.panel_theme_key, put=self.set_panel_theme).pack()
        self.ui_chips(self.ui_row(g, tr("avatar", "Аватарка"),
                                  "Іконка Nimbo в панелі, на вікні й біля годинника"),
                      [(False, tr("blue", "Блакитна")), (True, tr("purple", "Фіолетова"))],
                      get=self.avatar_purple.get, put=self.set_avatar).pack()
        self.ui_switch(self.ui_row(g, tr("show_over", "Показувати поверх програм"),
                                   tr("show_over_sub", "Інакше погода ховається за вікнами")),
                       self.over_apps, self.toggle_over).pack()
        self.ui_switch(self.ui_row(g, tr("autostart", "Запускати разом з комп'ютером"),
                                   tr("autostart_sub", "Після ввімкнення одразу йде сніг, панель згорнута")),
                       self.autostart, self.toggle_autostart).pack()
        self.ui_switch(self.ui_row(g, "Тихий режим",
                                   "Ховати ефекти, поки на весь екран гра чи відео"),
                       self.quiet_on).pack()
        self.ui_switch(self.ui_row(g, "Економія заряду",
                                   "Рідші кадри, коли ноутбук працює від акумулятора"),
                       self.eco_on).pack()
        self.ui_switch(self.ui_row(g, "Гарячі клавіші",
                                   "Ctrl+Alt+Shift: S — пауза, N — вогники з іменем, P — панель"),
                       self.hotkeys_on).pack()
        r = self.ui_row(g, "Дзвіночки щогодини", "Короткий сигнал о 9:00–22:00")
        self.ui_button(r, "Послухати",
                       lambda: threading.Thread(target=self.play_chime, daemon=True).start()
                       ).pack(side="right", padx=(10, 0))
        self.ui_switch(r, self.chime_on).pack(side="right")
        r = self.ui_row(g, "Копія налаштувань", "Зберегти всі вибори у файл або повернути з файлу")
        self.ui_button(r, "Імпорт", self.import_settings).pack(side="right", padx=(8, 0))
        self.ui_button(r, "Експорт", self.export_settings).pack(side="right")
        r = self.ui_row(g, tr("quit_title", "Вийти з Nimbo"),
                        tr("quit_sub", "Хрестик лише ховає панель у значок біля годинника. "
                           "Тут — вийти зовсім, ваші шпалери повернуться"))
        self.ui_button(r, tr("exit", "Вийти"), self.quit, accent=True).pack()
        b = self.ui_block(self.ui_group(f))
        self.ui_button(b, tr("widgets", "Віджети робочого столу"), lambda: self.show_page("widgets"),
                       accent=True).pack(side="left")

    def page_countdown_settings(self, f):
        """Налаштування картки відліку: вигляд, позиція і власна подія."""
        C = self.C
        widget = self.ui_group(f, "Віджет «Відлік до свята»")
        self.ui_switch(self.ui_row(widget, "Показувати картку",
                                   "Картку можна перетягувати мишкою по робочому столу"),
                       self.countdown_on).pack()
        self.ui_switch(self.ui_row(widget, "Закріпити позицію",
                                   "Кругла шпилька у верхньому правому куті картки"),
                       self.countdown_pinned, self.save_now).pack()
        self.ui_chips(self.ui_row(widget, "Сезонна палітра",
                                  "Змінює кольори лише картки відліку"),
                      [(key, value["name"]) for key, value in COUNTDOWN_PALETTES.items()],
                      get=self.countdown_palette.get, put=self.countdown_palette.set,
                      watch=(self.countdown_palette,)).pack()
        self.ui_chips(self.ui_row(widget, "Розмір"), SIZE_CHIPS,
                      get=self.countdown_size.get, put=self.countdown_size.set,
                      watch=(self.countdown_size,)).pack()
        r = self.ui_row(widget, "Розташування", "Якщо картка загубилась за краєм екрана")
        self.ui_button(r, "Повернути в кут", self.reset_countdown_position).pack()

        ev = self.ui_group(f, "Власна подія")
        # поля редагування окремі від збереженої події: картка не «скаче», поки ви друкуєте
        if not self.custom_edit_name.get() and not self.custom_edit_at.get():
            self.custom_edit_name.set(self.custom_holiday_name.get())
            saved = load_event_datetime(self.custom_holiday_at.get())
            self.custom_edit_at.set(saved.strftime(CUSTOM_AT_FORMAT) if saved else
                                    self.custom_holiday_at.get())
        row = self.ui_row(ev, "Назва", "Наприклад: Відпустка, День народження")
        self.ui_entry(row, self.custom_edit_name, width=24).pack()
        row = self.ui_row(ev, "Дата й час",
                          "Пишіть як зручно: 31.12 23:59 · 1 червня 18:30 · "
                          "завтра 9:00 · через 3 дні · 2027-06-01 09:00")
        entry = self.ui_entry(row, self.custom_edit_at, width=24)
        entry.pack()
        entry.bind("<Return>", lambda e: self.save_custom_holiday())

        preview = tk.StringVar()
        block = self.ui_block(ev)
        note = self.ui_note(block, var=preview)
        note.pack(fill="x")

        def update_preview():
            text = self.custom_edit_at.get().strip()
            if not text:
                preview.set("Оберіть дату нижче або введіть її у поле вище.")
                note.config(fg=C["muted"])
                return
            dt = parse_event_datetime(text)
            if dt is None:
                preview.set("Не вдалося розпізнати дату. Приклад: 31.12 23:59")
                note.config(fg=C["err"])
                return
            now = datetime.datetime.now()
            when = format_event_date(dt, with_time=True, now=now)
            if dt <= now:
                preview.set(f"→ {when} — цей час уже минув")
                note.config(fg=C["err"])
            else:
                preview.set(f"→ {when} · {describe_until((dt - now).total_seconds())}")
                note.config(fg=C["accent"])

        self.watch(self.custom_edit_at, update_preview)
        update_preview()

        # швидкий вибір
        quick = self.ui_block(ev)
        tk.Label(quick, text="Швидко:", bg=C["card"], fg=C["muted"],
                 font=self.ui_font(9)).pack(side="left", padx=(0, 8))
        for title, spec in (("+1 год", "+1 год"), ("Сьогодні 18:00", "сьогодні 18:00"),
                            ("Завтра 09:00", "завтра 09:00"), ("Через тиждень", "+1 тиж"),
                            ("Новий рік", "01.01 00:00")):
            self.ui_button(quick, title,
                           lambda s=spec: self.pick_custom_time(s)).pack(side="left", padx=(0, 6))

        # вибір із полів: день · місяць · рік · години : хвилини
        picker = self.ui_block(ev)
        tk.Label(picker, text="Обрати:", bg=C["card"], fg=C["muted"],
                 font=self.ui_font(9)).pack(side="left", padx=(0, 8))
        base = parse_event_datetime(self.custom_edit_at.get()) or \
            (datetime.datetime.now() + datetime.timedelta(days=1)).replace(
                hour=9, minute=0, second=0, microsecond=0)
        now_year = datetime.datetime.now().year
        self._pick_vars = {}
        fields = (("day", 1, 31, 3, base.day, "."), ("month", 1, 12, 3, base.month, "."),
                  ("year", now_year, now_year + 20, 5, base.year, "  "),
                  ("hour", 0, 23, 3, base.hour, ":"), ("minute", 0, 59, 3, base.minute, ""))
        for key, lo, hi, width, value, sep in fields:
            var = tk.StringVar(value=f"{value:02d}" if key != "year" else str(value))
            self._pick_vars[key] = var
            spin = tk.Spinbox(picker, from_=lo, to=hi, textvariable=var, width=width,
                              wrap=True, format="%02.0f" if key != "year" else "%4.0f",
                              justify="center", bg=C["seg"], fg=C["fg"],
                              buttonbackground=C["btn"], insertbackground=C["fg"],
                              relief="flat", bd=0, highlightthickness=1,
                              highlightbackground=C["seg_line"], highlightcolor=C["accent"],
                              font=self.ui_font(10))
            var.set(f"{value:02d}" if key != "year" else str(value))
            spin.pack(side="left")
            spin.bind("<Return>", lambda e: self.apply_picker())
            if sep:
                tk.Label(picker, text=sep, bg=C["card"], fg=C["muted"],
                         font=self.ui_font(10, True)).pack(side="left", padx=2)
        self.ui_button(picker, "Підставити", self.apply_picker).pack(side="left", padx=(10, 0))

        actions = self.ui_block(ev)
        self.ui_button(actions, "Зберегти відлік", self.save_custom_holiday,
                       accent=True).pack(side="left")
        self.ui_button(actions, "Очистити", self.clear_custom_holiday).pack(side="left", padx=8)
        self.ui_note(actions, var=self.countdown_note).pack(side="left", padx=8)

    def cd_say(self, text):
        """Повідомлення під кнопками власної події (зникає за кілька секунд)."""
        self.countdown_note.set(text)
        if self._cd_note_after:
            self.root.after_cancel(self._cd_note_after)
        self._cd_note_after = self.root.after(6000, lambda: self.countdown_note.set(""))

    def pick_custom_time(self, spec):
        """Кнопки швидкого вибору: підставити дату в поле й у вибір."""
        dt = parse_event_datetime(spec)
        if dt is None:
            return
        self.custom_edit_at.set(dt.strftime(CUSTOM_AT_FORMAT))
        self.sync_picker(dt)

    def sync_picker(self, dt):
        pv = getattr(self, "_pick_vars", None) or {}
        values = {"day": f"{dt.day:02d}", "month": f"{dt.month:02d}", "year": str(dt.year),
                  "hour": f"{dt.hour:02d}", "minute": f"{dt.minute:02d}"}
        for key, var in pv.items():
            try:
                var.set(values[key])
            except tk.TclError:
                pass

    def apply_picker(self):
        pv = getattr(self, "_pick_vars", None) or {}
        try:
            parts = {k: int(float(v.get())) for k, v in pv.items()}
            dt = datetime.datetime(parts["year"], parts["month"], parts["day"],
                                   parts["hour"], parts["minute"])
        except (ValueError, KeyError, tk.TclError):
            self.cd_say("Такої дати не існує — перевірте день і місяць.")
            return
        self.custom_edit_at.set(dt.strftime(CUSTOM_AT_FORMAT))

    def save_custom_holiday(self):
        name = self.custom_edit_name.get().strip() or "Моя подія"
        value = self.custom_edit_at.get().strip()
        event_at = parse_event_datetime(value)
        if event_at is None:
            self.cd_say("Не вдалося розпізнати дату. Приклад: 31.12 23:59 або 2027-06-01 09:00.")
            return
        if event_at <= datetime.datetime.now():
            self.cd_say("Цей час уже минув — оберіть дату в майбутньому.")
            return
        canonical = event_at.strftime(CUSTOM_AT_FORMAT)   # той самий формат у settings.json
        self.custom_edit_name.set(name)
        self.custom_edit_at.set(canonical)
        self.sync_picker(event_at)
        self.custom_holiday_name.set(name)
        self.custom_holiday_at.set(canonical)
        self.refresh_countdown()
        self.update_catcher()
        self.save_now()
        self.cd_say(f"Збережено: {name}, {format_event_date(event_at, with_time=True)}.")

    def clear_custom_holiday(self):
        self.custom_holiday_name.set("")
        self.custom_holiday_at.set("")
        self.custom_edit_name.set("")
        self.custom_edit_at.set("")
        self.refresh_countdown()
        self.save_now()
        self.cd_say("Власну подію прибрано — картка показує найближче свято.")

    def page_widgets(self, f):
        g = self.ui_group(f, "Годинник на робочому столі")
        self.ui_switch(self.ui_row(g, "Показувати годинник",
                                   "День тижня, дата й час великими літерами. "
                                   "Ховається, коли вікна його закривають"),
                       self.clock_on).pack()
        self.ui_chips(self.ui_row(g, "Мова"), [("en", "English"), ("uk", "Українська")],
                      get=self.clock_lang.get, put=self.clock_lang.set,
                      watch=(self.clock_lang,)).pack()
        self.ui_chips(self.ui_row(g, "Де"), [("center", "Центр"), ("top", "Згори"),
                                             ("left", "Ліворуч")],
                      get=self.clock_pos.get, put=self.clock_pos.set,
                      watch=(self.clock_pos,)).pack()
        self.ui_chips(self.ui_row(g, "Розмір", "Лише годинника — в інших віджетів свій"),
                      SIZE_CHIPS,
                      get=self.clock_size.get, put=self.clock_size.set,
                      watch=(self.clock_size,)).pack()
        self.clock_font_update_note()
        self.ui_chips(self.ui_row(g, "Шрифт", subvar=self.clock_font_note), CLOCK_FONTS,
                      get=self.clock_font.get,
                      put=lambda k: self.font_picker() if k == "custom" else self.clock_font.set(k),
                      watch=(self.clock_font,), cols=3).pack()
        self.ui_chips(self.ui_row(g, "Підкладка", "«Контур» і «Картка» добре видно на "
                                                  "будь-яких шпалерах"),
                      [("outline", "Контур"), ("shadow", "Тінь"), ("card", "Картка")],
                      get=self.widget_bg.get, put=self.widget_bg.set,
                      watch=(self.widget_bg,)).pack()
        self.ui_chips(self.ui_row(g, "Колір", "Для годинника, прогнозу й плеєра"),
                      [("white", "Білий"), ("lav", "Лаванда"), ("ice", "Лід"), ("rose", "Рожевий")],
                      get=self.clock_color.get, put=self.clock_color.set,
                      watch=(self.clock_color,)).pack()
        self.ui_switch(self.ui_row(g, "Закріпити позицію",
                                   "Без закріплення годинник можна перетягнути мишкою. "
                                   "Закріплений — пропускає кліки наскрізь"),
                       self.clock_pinned, self.save_now).pack()
        self.ui_button(self.ui_row(g, "Положення", "Повернути на стандартне місце"),
                       "Скинути", lambda: self.reset_widget_pos("clock")).pack()

        g2 = self.ui_group(f, "Прогноз погоди")
        self.ui_switch(self.ui_row(g2, "Показувати прогноз",
                                   "Під годинником: погода зараз і на 3 дні. "
                                   "Дані Open-Meteo, оновлення кожні 20 хвилин"),
                       self.forecast_on).pack()
        r = self.ui_row(g2, "Місто", subvar=self.forecast_text)
        self.ui_entry(r, self.forecast_city, width=14).pack(side="left")
        self.ui_button(r, "Оновити", lambda: self.forecast_refresh(manual=True),
                       accent=True).pack(side="left", padx=(6, 0))
        self.ui_button(self.ui_row(g2, "Кілька міст",
                                   "Через кому: «Київ, Львів». Подвійний клік по картці — наступне місто"),
                       "Наступне місто", self.forecast_next_city).pack()
        self.ui_switch(self.ui_row(g2, "Ефекти за погодою",
                                   "Сніг, дощ чи гроза з блискавками на екрані — як за вікном"),
                       self.weather_sync, self.apply_weather_sync).pack()
        self.ui_chips(self.ui_row(g2, "Розмір"), SIZE_CHIPS,
                      get=self.forecast_size.get, put=self.forecast_size.set,
                      watch=(self.forecast_size,)).pack()
        self.ui_switch(self.ui_row(g2, "Закріпити позицію",
                                   "Прогноз тягається окремо від годинника. "
                                   "Закріплений — пропускає кліки наскрізь"),
                       self.forecast_pinned, self.save_now).pack()
        self.ui_button(self.ui_row(g2, "Положення", "Повернути під годинник"),
                       "Скинути", lambda: self.reset_widget_pos("forecast")).pack()

        g3 = self.ui_group(f, "Музика")
        self.ui_switch(self.ui_row(g3, "Показувати плеєр",
                                   "Картка під годинником: трек і кнопки ◀◀ ❚❚ ▶▶. Керує "
                                   "Spotify, браузером та іншими плеєрами Windows"),
                       self.music_on).pack()
        self.ui_chips(self.ui_row(g3, "Вигляд", "«Без фону» — плаває над шпалерами, як на фото"),
                      [("float", "Без фону"), ("card", "Картка")],
                      get=self.music_style.get, put=self.music_style.set,
                      watch=(self.music_style,)).pack()
        self.ui_chips(self.ui_row(g3, "Розмір"), SIZE_CHIPS,
                      get=self.music_size.get, put=self.music_size.set,
                      watch=(self.music_size,)).pack()
        self.ui_switch(self.ui_row(g3, "Закріпити позицію",
                                   "Плеєр можна перетягнути мишкою; значок шпильки в куті "
                                   "картки теж закріплює його"),
                       self.music_pinned, self.save_now).pack()
        self.ui_button(self.ui_row(g3, "Положення", "Повернути під годинник"),
                       "Скинути", lambda: self.reset_widget_pos("music")).pack()
        self.ui_note(g3, var=self.music_note).pack(anchor="w", padx=16, pady=(0, 10))

        self.page_countdown_settings(f)                # відлік до свята — теж тут

    # ---------- годинник і прогноз на робочому столі ----------
    def build_clock_widget(self):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=KEY)
        try:
            win.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        win.withdraw()
        cv = tk.Canvas(win, bg=KEY, highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        self.clock_win, self.clock_cv = win, cv
        for v in (self.clock_on, self.clock_lang, self.clock_pos, self.clock_size,
                  self.forecast_on, self.clock_font, self.clock_font_custom, self.clock_color,
                  self.widget_bg):
            self.trace_once(v, "self_clock_redraw_force_True", lambda *a: self.clock_redraw(force=True))
        for v in (self.clock_font, self.clock_font_custom):
            self.trace_once(v, "self_clock_font_update_note", lambda *a: self.clock_font_update_note())
        self.trace_once(self.forecast_on, "self_forecast_refresh", lambda *a: self.forecast_refresh())
        self.bind_widget_drag("clock")

    def log_error(self, where):
        """Дописує помилку в %APPDATA%\\Nimbo\\error.log, щоб програма не мовчала."""
        try:
            import traceback
            path = os.path.join(data_dir(), "error.log")
            if os.path.exists(path) and os.path.getsize(path) > 200_000:
                os.remove(path)
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} {where}\n")
                f.write(traceback.format_exc() + "\n")
        except Exception:
            pass

    def defer_for_scroll(self, key):
        """Панель гортають — фонові віджети (годинник, прогноз, плеєр, таймер) чекають кілька
        десятків мс і оновлюються після, щоб прокрутка не відчувала їх. Не довше 2 с підряд."""
        now = time.monotonic()
        if getattr(self, "_scroll_goal", None) is None and now >= getattr(self, "_busy_until", 0):
            self.__dict__.pop("_defer_" + key, None)
            return False
        t0 = self.__dict__.setdefault("_defer_" + key, now)
        if now - t0 > 2.0:
            self.__dict__.pop("_defer_" + key, None)
            return False
        return True

    def clock_tick(self):
        if self._cd_stopped:
            return
        if self.defer_for_scroll("clock"):
            self.root.after(120, self.clock_tick)
            return
        # кожен крок окремо: збій плеєра чи прогнозу більше не зупиняє годинник
        for name, step in (("clock_redraw", self.clock_redraw),
                           ("clock_visibility", self.clock_visibility),
                           ("forecast_redraw", self.forecast_redraw),
                           ("forecast_visibility", self.forecast_visibility),
                           ("widgets_layer", self.widgets_to_desktop),
                           ("music_update", self.music_update),
                           ("forecast", self._forecast_step)):
            try:
                step()
            except tk.TclError:
                pass
            except Exception:
                self.log_error(name)
        self.root.after(1000, self.clock_tick)

    def _forecast_step(self):
        if (self.forecast_on.get() and not self._fc_busy
                and time.monotonic() >= self._fc_next):
            self.forecast_refresh()

    def clock_lines(self):
        """Рядки прогнозу під годинником (або порожньо)."""
        fc = self._fc if self.forecast_on.get() else None
        if not fc:
            return "", ""
        icon, desc = wmo_info(fc["code"])
        now = f"{icon}  {fmt_temp(fc['temp'])}   {desc} · {fc['place']}"
        lang = "uk" if self.clock_lang.get() == "uk" else "en"
        today = datetime.date.today()
        parts = []
        for day, code, hi, lo in fc["days"]:
            if day <= today:
                continue
            parts.append(f"{CLOCK_SHORT[lang][day.weekday()]}  {wmo_info(code)[0]}  "
                         f"{fmt_temp(hi)} / {fmt_temp(lo)}")
            if len(parts) == 3:
                break
        return now, "      ".join(parts)

    def forecast_days(self, lang):
        """До 3 наступних днів: (день, значок, «макс / мін»)."""
        out = []
        today = datetime.date.today()
        for day, code, hi, lo in (self._fc or {}).get("days", []):
            if day <= today:
                continue
            out.append((CLOCK_SHORT[lang][day.weekday()], wmo_info(code)[0],
                        f"{fmt_temp(hi)} / {fmt_temp(lo)}"))
            if len(out) == 3:
                break
        return out

    def draw_forecast_card(self, cv, cx, top, px, fg, lang):
        """Прогноз у власній картці: намальовані значки, «пігулки» з деталями, плитки днів."""
        import tkinter.font as tkfont
        fc = self._fc
        if not fc and not self._fc_busy:
            return
        W = px(400)
        x0, x1 = cx - W / 2, cx + W / 2
        pad = px(18)
        kind = WX_KIND.get(wmo_info(fc["code"])[0], "cloud") if fc else "cloud"
        c_top = mix_hex(FC_CARD_BG, WX_TINT[kind], 0.22)
        c_bot = mix_hex(FC_CARD_BG, "#05030f", 0.35)
        dim = mix_hex(fg, "#8f86b8", 0.42)
        line = mix_hex(c_top, fg, 0.2)
        tile = mix_hex(FC_CARD_BG, fg, 0.08)
        y = top + pad
        if not fc:
            cv.create_text(cx, y + px(10), text="Завантажую прогноз…" if lang == "uk"
                           else "Loading forecast…", fill=dim, font=("Segoe UI", -px(14)))
            bottom = y + px(20) + pad
        else:
            desc = wmo_info(fc["code"])[1]
            # верх: значок і температура ліворуч, опис і місто праворуч
            cy = y + px(30)
            draw_wx_icon(cv, kind, x0 + pad + px(30), cy, px(62))
            cv.create_text(x0 + pad + px(72), cy, text=fmt_temp(fc["temp"]), anchor="w",
                           fill=fg, font=("Segoe UI Light", -px(48)))
            xr = x1 - pad
            cv.create_text(xr, cy - px(11), text=desc[:1].upper() + desc[1:], anchor="e",
                           fill=fg, font=("Segoe UI Semibold", -px(16)))
            ncity = len(self.forecast_cities())
            place_txt = str(fc.get("place", "")) + (f"  ·  {self._fc_idx % ncity + 1}/{ncity}" if ncity > 1 else "")
            cv.create_text(xr, cy + px(11), text=place_txt, anchor="e",
                           fill=dim, font=("Segoe UI", -px(12)))
            y = cy + px(42)
            # «пігулки»: відчувається і вітер
            extra = []
            if fc.get("feels") is not None:
                extra.append(("Відчувається " if lang == "uk" else "Feels like ")
                             + fmt_temp(fc["feels"]))
            if fc.get("wind") is not None:
                extra.append(("Вітер " if lang == "uk" else "Wind ")
                             + f"{float(fc['wind']):.0f} " + ("м/с" if lang == "uk" else "m/s"))
            if extra:
                f_p = ("Segoe UI", -px(12))
                fm = tkfont.Font(root=cv, font=f_p)
                ph, xp = px(26), x0 + pad
                for t_ in extra:
                    pw = fm.measure(t_) + px(24)
                    cv.create_polygon(rr_points(xp, y, xp + pw, y + ph, ph / 2), fill=tile,
                                      outline=line)
                    cv.create_text(xp + pw / 2, y + ph / 2, text=t_, fill=fg, font=f_p)
                    xp += pw + px(8)
                y += ph + px(12)
            # попередження: дощ, сніг, гроза, ожеледиця
            alerts = forecast_alerts(fc, lang)
            if alerts:
                f_p = ("Segoe UI Semibold", -px(12))
                fm = tkfont.Font(root=cv, font=f_p)
                ph, xp = px(26), x0 + pad
                warn = mix_hex(FC_CARD_BG, "#ffb84d", 0.30)
                for _k, t_ in alerts:
                    pw = fm.measure("⚠ " + t_) + px(24)
                    if xp + pw > x1 - pad and xp > x0 + pad:
                        xp, y = x0 + pad, y + ph + px(6)
                    cv.create_polygon(rr_points(xp, y, xp + pw, y + ph, ph / 2), fill=warn,
                                      outline=mix_hex(line, "#ffb84d", 0.5))
                    cv.create_text(xp + pw / 2, y + ph / 2, text="⚠ " + t_, fill="#ffe3b0", font=f_p)
                    xp += pw + px(8)
                y += ph + px(12)
            # графік температури на найближчі 24 години
            hrs = fc.get("hours") or []
            if len(hrs) >= 6:
                temps = [float(h_[1]) for h_ in hrs]
                lo_t, hi_t = min(temps), max(temps)
                span_t = max(2.0, hi_t - lo_t)
                gx0, gx1 = x0 + pad + px(10), x1 - pad - px(10)
                cv.create_text(x0 + pad, y, text="Найближчі 24 години" if lang == "uk" else "Next 24 hours",
                               anchor="nw", fill=dim, font=("Segoe UI", -px(11)))
                gy0, gy1 = y + px(30), y + px(30) + px(46)
                n_ = len(hrs)
                cv.create_line(gx0, gy1 + px(4), gx1, gy1 + px(4), fill=line)
                pts = []
                for i_, t_ in enumerate(temps):
                    pts += [gx0 + (gx1 - gx0) * i_ / (n_ - 1),
                            gy1 - (gy1 - gy0) * (t_ - lo_t) / span_t]
                cv.create_line(*pts, fill=mix_hex("#7fc4ff", "#ffb84d", 0.5), width=max(2, px(2)),
                               smooth=True, capstyle="round", joinstyle="round")
                cv.create_oval(pts[0] - px(3), pts[1] - px(3), pts[0] + px(3), pts[1] + px(3),
                               fill=fg, outline="")
                ihi, ilo = temps.index(hi_t), temps.index(lo_t)
                for i_, up in ((ihi, True), (ilo, False)):
                    if not up and ilo == ihi:
                        continue                              # усі значення однакові
                    cv.create_text(pts[2 * i_], pts[2 * i_ + 1] + (-px(9) if up else px(10)),
                                   text=fmt_temp(temps[i_]), fill=fg, font=("Segoe UI", -px(11)))
                for i_ in range(0, n_, 6):
                    cv.create_text(gx0 + (gx1 - gx0) * i_ / (n_ - 1), gy1 + px(13),
                                   text="%02d" % hrs[i_][0].hour, fill=dim, font=("Segoe UI", -px(10)))
                y = gy1 + px(28)
            # наступні дні: окремі плитки зі смужкою «мін — макс»
            today = datetime.date.today()
            days = [d for d in fc.get("days", []) if d[0] > today][:3]
            if days:
                lo_all = min(float(d[3]) for d in days)
                hi_all = max(float(d[2]) for d in days)
                span = max(1.0, hi_all - lo_all)
                gap, th = px(8), px(100)
                tw = (W - 2 * pad - gap * (len(days) - 1)) / len(days)
                for i, (day, code, hi, lo) in enumerate(days):
                    tx = x0 + pad + (tw + gap) * i
                    mx = tx + tw / 2
                    cv.create_polygon(rr_points(tx, y, tx + tw, y + th, px(14)), fill=tile,
                                      outline=line)
                    draw_spaced(cv, CLOCK_SHORT[lang][day.weekday()], mx, y + px(9),
                                ("Segoe UI Semibold", -px(12)), px(2), dim)
                    draw_wx_icon(cv, WX_KIND.get(wmo_info(code)[0], "cloud"), mx, y + px(46),
                                 px(32))
                    cv.create_text(mx - px(3), y + px(72), text=fmt_temp(hi), anchor="e",
                                   fill=fg, font=("Segoe UI Semibold", -px(13)))
                    cv.create_text(mx + px(3), y + px(72), text=fmt_temp(lo), anchor="w",
                                   fill=dim, font=("Segoe UI", -px(13)))
                    bx0, bx1, by = tx + px(14), tx + tw - px(14), y + px(88)
                    bw = max(2, px(3))
                    cv.create_line(bx0, by, bx1, by, fill=mix_hex(tile, fg, 0.14), width=bw,
                                   capstyle="round")
                    s0 = bx0 + (bx1 - bx0) * (float(lo) - lo_all) / span
                    s1 = bx0 + (bx1 - bx0) * (float(hi) - lo_all) / span
                    cv.create_line(s0, by, max(s1, s0 + 1), by, width=bw, capstyle="round",
                                   fill=mix_hex("#7fc4ff", "#ffb84d",
                                                (float(hi) - lo_all) / span))
                y += th + px(14)
            bottom = y + pad - px(14)
        draw_glass_card(cv, x0, top, x1, bottom, px(22), c_top, c_bot, line, tags=("w_card",))
        cv.tag_lower("w_card")

    def clock_fonts(self, lang):
        """(шрифт дня або None — векторні літери, шрифт дати й часу)."""
        import tkinter.font as tkfont
        fams = set(tkfont.families())
        key = self.clock_font.get()
        if key == "custom" and self.clock_font_custom.get() in fams:
            f = self.clock_font_custom.get()
            return f, f
        big, small = CLOCK_FONT_FAMILIES.get(key, (None, "Segoe UI Semibold"))
        if big == "Anurati" and (lang != "en" or big not in fams):
            big = None                                   # кирилиці в Anurati немає
        if big and big not in fams:
            big = "Segoe UI Light"
        if small not in fams:
            small = "Segoe UI Semibold"
        return big, small

    def clock_font_update_note(self):
        key = self.clock_font.get()
        if key == "custom":
            self.clock_font_note.set(f"Зараз: {self.clock_font_custom.get() or '—'}")
        elif key == "vector":
            self.clock_font_note.set("Тонкі літери як на фото — ставити нічого не треба")
        elif key == "anurati":
            self.clock_font_note.set("Якщо Anurati не встановлено — літери «як на фото»")
        else:
            self.clock_font_note.set("«Свій…» — будь-який шрифт із Windows")

    def font_picker(self):
        """Вікно вибору будь-якого встановленого шрифту з пошуком і переглядом."""
        import tkinter.font as tkfont
        C = self.C
        old = getattr(self, "_font_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        top = tk.Toplevel(self.root)
        self._font_win = top
        top.title("Шрифт годинника")
        top.configure(bg=C["bg"])
        top.transient(self.root)
        top.geometry("460x560")
        tk.Label(top, text="Пошук шрифту", bg=C["bg"], fg=C["fg"],
                 font=self.ui_font(11, True)).pack(anchor="w", padx=16, pady=(14, 4))
        q = tk.StringVar()
        ent = self.ui_entry(top, q, 30)
        ent.pack(fill="x", padx=16)
        lb = tk.Listbox(top, bg=C["card"], fg=C["fg"], selectbackground=C["accent"],
                        selectforeground=C["accent_fg"], relief="flat", bd=0,
                        highlightthickness=1, highlightbackground=C["line"],
                        activestyle="none", font=self.ui_font(10))
        lb.pack(fill="both", expand=True, padx=16, pady=10)
        prev = tk.Canvas(top, bg="#160f2b", height=110, highlightthickness=1,
                         highlightbackground=C["line"])
        prev.pack(fill="x", padx=16)
        fams = sorted({f for f in tkfont.families() if not f.startswith("@")}, key=str.lower)
        shown = []

        def show(fam):
            prev.delete("all")
            w = max(prev.winfo_width(), 400)
            lang = "uk" if self.clock_lang.get() == "uk" else "en"
            now = datetime.datetime.now()
            fg = CLOCK_COLORS.get(self.clock_color.get(), "#f3f5ff")
            y = draw_spaced(prev, CLOCK_DAYS[lang][now.weekday()], w / 2, 14, (fam, -34), 10,
                            fg, CLOCK_SHADOW)
            draw_spaced(prev, f"{now.day}  {CLOCK_MONTHS[lang][now.month - 1]},  {now:%H:%M}",
                        w / 2, y + 6, (fam, -15), 3, fg, CLOCK_SHADOW)

        def fill(*a):
            s = q.get().strip().lower()
            shown[:] = [f for f in fams if s in f.lower()]
            lb.delete(0, "end")
            for f in shown:
                lb.insert("end", f)
            cur = self.clock_font_custom.get()
            if cur in shown:
                i = shown.index(cur)
                lb.selection_set(i)
                lb.see(i)

        def pick(e=None):
            i = lb.curselection()
            if i:
                show(shown[i[0]])

        def apply(e=None):
            i = lb.curselection()
            if not i:
                return
            self.clock_font_custom.set(shown[i[0]])
            self.clock_font.set("custom")
            top.destroy()

        q.trace_add("write", fill)
        lb.bind("<<ListboxSelect>>", pick)
        lb.bind("<Double-1>", apply)
        lb.bind("<Return>", apply)
        bar = tk.Frame(top, bg=C["bg"])
        bar.pack(fill="x", padx=16, pady=12)
        self.ui_button(bar, "Застосувати", apply, accent=True).pack(side="right")
        self.ui_button(bar, "Скасувати", top.destroy).pack(side="right", padx=(0, 8))
        tk.Label(bar, text="Подвійний клік — одразу застосувати", bg=C["bg"], fg=C["muted"],
                 font=self.ui_font(9)).pack(side="left")
        fill()
        top.after(60, lambda: (pick() if lb.curselection() else
                               show(self.clock_font_custom.get() or "Segoe UI Light")))
        ent.focus_set()

    def clock_redraw(self, force=False):
        import tkinter.font as tkfont
        win, cv = self.clock_win, self.clock_cv
        if win is None:
            return
        show_clock = self.clock_on.get()
        if not show_clock:
            if win.winfo_ismapped():
                win.withdraw()
            self._clock_sig = None
            self._clock_rect = None
            return
        now = datetime.datetime.now()
        lang = "uk" if self.clock_lang.get() == "uk" else "en"
        style, color = (self.clock_font.get(), self.clock_font_custom.get(),
                        self.widget_bg.get(), self.clock_lang.get()), self.clock_color.get()
        sig = (now.strftime("%Y%m%d%H%M"), show_clock, lang, self.clock_pos.get(),
               self.clock_size.get(), style, color, self.clock_pinned.get())
        if sig == self._clock_sig and not force:
            return
        self._clock_sig = sig

        k = CLOCK_SIZES.get(self.clock_size.get(), 1.0) * getattr(self, "_dpi", 1.0)

        def px(v):
            return max(1, int(round(v * k)))

        fg = CLOCK_COLORS.get(color, "#f3f5ff")
        dim = mix_hex(fg, "#8f86b8", 0.35)
        mode = self.widget_bg.get()
        sh = CLOCK_SHADOW
        ol = WIDGET_OUTLINE if mode == "outline" else None
        cv.delete("all")
        cx, y = px(700), px(8)
        if show_clock:
            day = CLOCK_DAYS[lang][now.weekday()]
            big, small = self.clock_fonts(lang)
            if big is None and all(c in VEC_GLYPHS for c in day):
                y = draw_vector_word(cv, day, cx, y, px(56), fg, sh, outline=ol) + px(18)
            elif big == "Anurati":
                y = draw_spaced(cv, day, cx, y, (big, -px(66)), px(24), fg, sh, outline=ol) + px(4)
            else:
                y = draw_spaced(cv, day, cx, y, (big or "Segoe UI Light", -px(64)), px(20),
                                fg, sh, outline=ol) + px(4)
            date = f"{now.day}  {CLOCK_MONTHS[lang][now.month - 1]},  {now.year}."
            y = draw_spaced(cv, date, cx, y, (small, -px(16)), px(4), dim, sh, outline=ol) + px(10)
            # час — більший, між двома тонкими лініями кольору пори року
            sk = season_key(now.date())
            acc = widget_accent(fg, now.date())
            f_time, track = (small, -px(26)), px(5)
            ft = tkfont.Font(root=cv, font=f_time)
            tstr = f"{now:%H:%M}"
            tw_ = sum(ft.measure(c) for c in tstr) + track * (len(tstr) - 1)
            my = y + ft.metrics("linespace") / 2
            ln, gap, lw = px(54), px(18), max(1, px(2))
            soft_line(cv, cx - tw_ / 2 - gap - ln, my, cx - tw_ / 2 - gap, acc, lw, sh, ol)
            soft_line(cv, cx + tw_ / 2 + gap, my, cx + tw_ / 2 + gap + ln, acc, lw, sh, ol)
            y = draw_spaced(cv, tstr, cx, y, f_time, track, fg, sh, outline=ol) + px(8)
            # пора року: значок і назва
            sname = SEASONS[sk][0 if lang == "uk" else 1]
            f_s, strack, isz = (small, -px(12)), px(4), px(16)
            fs = tkfont.Font(root=cv, font=f_s)
            sw_ = sum(fs.measure(c) for c in sname) + strack * (len(sname) - 1)
            sx = cx - (isz + px(8) + sw_) / 2
            draw_season_icon(cv, sk, sx + isz / 2, y + fs.metrics("linespace") / 2, isz, acc, ol)
            y = draw_spaced(cv, sname, sx + isz + px(8), y, f_s, strack, acc, sh, anchor="w",
                            outline=ol) + px(20)
            if mode == "card":                           # картка під годинником
                bx = cv.bbox("all")
                if bx:
                    p = px(24)
                    half = max((bx[2] - bx[0]) / 2 + p, px(200))
                    mid = (bx[0] + bx[2]) / 2
                    c_top = mix_hex(FC_CARD_BG, acc, 0.16)
                    draw_glass_card(cv, mid - half, bx[1] - p * 0.7, mid + half,
                                    bx[3] + p * 0.7, px(22), c_top,
                                    mix_hex(FC_CARD_BG, "#05030f", 0.35),
                                    mix_hex(c_top, fg, 0.2), tags=("w_card",))
                    cv.tag_lower("w_card")
                    y = bx[3] + p * 0.7 + px(14)
        box = cv.bbox("all")
        if not box:
            win.withdraw()
            return
        pad = px(6)
        cv.move("all", pad - box[0], pad - box[1])
        w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
        area = work_area() or (0, 0, self.root.winfo_screenwidth(),
                               self.root.winfo_screenheight())
        l, t, r, b = area
        pos = self.clock_pos.get()
        if pos == "left":
            x, yy = l + px(40), t + px(40)
        elif pos == "top":
            x, yy = (l + r - w) // 2, t + px(40)
        else:
            x, yy = (l + r - w) // 2, t + int((b - t) * 0.33)
        cv.config(width=w, height=h)
        x, yy = self.widget_pos("clock", w, h, (x, yy))
        pinned = self.clock_pinned.get()
        if not pinned:                                   # закріплений годинник — наскрізь
            self.draw_pin_chip("clock", cv, w, k, False)
        cv.config(cursor="" if pinned else "fleur")
        win.geometry(f"{w}x{h}+{x}+{yy}")
        self._clock_rect = (x, yy, x + w, yy + h)

    def clock_visibility(self):
        win = self.clock_win
        if win is None or self._clock_rect is None:
            return
        show = not self.widget_blocked(self._clock_rect, "clock" in self._wlive)
        if show and not win.winfo_ismapped():
            win.deiconify()
            self.widget_layer(win)
            if self.clock_hwnd is None:
                win.update_idletasks()
                self.clock_hwnd = self.apply_exstyle(win, self.clock_pinned.get())
        elif not show and win.winfo_ismapped():
            win.withdraw()

    # ---------- перетягування й закріплення годинника та плеєра ----------
    def widget_parts(self, name):
        if name == "clock":
            return self.clock_win, self.clock_cv, self.clock_pinned
        if name == "forecast":
            return self.forecast_win, self.forecast_cv, self.forecast_pinned
        return self.music_win, self.music_cv, self.music_pinned

    def widget_area(self):
        return work_area() or (0, 0, self.root.winfo_screenwidth(),
                               self.root.winfo_screenheight())

    def widget_pos(self, name, w, h, default):
        """Збережене (або живе під час перетягування) місце, інакше — стандартне."""
        self._wsize[name] = (w, h)
        pos = self._wlive.get(name)
        if pos is None:
            xv, yv = getattr(self, name + "_x"), getattr(self, name + "_y")
            if xv.get() < 0 or yv.get() < 0:
                return default
            pos = (xv.get(), yv.get())
        l, t, r, b = self.widget_area()
        return int(max(l, min(pos[0], r - w))), int(max(t, min(pos[1], b - h)))

    def bind_widget_drag(self, name):
        win, cv, pin = self.widget_parts(name)
        cv.bind("<ButtonPress-1>", lambda e: self.w_press(name, e), add="+")
        cv.bind("<B1-Motion>", lambda e: self.w_motion(name, e), add="+")
        cv.bind("<ButtonRelease-1>", lambda e: self.w_release(name, e), add="+")
        cv.bind("<Enter>", lambda e: self.w_chip(name, True), add="+")
        cv.bind("<Motion>", lambda e: self.w_chip(name, True), add="+")
        cv.bind("<Leave>", lambda e: self.w_chip_later(name), add="+")
        cv.tag_bind("w_pin", "<Enter>", lambda e: cv.config(cursor="hand2"))
        cv.tag_bind("w_pin", "<Leave>", lambda e: self.w_cursor(name))
        self.trace_once(pin, "self_apply_widget_pin_name", lambda *a: self.apply_widget_pin(name))
        for v in (getattr(self, name + "_x"), getattr(self, name + "_y")):
            self.trace_once(v, "self_widget_moved_name", lambda *a: self.widget_moved(name))

    def w_cursor(self, name):
        win, cv, pin = self.widget_parts(name)
        try:
            cv.config(cursor="" if pin.get() else "fleur")
        except tk.TclError:
            pass

    def draw_pin_chip(self, name, cv, W, k, pinned):
        """Маленька шпилька в куті віджета: з'являється при наведенні мишки."""
        self._wchip_on.discard(name)
        r = max(9, int(round(11 * k)))
        cx, cy = W - r - 3, r + 3
        acc = "#c08bff" if pinned else "#f3ecff"
        lw = max(1, int(round(1.5 * k)))
        tg = ("w_pin",)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#241a4a",
                       outline=mix_hex(acc, "#241a4a", 0.5), width=1, tags=tg)
        hr = r * 0.36
        cv.create_oval(cx - hr, cy - r * 0.58, cx + hr, cy + r * 0.06,
                       fill=acc if pinned else "", outline=acc, width=lw, tags=tg)
        cv.create_line(cx, cy + r * 0.06, cx, cy + r * 0.64, fill=acc, width=lw,
                       capstyle="round", tags=tg)
        cv.itemconfigure("w_pin", state="hidden")
        cv.tag_raise("w_pin")

    def w_chip(self, name, show):
        aid = self._wchip_after.pop(name, None)
        if aid:
            try:
                self.root.after_cancel(aid)
            except tk.TclError:
                pass
        if show and name in self._wchip_on:
            return
        cv = self.widget_parts(name)[1]
        try:
            cv.itemconfigure("w_pin", state="normal" if show else "hidden")
        except tk.TclError:
            return
        if show:
            self._wchip_on.add(name)
        else:
            self._wchip_on.discard(name)

    def w_chip_later(self, name):
        if name in self._wchip_after:
            return
        self._wchip_after[name] = self.root.after(900, lambda: self.w_chip(name, False))

    def w_press(self, name, e):
        win, cv, pin = self.widget_parts(name)
        tags = cv.gettags("current")
        self._wdrag = None
        self._wpress_pin = "w_pin" in tags
        if self._wpress_pin or pin.get():
            return
        if any(t.startswith("m_") for t in tags):        # кнопки плеєра — не тягнемо
            return
        if name == "music" and getattr(self, "_music_seek", None) is not None:
            return                                       # тягнуть смужку перемотки, а не віджет
        self._wdrag = [name, e.x_root - win.winfo_rootx(), e.y_root - win.winfo_rooty(), False]

    def w_motion(self, name, e):
        d = self._wdrag
        if not d or d[0] != name:
            return
        win = self.widget_parts(name)[0]
        w, h = self._wsize.get(name, (win.winfo_width(), win.winfo_height()))
        l, t, r, b = self.widget_area()
        x = int(max(l, min(e.x_root - d[1], r - w)))
        y = int(max(t, min(e.y_root - d[2], b - h)))
        if (x, y) == self._wlive.get(name):
            return
        d[3] = True
        self._wlive[name] = (x, y)
        win.geometry(f"+{x}+{y}")
        rect = (x, y, x + w, y + h)
        self.widget_fade(win, name, self.widget_blocked(rect))
        if name == "clock":
            self._clock_rect = rect
            self.widgets_follow()                        # прогноз і плеєр їдуть за годинником
        elif name == "forecast":
            self._forecast_rect = rect
            self.widgets_follow()                        # плеєр — за прогнозом
        else:
            self._music_rect = rect

    def w_release(self, name, e):
        win, cv, pin = self.widget_parts(name)
        if self._wpress_pin:
            self._wpress_pin = False
            if "w_pin" in cv.gettags("current"):
                self.toggle_widget_pin(name)
            return
        d, self._wdrag = self._wdrag, None
        self.widget_fade(win, name, False)
        if d and d[0] == name and d[3]:
            pos = self._wlive.pop(name, None)
            if pos:
                getattr(self, name + "_x").set(pos[0])
                getattr(self, name + "_y").set(pos[1])
            self.save_now()
            self.update_catcher()

    def toggle_widget_pin(self, name):
        pin = self.widget_parts(name)[2]
        pin.set(not pin.get())
        self.save_now()

    def apply_widget_pin(self, name):
        if name == "clock":
            if self.clock_hwnd and self.clock_win is not None:
                self.apply_exstyle(self.clock_win, self.clock_pinned.get())
            self.clock_redraw(force=True)
        elif name == "forecast":
            if self.forecast_hwnd and self.forecast_win is not None:
                self.apply_exstyle(self.forecast_win, self.forecast_pinned.get())
            self.forecast_redraw(force=True)
        else:
            self.music_redraw(force=True)
        self.w_cursor(name)
        self.update_catcher()

    def widget_moved(self, name):
        if name in self._wmoved_pending:
            return
        self._wmoved_pending.add(name)

        def run():
            self._wmoved_pending.discard(name)
            try:
                if name == "clock":
                    self.clock_redraw(force=True)
                if name in ("clock", "forecast"):
                    self.forecast_redraw(force=True)
                self.music_redraw(force=True)
                self.update_catcher()
            except tk.TclError:
                pass
        self.root.after_idle(run)

    def reset_widget_pos(self, name):
        self._wlive.pop(name, None)
        getattr(self, name + "_x").set(-1)
        getattr(self, name + "_y").set(-1)
        self.save_now()

    def music_default_pos(self, W, H, k):
        """Стандартне місце плеєра: під годинником."""
        l, t, r, b = self.widget_area()

        def px(v):
            return max(1, int(round(v * k)))
        anchor = self._clock_rect
        if (self._forecast_rect and self.forecast_on.get()
                and self.forecast_x.get() < 0 and self.forecast_y.get() < 0):
            anchor = self._forecast_rect
        if anchor:
            x0, y0, x1, y1 = anchor
            x = (x0 + x1 - W) // 2 if self.clock_pos.get() != "left" else x0 + px(6)
            y = y1 + px(14)
        else:
            x = l + px(40) if self.clock_pos.get() == "left" else (l + r - W) // 2
            y = t + px(40) if self.clock_pos.get() != "center" else t + int((b - t) * 0.33)
        return max(l, min(x, r - W)), max(t, min(y, b - H))

    def music_follow(self):
        self.widgets_follow()

    def widgets_follow(self):
        """Годинник рухається — прогноз і плеєр на стандартних місцях їдуть за ним."""
        for name in ("forecast", "music"):
            win = getattr(self, name + "_win")
            rect = getattr(self, "_" + name + "_rect")
            if win is None or rect is None or name in self._wlive:
                continue
            if getattr(self, name + "_x").get() >= 0 and getattr(self, name + "_y").get() >= 0:
                continue
            W, H = self._wsize.get(name, (0, 0))
            if not W:
                continue
            if name == "forecast":
                x, y = self.forecast_default_pos(W, H, self._forecast_k)
            else:
                x, y = self.music_default_pos(W, H, self._music_k)
            try:
                win.geometry(f"+{x}+{y}")
            except tk.TclError:
                continue
            setattr(self, "_" + name + "_rect", (x, y, x + W, y + H))

    # ---------- прогноз погоди: окремий віджет ----------
    def build_forecast_widget(self):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=KEY)
        try:
            win.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        win.withdraw()
        cv = tk.Canvas(win, bg=KEY, highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        self.forecast_win, self.forecast_cv = win, cv
        for v in (self.forecast_on, self.forecast_size, self.clock_color, self.clock_lang,
                  self.clock_pos):
            self.trace_once(v, "self_forecast_redraw_force_True", lambda *a: self.forecast_redraw(force=True))
        self.bind_widget_drag("forecast")
        cv.bind("<Double-Button-1>", lambda e: self.forecast_next_city(), add="+")

    def forecast_default_pos(self, w, h, k):
        """Стандартне місце прогнозу: під годинником (або там, де був би годинник)."""
        l, t, r, b = self.widget_area()

        def px(v):
            return max(1, int(round(v * k)))
        pos = self.clock_pos.get()
        if self._clock_rect:
            x0, y0, x1, y1 = self._clock_rect
            x = (x0 + x1 - w) // 2 if pos != "left" else x0 + px(6)
            y = y1 + px(10)
        elif pos == "left":
            x, y = l + px(40), t + px(40)
        elif pos == "top":
            x, y = (l + r - w) // 2, t + px(40)
        else:
            x, y = (l + r - w) // 2, t + int((b - t) * 0.33)
        return max(l, min(x, r - w)), max(t, min(y, b - h))

    def forecast_redraw(self, force=False):
        win, cv = self.forecast_win, self.forecast_cv
        if win is None:
            return
        if not self.forecast_on.get() or (not self._fc and not self._fc_busy):
            if win.winfo_ismapped():
                win.withdraw()
            self._forecast_sig = None
            self._forecast_rect = None
            return
        lang = "uk" if self.clock_lang.get() == "uk" else "en"
        pinned = self.forecast_pinned.get()
        sig = (id(self._fc), self._fc_idx, self._fc_busy, datetime.date.today(), lang,
               self.forecast_size.get(), self.clock_color.get(), pinned,
               self._clock_rect, self.clock_pos.get())
        if sig == self._forecast_sig and not force:
            return
        self._forecast_sig = sig
        k = CLOCK_SIZES.get(self.forecast_size.get(), 1.0) * getattr(self, "_dpi", 1.0)

        def px(v):
            return max(1, int(round(v * k)))

        fg = CLOCK_COLORS.get(self.clock_color.get(), "#f3f5ff")
        cv.delete("all")
        self.draw_forecast_card(cv, px(220), 0, px, fg, lang)
        box = cv.bbox("all")
        if not box:
            win.withdraw()
            self._forecast_rect = None
            return
        pad = 1
        cv.move("all", pad - box[0], pad - box[1])
        w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
        cv.config(width=w, height=h)
        self._forecast_k = k
        x, y = self.widget_pos("forecast", w, h, self.forecast_default_pos(w, h, k))
        if not pinned:                                   # закріплений — пропускає кліки
            self.draw_pin_chip("forecast", cv, w, k, False)
        cv.config(cursor="" if pinned else "fleur")
        win.geometry(f"{w}x{h}+{x}+{y}")
        self._forecast_rect = (x, y, x + w, y + h)

    def forecast_visibility(self):
        win = self.forecast_win
        if win is None or self._forecast_rect is None:
            return
        show = not self.widget_blocked(self._forecast_rect, "forecast" in self._wlive)
        if show and not win.winfo_ismapped():
            win.deiconify()
            self.widget_layer(win)
            if self.forecast_hwnd is None:
                win.update_idletasks()
                self.forecast_hwnd = self.apply_exstyle(win, self.forecast_pinned.get())
        elif not show and win.winfo_ismapped():
            win.withdraw()

    # ---------- музичний плеєр ----------
    def build_music_widget(self):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=KEY)
        try:
            win.attributes("-transparentcolor", KEY)   # кути картки — прозорі й «наскрізні»
        except tk.TclError:
            pass
        win.withdraw()
        cv = tk.Canvas(win, bg=KEY, highlightthickness=0, bd=0, closeenough=4)
        cv.pack(fill="both", expand=True)
        self.music_win, self.music_cv = win, cv
        self._music_seek = None       # частка 0..1, поки смужку тягнуть мишкою
        self._music_bar = None        # (x початку, x кінця) смужки прогресу на полотні
        self._seek_want = None
        self._seek_busy = False
        # перемотка: клік або перетягування смужки, колесо мишки — ±5 секунд
        cv.tag_bind("m_seek", "<Button-1>", self.music_seek_press)
        cv.tag_bind("m_seek", "<Enter>", lambda e: cv.config(cursor="hand2"))
        cv.tag_bind("m_seek", "<Leave>", lambda e: self._music_seek is None
                    and self.w_cursor("music"))
        cv.bind("<B1-Motion>", self.music_seek_drag, add="+")
        cv.bind("<ButtonRelease-1>", self.music_seek_release, add="+")
        cv.bind("<MouseWheel>", self.music_seek_wheel, add="+")
        for tag, action in (("m_prev", "previous"), ("m_play", "play_pause"),
                            ("m_next", "next")):
            cv.tag_bind(tag, "<Button-1>", lambda e, a=action: self.media_key(a))
            cv.tag_bind(tag, "<Enter>", lambda e: cv.config(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: self.w_cursor("music"))
        for v in (self.music_on, self.clock_pos, self.music_size, self.clock_on,
                  self.forecast_on, self.music_style, self.clock_color, self.clock_font,
                  self.clock_font_custom, self.widget_bg):
            self.trace_once(v, "self_music_redraw_force_True", lambda *a: self.music_redraw(force=True))
        self.trace_once(self.music_on, "self__music_poke", lambda *a: self._music_poke())
        self.bind_widget_drag("music")

    def _music_poke(self):
        self._music_next = 0.0
        if not self.music_on.get():
            self.music_note.set("")

    def media_key(self, action):
        """Мультимедійна клавіша Windows — її ловить активний плеєр."""
        if sys.platform != "win32":
            return
        vk = {"previous": 0xB1, "play_pause": 0xB3, "next": 0xB0}.get(action)
        if not vk:
            return
        try:
            u = ctypes.windll.user32
            u.keybd_event(vk, 0, 1, 0)
            u.keybd_event(vk, 0, 1 | 2, 0)
        except Exception:
            return
        if action == "play_pause" and self._music:          # одразу перемикаємо значок
            t, a, playing = self._music
            if self._music_tl:                              # смужка не стрибає назад
                p, d, st = self._music_tl
                self._music_tl = (p + (time.time() - st if playing else 0), d, time.time())
            self._music = (t, a, not playing)
            self.music_redraw(force=True)
        self._music_next = time.monotonic() + 0.6

    # --- перемотка треку ---
    def _music_seek_frac(self, e):
        bar = self._music_bar
        if not bar or bar[1] <= bar[0]:
            return None
        return max(0.0, min(1.0, (e.x - bar[0]) / float(bar[1] - bar[0])))

    def music_seek_press(self, e):
        frac = self._music_seek_frac(e)
        if frac is None or not self._music_tl:
            return
        self._music_seek = frac
        self.music_redraw(force=True)

    def music_seek_drag(self, e):
        if self._music_seek is None:
            return
        frac = self._music_seek_frac(e)
        if frac is None or abs(frac - self._music_seek) < 0.002:
            return
        self._music_seek = frac
        self.music_redraw(force=True)

    def music_seek_release(self, e):
        frac, self._music_seek = self._music_seek, None
        if frac is None:
            return
        self.w_cursor("music")
        tl = self._music_tl
        if tl and tl[1]:
            self.music_seek_to(frac * tl[1])
        else:
            self.music_redraw(force=True)

    def music_seek_wheel(self, e):
        if self._music_seek is not None or not self._music_tl:
            return
        frac, cur, dur = self.music_progress(bool(self._music and self._music[2]))
        if frac is None:
            return
        self.music_seek_to(frac * dur + (5 if e.delta > 0 else -5))

    def music_seek_to(self, sec):
        """Перемотати трек на sec секунд від початку (якщо плеєр це дозволяє)."""
        tl = self._music_tl
        if not tl or not tl[1] or tl[1] <= 0:
            return
        dur = tl[1]
        sec = max(0.0, min(max(0.0, dur - 1.0), float(sec)))
        self._music_tl = (sec, dur, time.time())       # смужка стрибає одразу
        self._music_gen = getattr(self, "_music_gen", 0) + 1   # стара відповідь уже неактуальна
        self._music_busy = False
        self._music_next = time.monotonic() + 1.2      # незабаром звіримося з плеєром
        self.music_redraw(force=True)
        with self._xchg_lock:
            self._seek_want = sec
            if self._seek_busy:
                return                                  # потік сам візьме найсвіжіше значення
            self._seek_busy = True

        def work():
            while True:
                with self._xchg_lock:
                    want, self._seek_want = self._seek_want, None
                    if want is None:
                        self._seek_busy = False
                        return
                try:
                    self.music_seek_do(want)
                except Exception:
                    self.log_error("media seek")
        threading.Thread(target=work, daemon=True).start()

    def music_seek_do(self, sec):
        """У фоновому потоці: попросити Windows змінити позицію відтворення."""
        if sys.platform != "win32":
            return
        Manager = winrt_manager()
        if Manager is None:
            self.ps_ask("S|%.3f" % sec)
            return
        import asyncio

        async def go():
            mgr = await Manager.request_async()
            ses = mgr.get_current_session()
            if ses is None:
                return
            start = 0.0
            try:
                start = ses.get_timeline_properties().start_time.total_seconds()
            except Exception:
                pass
            await ses.try_change_playback_position_async(int((start + sec) * 10_000_000))
        asyncio.run(go())

    def music_fetch(self):
        """Назва треку з Windows (без встановлень, через PowerShell). У фоновому потоці."""
        self._music_busy = True
        self._music_t0 = time.time()

        self._music_gen = gen = getattr(self, "_music_gen", 0) + 1

        def put(result):                  # запізнілий потік не перезапише свіжіші дані
            if gen == self._music_gen:
                self._xchg_post("_music_result", result)

        def work():
            try:
                Manager = winrt_manager()
                if Manager is None:
                    # бібліотек немає — беремо дані через PowerShell, що вже є у Windows
                    try:
                        res = self.ps_read()
                        self._music_err = ""
                        if res is None:              # Windows каже «нічого» — глянемо вікна
                            alt = media_from_windows()
                            put(("title", alt) if alt else ("ok", None))
                        else:
                            put(("ok", res))
                    except Exception as e_:
                        self._music_err = str(e_)[:120]
                        self.log_error("media bridge (PowerShell)")
                        alt = media_from_windows()   # запасний шлях — заголовки вікон
                        put(("title", alt) if alt else ("nolib", None))
                    return
                import asyncio

                async def thumb_bytes(ref):
                    try:
                        from winsdk.windows.storage.streams import (Buffer, DataReader,
                                                                    InputStreamOptions)
                    except ImportError:
                        from winrt.windows.storage.streams import (Buffer, DataReader,
                                                                   InputStreamOptions)
                    st = await ref.open_read_async()
                    n = int(st.size)
                    if not n or n > 8_000_000:
                        return None
                    buf = Buffer(n)
                    await st.read_async(buf, n, InputStreamOptions.READ_AHEAD)
                    try:
                        out = bytearray(buf.length)
                        DataReader.from_buffer(buf).read_bytes(out)
                        return bytes(out)
                    except Exception:
                        return bytes(memoryview(buf))

                async def read():
                    mgr = await Manager.request_async()
                    ses = mgr.get_current_session()
                    if ses is None:
                        return None
                    props = await ses.try_get_media_properties_async()
                    playing = int(ses.get_playback_info().playback_status) == 4
                    pos = dur = None
                    try:                                   # смужка прогресу (якщо плеєр дає)
                        tl = ses.get_timeline_properties()
                        dur = (tl.end_time - tl.start_time).total_seconds()
                        pos = (tl.position - tl.start_time).total_seconds()
                        if playing:
                            try:
                                upd = tl.last_updated_time
                                pos += max(0.0, (datetime.datetime.now(datetime.timezone.utc)
                                                 - upd).total_seconds())
                            except Exception:
                                pass
                    except Exception:
                        pos = dur = None
                    title_ = props.title or "Без назви"
                    artist_ = props.artist or ""
                    cover = "same"                         # обкладинку тягнемо лише для нового треку
                    if (title_, artist_) != self._cover_key:
                        cover = None
                        try:
                            if props.thumbnail is not None:
                                cover = await thumb_bytes(props.thumbnail)
                        except Exception:
                            cover = None
                    return (title_, artist_, playing, pos, dur, cover)

                res = asyncio.run(read())
                if res is None:
                    alt = media_from_windows()
                    put(("title", alt) if alt else ("ok", None))
                else:
                    put(("ok", res))
            except Exception as e_:
                self._music_err = str(e_)[:120]
                self.log_error("media (winsdk)")
                alt = media_from_windows()
                put(("title", alt) if alt else ("nolib", None))

        threading.Thread(target=work, daemon=True).start()

    def ps_kill(self):
        p, self._ps = self._ps, None
        if p is None:
            return
        try:
            p.kill()                # миттєво; ніяких wait/close у викликаючому потоці
        except Exception:
            pass

        def reap():                 # прибираємо за процесом у фоні (stdin.close міг би зависнути на записі)
            for step in (lambda: p.wait(timeout=3), p.stdin.close):
                try:
                    step()
                except Exception:
                    pass
        threading.Thread(target=reap, daemon=True).start()

    _xchg_lock = threading.Lock()

    def _xchg_post(self, name, value):
        """Фоновий потік кладе результат для головного потоку."""
        with self._xchg_lock:
            setattr(self, name, value)

    def _xchg_take(self, name):
        """Головний потік атомарно забирає результат (і не губить новіший, що встиг прийти)."""
        with self._xchg_lock:
            value = getattr(self, name, None)
            setattr(self, name, None)
            return value

    def ps_stop(self):
        """Закрити PowerShell, лише якщо його зараз ніхто не питає: простий не вбиваємо
        посеред відповіді і не конфліктуємо з ps_ask, що саме перезапускає міст."""
        if self._ps_lock.acquire(blocking=False):
            try:
                self.ps_kill()
            finally:
                self._ps_lock.release()

    def ps_idle_check(self):
        """Музику вимкнено понад 3 хв — закрити PowerShell (за потреби стартує знову)."""
        if self._ps is None or self.music_on.get():
            self._ps_idle_since = None
            return
        now = time.monotonic()
        since = getattr(self, "_ps_idle_since", None)
        if since is None:
            self._ps_idle_since = now
        elif now - since > 180:
            self._ps_idle_since = None
            threading.Thread(target=self.ps_stop, daemon=True).start()

    def ps_start(self):
        import subprocess
        import base64
        enc = base64.b64encode(PS_MEDIA_SCRIPT.encode("utf-16-le")).decode()
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        try:
            log = os.path.join(data_dir(), "media_bridge.log")
            if os.path.exists(log) and os.path.getsize(log) > 100_000:
                os.remove(log)
            errf = open(log, "ab")
        except Exception:
            errf = subprocess.DEVNULL
        run = ["-EncodedCommand", enc]
        try:                                              # скрипт файлом: антивіруси рідше чіпляються
            script = os.path.join(data_dir(), "media_bridge.ps1")
            with open(script, "w", encoding="utf-8-sig") as sf:
                sf.write(PS_MEDIA_SCRIPT)
            run = ["-File", script]
        except Exception:
            pass
        try:
            proc = subprocess.Popen(
                ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass"] + run,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errf,
                creationflags=0x08000000, startupinfo=si, encoding="utf-8", errors="replace",
                bufsize=1)
        finally:
            if errf is not subprocess.DEVNULL:            # дочірній процес має власну копію
                try:
                    errf.close()                          # закриваємо і при збої Popen
                except Exception:
                    pass
        q = queue.Queue()
        self._ps_q = q                                    # черга — раніше за процес
        self._ps = proc                                   # одразу — щоб quit міг його вбити

        def reader():
            try:
                for line in proc.stdout:
                    q.put(line)
            except Exception:
                pass
            try:
                proc.stdout.close()
            except Exception:
                pass
            q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        try:
            line = q.get(timeout=25)
        except queue.Empty:
            line = None
        if line is None or line.strip() != "READY":
            msg = "PowerShell не відповів"
            if line and line.strip().startswith("ERR|"):
                msg = line.strip()[4:]
            self.ps_kill()
            raise RuntimeError(msg)

    def ps_ask(self, cmd, timeout=15):
        with self._ps_lock:
            p = self._ps
            if p is None or p.poll() is not None:
                self.ps_kill()
                self.ps_start()
                p = self._ps
            watchdog = threading.Timer(timeout, p.kill)   # завислий запис теж переривається
            watchdog.daemon = True
            watchdog.start()
            try:
                p.stdin.write(cmd + "\n")
                p.stdin.flush()
                line = self._ps_q.get(timeout=timeout)
            except (queue.Empty, OSError, ValueError):
                self.ps_kill()
                raise RuntimeError("PowerShell завис")
            finally:
                watchdog.cancel()
            if line is None:
                self.ps_kill()
                raise RuntimeError("PowerShell закрився")
            line = line.strip()
            if line.startswith("ERR|"):
                raise RuntimeError(line[4:])
            return line

    def ps_read(self):
        """Те саме, що winsdk, але через вбудований PowerShell: (назва, виконавець, грає, поз, тривалість, обкладинка)."""
        import base64
        raw = self.ps_ask("I")
        info = json.loads(base64.b64decode(raw).decode("utf-8"))
        if info.get("none"):
            return None
        title_ = info.get("title") or "Без назви"
        artist_ = info.get("artist") or ""
        cover = "same"
        if (title_, artist_) != self._cover_key:
            want = int(self._cover_want or 96)
            try:
                b64 = self.ps_ask(f"C|{want}")
                cover = base64.b64decode(b64) if b64 else None
            except Exception:
                cover = None                             # → шукаємо обкладинку в інтернеті
            self._cover_ps_size = want
        pos, dur = info.get("pos"), info.get("dur")
        return (title_, artist_, bool(info.get("playing")),
                float(pos) if pos is not None else None,
                float(dur) if dur is not None else None, cover)

    def ps_resize(self, raw, size):
        """Обрізати/зменшити картинку (JPEG/BMP/PNG → PNG) у вже запущеному PowerShell —
        без нового процесу на кожну обкладинку."""
        import base64
        if len(raw) > 6_000_000:
            return None
        out = self.ps_ask("R|%d|%s" % (int(size or 0), base64.b64encode(raw).decode("ascii")))
        return base64.b64decode(out) if out else None

    def cover_png(self, raw, size):
        """PNG потрібного розміру: Pillow не потрібен. Спершу міст, потім (запасний) окремий процес."""
        if raw[:8] == b"\x89PNG\r\n\x1a\n" and not size:
            return raw
        try:
            out = self.ps_resize(raw, size)
            if out:
                return out
        except Exception:
            self.log_error("cover resize (bridge)")
        return image_to_png(raw, size)

    def cover_prepare(self, key, raw):
        """Картинку з Windows показуємо одразу (Pillow або PNG), інакше конвертуємо у фоні."""
        if has_pillow() or raw[:4] == b"\x89PNG":
            self._cover_raw = raw
            self._music_sig = None
            return

        def work():
            png = self.cover_png(raw, int(self._cover_want or 96))
            self._xchg_post("_cover_net", (key, png))
        threading.Thread(target=work, daemon=True).start()

    def cover_lookup(self, key):
        """Шукаємо обкладинку в інтернеті (один раз на трек)."""
        if key in self._cover_tried or not key[0] or key[0] in ("Без назви", "Музика"):
            return
        self._cover_tried.add(key)
        if len(self._cover_tried) > 300:
            self._cover_tried = {key}

        def work():
            try:
                raw = fetch_cover_online(*key)
                if raw and not has_pillow():
                    raw = self.cover_png(raw, int(self._cover_want or 96))
                self._xchg_post("_cover_net", (key, raw))
            except Exception:
                self._xchg_post("_cover_net", (key, None))
        threading.Thread(target=work, daemon=True).start()

    def music_update(self):
        """Щосекунди: забрати результат потоку, раз на 3 с — запитати новий."""
        net = self._xchg_take("_cover_net")
        if net is not None:                              # готова обкладинка з фону
            key, raw = net
            cur = self._music
            if raw and cur and (cur[0], cur[1]) == key:
                self._cover_raw = raw
                self._cover_key = key
                self._cover_sig = None
                self._music_sig = None
        res = self._xchg_take("_music_result")
        if res is not None:
            kind, data = res
            self._music_busy = False
            if kind == "nolib":
                self._music = ("Музика", "Назва треку недоступна", False)
                self._music_tl = None
                why = getattr(self, "_music_err", "")
                self.music_note.set("Кнопки працюють, але назву треку отримати не вдалося"
                                    + (f": {why}" if why else "") + ". Деталі — у "
                                    "%APPDATA%\\Nimbo\\error.log. Допоможе: pip install winsdk")
                self._music_next = time.monotonic() + 10
            else:
                if data:
                    key = (data[0], data[1])
                    cover = data[5] if len(data) > 5 else "same"
                    if cover is None and key == self._cover_key:
                        cover = "same"                   # обкладинку вже знайшли іншим шляхом
                    if cover != "same":
                        if cover:
                            self._cover_raw = None
                            self._cover_key = key
                            self.cover_prepare(key, cover)   # → PNG, якщо немає Pillow
                        else:                            # Windows не дала картинку — шукаємо в мережі
                            self._cover_raw = None       # картинка старого треку
                            self.cover_lookup(key)
                    playing = data[2]
                    if playing is None:                  # із заголовка вікна стан невідомий
                        prev = self._music
                        playing = prev[2] if prev and prev[0] == data[0] else True
                    self._music = (data[0], data[1], bool(playing))
                    pos, dur = data[3], data[4]
                    self._music_tl = (pos, dur, time.time()) if dur and dur > 0 else None
                else:
                    self._music = ("Нічого не грає", "Увімкніть Spotify чи музику в браузері",
                                   False)
                    self._music_tl = None
                    self._cover_raw, self._cover_key = None, None
                if kind == "title":
                    why = getattr(self, "_music_err", "")
                    self.music_note.set("Назву взято із заголовка вікна плеєра (без "
                                        "смужки; обкладинку шукаю в інтернеті)" + (f". WinRT: {why}" if why else "") + ".")
                else:
                    self.music_note.set("")
                if (self._ps is not None and self._cover_raw and self._cover_ps_size
                        and self._cover_ps_size != self._cover_want):
                    self._cover_key = None               # розмір змінився — обкладинку заново
                self._music_next = time.monotonic() + (3 if data else 8)
            self.music_redraw()
        if (self._music_busy and res is None
                and time.time() - getattr(self, "_music_t0", 0) > 45):
            self._music_busy = False                 # потік завис — наступне опитування дозволене
        if (self.music_on.get() and not self._music_busy
                and time.monotonic() >= self._music_next and sys.platform == "win32"):
            self.music_fetch()
        self.music_redraw()
        self.music_visibility()
        self.ps_idle_check()

    def music_progress(self, playing):
        """(частка 0..1, секунд зараз, тривалість) або (None, None, None)."""
        if not self._music_tl:
            return None, None, None
        pos, dur, stamp = self._music_tl
        if not dur or dur <= 0 or pos is None:
            return None, None, None
        seek = getattr(self, "_music_seek", None)
        if seek is not None:                             # смужку саме тягнуть
            return seek, int(seek * dur), int(dur)
        cur = max(0.0, min(dur, pos + (time.time() - stamp if playing else 0)))
        return cur / dur, int(cur), int(dur)

    def circle_mask_tk(self, img, bg):
        """Кругла маска для PhotoImage без Pillow: поза колом — колір фону, край згладжено.
        Геометрію кола рахуємо один раз на розмір (кеш), а в Tk шлемо лише потрібні put/get."""
        n = min(img.width(), img.height())
        h = bg.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        bgc = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        bg = "#%02x%02x%02x" % bgc
        put, get = img.put, img.get
        for y, (left, right, edge) in enumerate(_circle_spans(n)):
            if left is None:                                   # увесь рядок поза колом
                put(bg, to=(0, y, n, y + 1))
                continue
            if left > 0:
                put(bg, to=(0, y, left, y + 1))
            if right < n:
                put(bg, to=(right, y, n, y + 1))
            for x, a in edge:
                if 0 <= x < n and a < 1.0:
                    try:
                        c = get(x, y)
                        if isinstance(c, str):
                            c = [int(v) for v in c.split()]
                        put("#%02x%02x%02x" % tuple(int(c[k] * a + bgc[k] * (1 - a))
                                                    for k in range(3)), to=(x, y))
                    except Exception:
                        pass

    def cover_image(self, cs, bg):
        """Кругла обкладинка треку як PhotoImage (з Pillow або без нього) або None."""
        raw = self._cover_raw
        if not raw:
            return None
        sig = (cs, bg, len(raw), hash(raw))
        if sig == self._cover_sig:
            return self._cover_img
        self._cover_sig, img = sig, None
        try:
            import io
            from PIL import Image, ImageDraw, ImageTk
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            w, h = im.size
            s = min(w, h)
            im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
            im = im.resize((cs, cs), Image.LANCZOS)
            big = cs * 4                                     # згладжене коло
            mask = Image.new("L", (big, big), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
            mask = mask.resize((cs, cs), Image.LANCZOS)
            out = Image.new("RGB", (cs, cs), bg)
            out.paste(im, (0, 0), mask)
            img = ImageTk.PhotoImage(out, master=self.music_cv)
        except ImportError:
            try:                                             # без Pillow Tk читає лише PNG
                import base64
                img = tk.PhotoImage(master=self.music_cv, data=base64.b64encode(raw))
                f = max(1, min(img.width(), img.height()) // cs)
                if f > 1:
                    img = img.subsample(f)
                self.circle_mask_tk(img, bg)
            except Exception:
                img = None
        except Exception:
            img = None
        self._cover_img = img
        return img

    def music_redraw(self, force=False):
        import tkinter.font as tkfont
        win, cv = self.music_win, self.music_cv
        if win is None:
            return
        if not self.music_on.get():
            if win.winfo_ismapped():
                win.withdraw()
            self._music_sig = None
            self._music_rect = None
            return
        title, artist, playing = self._music or ("Музика", "Шукаю плеєр…", False)
        frac, t_cur, t_len = self.music_progress(playing)
        card = self.music_style.get() == "card"
        sig = (title, artist, playing, t_cur, t_len, self._music_seek, card,
               self.clock_color.get(),
               self.widget_bg.get(),
               id(self._cover_raw), self.clock_font.get(), self.clock_font_custom.get(),
               self._clock_rect, self._forecast_rect, self.music_size.get(),
               self.clock_pos.get(), self.music_pinned.get())
        if sig == self._music_sig and not force:
            return
        self._music_sig = sig
        k = CLOCK_SIZES.get(self.music_size.get(), 1.0) * getattr(self, "_dpi", 1.0)

        def px(v):
            return max(1, int(round(v * k)))

        fg = CLOCK_COLORS.get(self.clock_color.get(), "#f3f5ff")
        dim = mix_hex(fg, "#9a8cc8", 0.45)
        sh = None if card else CLOCK_SHADOW
        ol = WIDGET_OUTLINE if (not card and self.widget_bg.get() != "shadow") else None
        if not card and self.widget_bg.get() == "card":
            card = True                                  # «Картка» для всіх віджетів
            sh, ol = None, None
        pad = px(16) if card else px(4)
        W, H = (px(400) if card else px(420) + 2 * pad), px(116) + 2 * pad
        cv.delete("all")
        cv.config(width=W, height=H)
        acc = widget_accent(fg)
        c_top = mix_hex(FC_CARD_BG, acc, 0.16)
        cover_bg = mix_hex(c_top, mix_hex(FC_CARD_BG, "#05030f", 0.35), 0.5) if card else KEY
        if card:
            draw_glass_card(cv, 1, 1, W - 1, H - 1, px(22), c_top,
                            mix_hex(FC_CARD_BG, "#05030f", 0.35), mix_hex(c_top, fg, 0.2))
        ox, oy = pad, pad

        # обкладинка: кругла, як платівка; без картинки — фіолетовий диск з нотою
        cs = px(96)
        c0x, c0y = ox, oy + px(4)
        self._cover_want = cs
        cover = self.cover_image(cs, cover_bg)
        ccx, ccy, cr = c0x + cs / 2, c0y + cs / 2, cs / 2
        ring = mix_hex(acc, FC_CARD_BG, 0.25)
        if sh:
            cv.create_oval(c0x + px(3), c0y + px(4), c0x + cs + px(3), c0y + cs + px(4),
                           fill=sh, width=0)
        if cover:
            cv.create_image(c0x, c0y, image=cover, anchor="nw")
        else:
            steps = 14
            for i in range(steps):
                t_ = i / (steps - 1)
                rr, sft = cr * (1 - t_ * 0.92), -cr * 0.22 * t_
                cv.create_oval(ccx + sft - rr, ccy + sft - rr, ccx + sft + rr, ccy + sft + rr,
                               width=0, fill=mix_hex("#33176c", "#c08bff", t_))
            cv.create_oval(ccx - cr * 0.64, ccy - cr * 0.64, ccx + cr * 0.64, ccy + cr * 0.64,
                           outline=mix_hex("#f3ecff", "#7a4bd0", 0.55), width=1)
            cv.create_text(ccx, ccy, text="♫", fill="#f6f0ff",
                           font=("Segoe UI Symbol", -px(34)))
        cv.create_oval(c0x, c0y, c0x + cs, c0y + cs, width=1, outline=ring)

        tx = c0x + cs + px(20)
        tr = W - pad - px(6)
        tw = tr - tx

        def fit(t, font):
            f = tkfont.Font(root=cv, font=font)
            if f.measure(t) <= tw:
                return t
            while t and f.measure(t + "…") > tw:
                t = t[:-1]
            return t.rstrip() + "…"

        small = self.clock_fonts("en")[1]
        f_t, f_a = (small, -px(17)), (small if small != "Segoe UI Semibold" else "Segoe UI",
                                       -px(13))
        title, artist = fit(title, f_t), fit(artist, f_a)
        for text_, font, col, yy in ((title, f_t, fg, oy + px(20)), (artist, f_a, dim, oy + px(44))):
            text_ol(cv, tx, yy, text_, font, col, ol, sh, anchor="w")

        # смужка прогресу
        ly = oy + px(66)
        lw = max(3, px(4))
        seek_tag = ("m_seek",) if frac is not None else ()
        self._music_bar = (tx, tr) if frac is not None else None
        if card and frac is not None:                    # невидима широка зона для мишки
            cv.create_rectangle(tx - px(4), ly - px(9), tr + px(4), ly + px(9),
                                fill=FC_CARD_BG, width=0, tags=seek_tag)
        if sh:
            cv.create_line(tx + 1, ly + 2, tr + 1, ly + 2, fill=sh, width=lw, capstyle="round",
                           tags=seek_tag)
        if ol:
            cv.create_line(tx - 1, ly, tr + 1, ly, fill=ol, width=lw + 4, capstyle="round",
                           tags=seek_tag)
        cv.create_line(tx, ly, tr, ly, fill=mix_hex(fg, "#4a3f6e", 0.6), width=lw,
                       capstyle="round", tags=seek_tag)
        if frac is not None:
            xm = tx + tw * frac
            if xm > tx + 1:
                cv.create_line(tx, ly, xm, ly, fill=fg, width=lw, capstyle="round",
                               tags=seek_tag)
            r = px(8) if self._music_seek is not None else px(6)
            cv.create_oval(xm - r, ly - r, xm + r, ly + r, fill=fg,
                           outline=ol or mix_hex(fg, "#4a3f6e", 0.6), width=1, tags=seek_tag)
            f_s = ("Segoe UI", -px(10))
            text_ol(cv, tx, ly + px(12), f"{t_cur // 60}:{t_cur % 60:02d}", f_s, dim, ol,
                    anchor="w")
            text_ol(cv, tr, ly + px(12), f"{t_len // 60}:{t_len % 60:02d}", f_s, dim, ol,
                    anchor="e")

        # кнопки: суцільні фігури — і красиво, і легко влучити
        def shapes(kind, x, y, s):
            if kind == "prev":
                return [[x + s, y - s, x + s, y + s, x, y], [x, y - s, x, y + s, x - s, y]]
            if kind == "next":
                return [[x - s, y - s, x - s, y + s, x, y], [x, y - s, x, y + s, x + s, y]]
            if kind == "pause":
                return [[x - s * .8, y - s * 1.1, x - s * .25, y - s * 1.1,
                         x - s * .25, y + s * 1.1, x - s * .8, y + s * 1.1],
                        [x + s * .25, y - s * 1.1, x + s * .8, y - s * 1.1,
                         x + s * .8, y + s * 1.1, x + s * .25, y + s * 1.1]]
            return [[x - s * .7, y - s * 1.15, x - s * .7, y + s * 1.15, x + s * 1.15, y]]

        by = oy + px(98)
        mid = tx + tw / 2
        for x, kind, tag, s in ((mid - px(56), "prev", "m_prev", px(8)),
                                (mid, "pause" if playing else "play", "m_play", px(11)),
                                (mid + px(56), "next", "m_next", px(8))):
            for poly in shapes(kind, x, by, s):
                if sh:
                    cv.create_polygon(*[c + 2 for c in poly], fill=sh, width=0, tags=(tag,))
                cv.create_polygon(*poly, fill=fg, width=2 if ol else 0, outline=ol or "",
                                  tags=(tag,))
        self._music_k = k
        x, y = self.widget_pos("music", W, H, self.music_default_pos(W, H, k))
        self.draw_pin_chip("music", cv, W, k, self.music_pinned.get())
        cv.config(cursor="" if self.music_pinned.get() else "fleur")
        win.geometry(f"{W}x{H}+{x}+{y}")
        self._music_rect = (x, y, x + W, y + H)

    def music_visibility(self):
        win = self.music_win
        if win is None or self._music_rect is None:
            return
        show = not self.widget_blocked(self._music_rect, "music" in self._wlive)
        if show and not win.winfo_ismapped():
            win.deiconify()
            self.widget_layer(win)
            if self.music_hwnd is None:
                win.update_idletasks()
                self.music_hwnd = self.apply_exstyle(win, False)   # кнопки клікаються
        elif not show and win.winfo_ismapped():
            win.withdraw()

    def forecast_refresh(self, manual=False):
        if self._fc_busy:
            return
        if not self.forecast_on.get() and not manual:
            self.forecast_text.set("Вимкнено")
            return
        cities = self.forecast_cities()
        if not cities:
            self.forecast_text.set("Вкажіть місто")
            return
        city = cities[self._fc_idx % len(cities)]
        self._fc_city = city
        self._fc_busy = True
        self.forecast_text.set("Оновлюю прогноз…")

        def work():
            try:
                self._fc_result = (fetch_forecast(city), "")
            except LookupError:
                self._fc_result = (None, f"Місто «{city}» не знайдено")
            except Exception:
                self._fc_result = (None, "Немає зв'язку з сервером погоди")

        threading.Thread(target=work, daemon=True).start()
        self.root.after(300, self.forecast_poll)

    def forecast_cities(self):
        """Міста через кому чи крапку з комою: «Київ, Львів, Одеса»."""
        return [c.strip() for c in re.split(r"[;,]", self.forecast_city.get()) if c.strip()]

    def forecast_next_city(self):
        """Наступне місто зі списку (подвійний клік по картці чи кнопка в налаштуваннях)."""
        cities = self.forecast_cities()
        if len(cities) < 2:
            return
        self._fc_idx = (self._fc_idx + 1) % len(cities)
        city = cities[self._fc_idx]
        hit = self._fc_cache.get(city.lower())
        if hit and time.monotonic() - hit[1] < 20 * 60:
            self._fc = hit[0]
            self._fc_city = city
            self.apply_weather_sync()
            self.forecast_redraw(force=True)
            self.clock_redraw(force=True)
        else:
            self._fc_busy = False
            self.forecast_refresh(manual=True)

    def forecast_check_alerts(self, data):
        """Сповіщення з трея про дощ, сніг, грозу чи ожеледицю — по одному разу на подію."""
        if not self.forecast_on.get() or self.tray is None:
            return
        try:
            for key, text in forecast_alerts(data, "uk"):
                tag = (data.get("place"), key, datetime.date.today(), datetime.datetime.now().hour // 3)
                if tag in self._fc_alerted:
                    continue
                self._fc_alerted.add(tag)
                if len(self._fc_alerted) > 60:
                    self._fc_alerted.clear()
                self.tray.notify("Nimbo · " + str(data.get("place", "")), text)
        except Exception:
            pass

    def apply_weather_sync(self):
        """«Ефекти за погодою»: зараз іде сніг — падає сніг, дощ чи гроза — дощ (і блискавки)."""
        fc = self._fc
        on = bool(self.weather_sync.get()) and bool(fc)
        self._storm = bool(on and int(fc.get("code") or 0) >= 95)
        cur = self.theme.get()
        want = None
        if on:
            code = int(fc.get("code") or 0)
            if code in SNOW_CODES:
                want = "snow"
            elif code in RAIN_CODES or code >= 95:
                want = "rain"
        if want is not None:
            if self._wx_base_theme is None:
                self._wx_base_theme = cur
            if cur != want:
                self.theme.set(want)
                self.on_theme()
        elif self._wx_base_theme is not None:            # погода заспокоїлась / режим вимкнено
            base, self._wx_base_theme = self._wx_base_theme, None
            if cur != base and base in THEME:
                self.theme.set(base)
                self.on_theme()

    def forecast_poll(self):
        if self._fc_result is None:
            self.root.after(300, self.forecast_poll)
            return
        data, err = self._fc_result
        self._fc_result = None
        self._fc_busy = False
        if data:
            self._fc = data
            self._fc_cache[self._fc_city.lower()] = (data, time.monotonic())
            self._fc_next = time.monotonic() + 20 * 60
            self.forecast_check_alerts(data)
            self.apply_weather_sync()
            icon, desc = wmo_info(data["code"])
            self.forecast_text.set(f"{data['place']}: {fmt_temp(data['temp'])}, {desc}, "
                                   f"вітер {data['wind']:.0f} м/с. Оновлено о "
                                   f"{datetime.datetime.now():%H:%M}")
        else:
            self._fc_next = time.monotonic() + 5 * 60
            self.forecast_text.set(err + ". Спробую ще раз за 5 хвилин")
        self.clock_redraw(force=True)
        self.forecast_redraw(force=True)

    def page_features(self, f):
        """Усі функції програми з кнопками переходу до налаштувань."""
        for group, items in FEATURES:
            g = self.ui_group(f, group)
            for title, sub, page in items:
                r = self.ui_row(g, title, sub)
                if page:
                    self.ui_button(r, "Перейти",
                                   lambda p=page: self.show_page(p)).pack()

    def page_whatsnew(self, f):
        C = self.C
        tk.Label(f, text=f"Збірка {BUILD}", bg=C["bg"], fg=C["muted"],
                 font=self.ui_font(9), anchor="w").pack(fill="x", padx=24, pady=(14, 0))
        for group, items in WHATS_NEW:
            g = self.ui_group(f, group)
            for title, sub in items:
                self.ui_row(g, title, sub)
        b = self.ui_block(self.ui_group(f))
        self.ui_button(b, "Усі функції", lambda: self.show_page("features"),
                       accent=True).pack(side="left")

    def panel_theme_key(self):
        if self.panel_purple.get():
            return "purple"
        return "dark" if self.panel_dark.get() else "light"

    _avatar_auto_prev = None     # None — аватарку не міняла тема; інакше — що було до автозміни

    def set_panel_theme(self, key):
        """Теми: dark / light / purple. Правила аватарки (передбачувані):
        • перехід на purple робить аватарку фіолетовою і запам'ятовує попередню;
        • вихід із purple повертає попередню, ЯКЩО її не чіпали вручну;
        • ручний вибір аватарки завжди головніший за тему."""
        if key is True or key is False:                # старий формат
            key = "dark" if key else "light"
        if key not in ("dark", "light", "purple"):
            key = "dark"
        old = self.panel_theme_key()
        if key == old:
            return
        self.panel_purple.set(key == "purple")
        self.panel_dark.set(key != "light")           # purple — теж темна (рамка вікна)
        if key == "purple" and old != "purple":
            if not self.avatar_purple.get():
                self._avatar_auto_prev = False
                self.set_avatar(True, rebuild=False, manual=False)
        elif old == "purple" and key != "purple":
            if self._avatar_auto_prev is not None:
                prev, self._avatar_auto_prev = self._avatar_auto_prev, None
                self.set_avatar(prev, rebuild=False, manual=False)
        self.schedule_panel_rebuild()

    def ui_text(self, key, fallback):
        return UI_TRANSLATIONS.get(self.ui_language.get(), {}).get(key, fallback)

    def page_title_text(self, key, fallback):
        translations = {
            "en": {"weather": "Weather", "snow": "Snow", "christmas": "Christmas",
                   "background": "Wallpaper", "widgets": "Widgets", "settings": "Settings",
                   "features": "All features", "whatsnew": "What’s new"},
            "pl": {"weather": "Pogoda", "snow": "Śnieg", "christmas": "Boże Narodzenie",
                   "background": "Tapeta", "widgets": "Widżety", "settings": "Ustawienia",
                   "features": "Wszystkie funkcje", "whatsnew": "Co nowego"},
        }
        return translations.get(self.ui_language.get(), {}).get(key, fallback)

    def set_ui_language(self, language):
        if language not in ("uk", "en", "pl") or language == self.ui_language.get():
            return
        self.ui_language.set(language)
        self.schedule_panel_rebuild()

    def set_avatar(self, purple, rebuild=True, manual=True):
        purple = bool(purple)
        if manual:
            self._avatar_auto_prev = None             # користувач вирішив сам
        self.avatar_purple.set(purple)
        ICON_STYLE["purple"] = purple
        self.logo_img = icon_photo(self.ui_px(44))
        self.app_icons = [icon_photo(64), icon_photo(32)]
        self._cover_icon = None
        try:
            self.root.iconphoto(True, *self.app_icons)
        except tk.TclError:
            pass
        if rebuild:
            self.schedule_panel_rebuild()

    # --- значок біля годинника ---
    def poll_tray(self):
        if self.tray:
            self.tray.paused = not self.running
            while True:
                try:
                    ev = self.tray.events.get_nowait()
                except queue.Empty:
                    break
                if ev == "open":
                    self.show_panel()
                elif ev == "pause":
                    self.toggle_pause()
                elif ev == "quit":
                    self.quit()
                    return
        self.root.after(250, self.poll_tray)

    def show_panel(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(200, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def trim_mem(self):
        """Звільняє пам'ять до MEM_TARGET_MB: збір сміття, скидання кешів і робочого набору."""
        try:
            if self.running:
                mb = process_mem_mb()
            else:
                mb = trim_memory()
            if not self.running and mb is not None and mb > MEM_TARGET_MB:
                self.shrink_caches()
                mb = trim_memory()
            if mb is not None and hasattr(self, "mem_text"):
                self.mem_text.set(f"ОЗП: {mb:.0f} МБ")
        except Exception:
            pass

    def shrink_caches(self):
        """Понад ціль відпускаємо те, що швидко перемалювати: пейзаж шапки, банери, службові кеші."""
        self._hero_base = None
        _circle_spans.cache_clear()
        cache = self.__dict__.get("_banners")
        if cache:
            cache.clear()
            try:
                self.show_banner(self.page)
            except (tk.TclError, AttributeError):
                pass

    def close_panel(self):
        """Хрестик ховає панель — сніг і гра працюють далі."""
        if not self.tray:
            self.quit()
            return
        self.root.withdraw()
        self.root.after(600, self.trim_mem)          # панель сховано — час звільнити пам'ять
        if not self._tray_hint:
            self._tray_hint = True
            self.tray.notify("Nimbo працює далі",
                             "Панель тут, у значку біля годинника. "
                             "Права кнопка — пауза або вихід.")

    # --- пам'ять вибору ---
    def saved_vars(self):
        return {"theme": self.theme, "count": self.count, "wind": self.wind,
                "tool": self.tool, "over_apps": self.over_apps, "lights": self.lights,
                "light_style": self.light_style, "aurora": self.aurora,
                "name_text": self.name_text, "name_pos": self.name_pos,
                "name_on": self.name_on, "name_size": self.name_size,
                "name_color": self.name_color, "name_fx": self.name_fx,
                "name_cyr": self.name_cyr, "name_auto": self.name_auto,
                "fx_stars": self.fx_stars, "fx_santa": self.fx_santa, "fx_fire": self.fx_fire,
                "quiet_on": self.quiet_on, "eco_on": self.eco_on,
                "hotkeys_on": self.hotkeys_on, "chime_on": self.chime_on,
                "ui_language": self.ui_language,
                "panel_dark": self.panel_dark, "panel_purple": self.panel_purple,
                "avatar_purple": self.avatar_purple, "elves": self.elves_on,
                "wall_scene": self.wall_scene, "wall_on": self.wall_on,
                "piling": self.piling, "snow_tint": self.snow_tint,
                "speed": self.speed, "flake_size": self.flake_size,
                "pile_rate": self.pile_rate, "pile_depth": self.pile_depth,
                "plow_on": self.plow_on, "fox_on": self.fox_on, "sm_hat": self.sm_hat, "sm_scarf": self.sm_scarf,
                "sm_extra": self.sm_extra, "countdown_on": self.countdown_on,
                "countdown_palette": self.countdown_palette,
                "countdown_pinned": self.countdown_pinned,
                "countdown_x": self.countdown_x, "countdown_y": self.countdown_y,
                "custom_holiday_name": self.custom_holiday_name,
                "custom_holiday_at": self.custom_holiday_at,
                "clock_on": self.clock_on, "clock_lang": self.clock_lang,
                "clock_pos": self.clock_pos, "clock_size": self.clock_size,
                "forecast_on": self.forecast_on, "forecast_city": self.forecast_city,
                "weather_sync": self.weather_sync,
                "music_on": self.music_on, "clock_style": self.clock_style,
                "clock_font": self.clock_font, "clock_font_custom": self.clock_font_custom,
                "widget_bg": self.widget_bg,
                "clock_color": self.clock_color, "music_style": self.music_style,
                "clock_pinned": self.clock_pinned, "clock_x": self.clock_x,
                "clock_y": self.clock_y, "music_pinned": self.music_pinned,
                "music_x": self.music_x, "music_y": self.music_y,
                "music_size": self.music_size, "forecast_size": self.forecast_size,
                "forecast_pinned": self.forecast_pinned, "forecast_x": self.forecast_x,
                "forecast_y": self.forecast_y, "countdown_size": self.countdown_size}

    def load_choices(self):
        data = load_settings()
        for name, var in self.saved_vars().items():
            if name not in data:
                continue
            try:
                val = data[name]
                if isinstance(var, tk.BooleanVar):
                    val = bool(val)
                elif isinstance(var, tk.IntVar):
                    val = int(val)
                elif isinstance(var, tk.DoubleVar):
                    val = float(val)
                else:
                    val = str(val)
                var.set(val)
            except (TypeError, ValueError):
                pass
        if self.theme.get() not in THEME:
            self.theme.set("snow")
        if self.light_style.get() not in LIGHT_STYLES:
            self.light_style.set("classic")
        if self.ui_language.get() not in ("uk", "en", "pl"):
            self.ui_language.set("uk")
        if self.name_pos.get() not in ("left", "center", "right"):
            self.name_pos.set("right")
        if self.name_size.get() not in CLOCK_SIZES:
            self.name_size.set("m")
        if self.name_color.get() not in NAME_COLORS and self.name_color.get() not in ("style", "rainbow"):
            self.name_color.set("style")
        if self.name_fx.get() not in NAME_FX_MODES:
            self.name_fx.set("glow")
        if self.fx_fire.get() not in ("off", "ny", "on"):
            self.fx_fire.set("off")
        if self.wall_scene.get() not in WALLPAPERS:
            self.wall_scene.set("night")
        self.tool.set("roll")          # подарунок — лише на один клік
        if self.snow_tint.get() not in SNOW_TINTS:
            self.snow_tint.set("white")
        if self.sm_hat.get() not in HATS:
            self.sm_hat.set("top")
        if self.sm_scarf.get() not in SCARVES and self.sm_scarf.get() != "none":
            self.sm_scarf.set("red")
        if self.sm_extra.get() not in EXTRAS:
            self.sm_extra.set("none")
        if self.countdown_palette.get() not in COUNTDOWN_PALETTES:
            self.countdown_palette.set("winter")
        for v in (self.clock_size, self.music_size, self.forecast_size, self.countdown_size):
            if v.get() not in CLOCK_SIZES:
                v.set("m")
        saved_at = load_event_datetime(self.custom_holiday_at.get())
        if saved_at is not None:                     # старі записи — до формату РРРР-ММ-ДД ГГ:ХХ
            self.custom_holiday_at.set(saved_at.strftime(CUSTOM_AT_FORMAT))
        _, colors, pile, edge = SNOW_TINTS[self.snow_tint.get()]
        THEME["snow"].update(colors=colors, pile=pile, edge=edge)
        on = self.piling.get()
        self.no_pile.set(not on)
        self.on_windows.set(on)
        self.on_taskbar.set(on)
        self.no_weather = bool(data.get("no_weather", False))
        self.seen_build = str(data.get("seen_build", ""))
        self._aurora_card = bool(data.get("aurora_card", False))
        old = data.get("old_wall")
        if isinstance(old, list) and len(old) == 3:
            self.old_wall = tuple(old)

    def schedule_save(self):
        if self._save_after:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(800, self.save_choices)

    def save_choices(self):
        self._save_after = None
        data = {name: var.get() for name, var in self.saved_vars().items()}
        data["no_weather"] = self.no_weather
        data["seen_build"] = getattr(self, "seen_build", "")
        data["aurora_card"] = self._aurora_card
        data["old_wall"] = list(self.old_wall) if self.old_wall else None
        save_settings(data)

    def toggle_autostart(self):
        want = self.autostart.get()
        if not set_autostart(want):
            self.autostart.set(get_autostart())
            self.say("Не вдалося змінити автозапуск (працює лише у Windows).")

    # --- стан унизу бокового меню ---
    def update_state_text(self):
        if not self.running:
            self.state_text.set("На паузі")
        elif self.no_weather:
            self.state_text.set("Без погоди")
        else:
            self.state_text.set(STATE_WORDS.get(self.theme.get(), ""))
        self.refresh_quick()

    def quick_weather_toggle(self):
        """Одна кнопка: вимкнути всю погоду або повернути останню обрану."""
        self.pick_card(self.theme.get() if self.no_weather else "none")

    def refresh_quick(self):
        try:
            if getattr(self, "quick_pause", None) is not None:
                self.quick_pause.config(text="Продовжити" if not self.running else "Пауза")
            if getattr(self, "quick_weather", None) is not None:
                self.quick_weather.config(text="Увімкнути погоду" if self.no_weather
                                          else "Без погоди")
        except tk.TclError:
            pass

    def refresh_pause_ui(self):
        self.update_state_text()
        if getattr(self, "break_link", None) is not None:
            self.break_link.config(text="Продовжити" if not self.running
                                   else "Перерва на годину")
        if getattr(self, "pause_btn", None) is not None:
            self.pause_btn.config(text="Продовжити" if not self.running else "Пауза")

    def take_break(self):
        if self._break_after:
            self.root.after_cancel(self._break_after)
            self._break_after = None
        if self.running:
            self.toggle_pause()
            self._break_after = self.root.after(3600 * 1000, self.end_break)
        else:
            self.toggle_pause()

    def end_break(self):
        self._break_after = None
        if not self.running:
            self.toggle_pause()

    def say(self, text):
        self.status.set(text)
        if self._status_after:
            self.root.after_cancel(self._status_after)
        self._status_after = self.root.after(5000, lambda: self.status.set(""))

    def on_theme(self):
        self.rebuild()
        if self.game.get() and not self.piles():
            self.say("Зараз сніг не накопичується — для гри оберіть тему зі снігом і вимкніть «Не накопичувати сніг».")

    def toggle_no_pile(self):
        if self.no_pile.get():
            self.clear_heap()
        else:
            self.draw_heap()

    def toggle_over(self):
        if self.over_apps.get():
            self.cover = []
            self.heap_vis = [True] * self.ncols
            self.heap_cap = [1e9] * self.ncols
            self.heap_dirty = True
        else:
            self.refresh_windows()
        self.draw_heap()

    # ---------- панель завдань і вікна ----------
    def update_floor(self):
        """Сніг лежить на верхньому краї панелі завдань, а не перекриває її."""
        wa = work_area()
        old = self.floor
        fl = self.H
        if wa and wa[1] <= 0 and 0 < wa[3] < self.H:
            fl = wa[3]
        tb = taskbar_rect()
        self.tb_rect = tb
        if tb:
            l, t, r, b = tb
            th = b - t
            # панель знизу: гра закінчується над нею, навіть якщо панель
            # плаваюча, прозора чи сама ховається
            if r - l >= self.W * 0.5 and t > self.H / 2 and 0 < th < self.H / 3:
                fl = min(fl, self.H - th)
        self.floor = fl
        if old != self.floor:
            for o in self.objects.values():
                if getattr(o, "ledge", None):
                    continue
                self.canvas.move(o.tag, 0, self.floor - old)
                o.y += self.floor - old
            self.draw_heap()

    def toggle_windows(self):
        if not self.on_windows.get():
            self.ledges.clear()
            self.reset_ledge_items()

    def refresh_windows(self, fresh=True):
        """fresh=False — взяти знімок із фонового потоку (дешево, ≤0,4 с застарілий)."""
        self._refresh_windows(fresh)
        self.sync_ledge_objects()

    def windows_snapshot(self, skip, fresh=True):
        if sys.platform != "win32":
            return list_windows(skip)
        w = self.__dict__.get("_win_watcher")
        if w is None:
            w = self._win_watcher = WindowWatcher()
        w.set_skip(skip)
        wins = None if fresh else w.snapshot()
        if wins is None:                          # явний запит або знімка ще немає
            wins = list_windows(skip)
            w.publish(wins)
        return wins

    def _refresh_windows(self, fresh=True):
        self.update_floor()
        want_ledges = self.on_windows.get() and self.piles()
        hide = not self.over_apps.get()
        name_lit = self.name_on.get() and bool(self.name_effective_text().strip())
        occl = self.elf is not None or any(o.get("kind") == "santa" for o in getattr(self, "_fx", ()))
        if (not want_ledges and not hide and not self.lights.get() and not self.fox_on.get()
                and not name_lit and not occl):
            self.cover = []
            self.wins = []
            if not all(self.heap_vis):
                self.heap_dirty = True
            self.heap_vis = [True] * self.ncols
            self.heap_cap = [1e9] * self.ncols
            return
        skip = {h for h in (self.overlay_hwnd, self.catcher_hwnd, self.countdown_hwnd,
                            self.clock_hwnd, self.forecast_hwnd, self.music_hwnd) if h}
        # оверлеї додаткових моніторів — не «вікна програм»
        skip.update(m["hwnd"] for m in getattr(self, "_extra_monitors", {}).values() if m["hwnd"])
        wins = self.windows_snapshot(skip, fresh)
        self.wins = wins
        if hide:
            self.cover = [(l, t, r, b) for (_, l, t, r, b) in wins]
            # Кучугура росте від підлоги вгору. Якщо над стовпчиком лежить вікно,
            # сніг може бути лише між підлогою і нижнім краєм вікна; вікно, що
            # закриває саму підлогу (гра на весь екран, вікно поверх гри), — 0.
            fl = self.floor
            cap = [1e9] * self.ncols
            for (l, t, r, b) in self.cover:
                if t >= fl or b <= 0:
                    continue
                lim = 0.0 if b >= fl - 2 else float(fl - b)
                i0 = max(0, int(l // BIN))
                i1 = min(self.ncols - 1, int((r - 1) // BIN))
                for i in range(i0, i1 + 1):
                    xc = i * BIN + BIN / 2
                    if l <= xc < r and lim < cap[i]:
                        cap[i] = lim
            nv = [c > 0.5 for c in cap]
            if nv != self.heap_vis or cap != self.heap_cap:
                self.heap_dirty = True
            self.heap_vis = nv
            self.heap_cap = cap
        else:
            self.cover = []
            if not all(self.heap_vis) or any(c < 1e9 for c in self.heap_cap):
                self.heap_dirty = True
            self.heap_vis = [True] * self.ncols
            self.heap_cap = [1e9] * self.ncols
        if not want_ledges:
            return
        seen = set()
        for idx, (hwnd, l, t, r, b) in enumerate(wins):
            if t <= 8 or t >= self.floor - 10 or r - l >= self.W * 2:
                continue  # розгорнуте на весь екран — на ньому снігу немає
            seen.add(hwnd)
            L = self.ledges.get(hwnd)
            if L is None or L.left != l or L.top != t or L.right != r:
                if L is not None:
                    self.drop_ledge(L)
                L = Ledge()
                L.hwnd, L.left, L.top, L.right = hwnd, l, t, r
                L.bins = [0.0] * ((r - l) // BIN + 1)
                self.ledges[hwnd] = L
            L.z = idx
            # сніг на краї вікна видно лише там, де над ним (у Z-order) немає
            # іншого вікна: перевіряємо і сам край, і висоту, до якої росте сніг
            vis = []
            snow_h = max(6.0, self.depth * 1.2)
            # Було: кожен стовпчик × усі вікна. Тепер спершу відбираємо вікна вище за це,
            # що перетинають смугу снігу по висоті; для решти стовпчиків перевірка — лише по X.
            y_lo, y_hi = t - snow_h, t + 1
            blockers = [(wl, wr) for (_, wl, wt, wr, wb) in wins[:idx]
                        if wt < y_hi and y_lo < wb]
            W_ = self.W
            for k in range(len(L.bins)):
                x0 = l + k * BIN
                x1 = min(x0 + BIN, r, W_)
                x = (x0 + x1) / 2
                ok = x0 >= 0 and x1 > x0 and 0 <= x < W_
                if ok and blockers:
                    for wl, wr in blockers:
                        if wl < x1 and x0 < wr:
                            ok = False
                            break
                vis.append(ok)
            L.visible = vis
        for hwnd in [h for h in self.ledges if h not in seen]:
            self.drop_ledge(self.ledges.pop(hwnd))

    def drop_ledge(self, L):
        """Сніг з вікна падає вниз грудочками."""
        if not getattr(L, "visible", None) or not self.piles():
            return
        for k, h in enumerate(L.bins):
            if len(self.chunks) >= MAX_CHUNKS:
                break
            if h > 2 and L.visible[k] and random.random() < 0.4:
                ch = Chunk()
                ch.x, ch.y = L.left + k * BIN, L.top - h / 2
                ch.vx = random.uniform(-1, 1)
                ch.vy = random.uniform(-1, 1)
                ch.amount = h * 0.5 if self.heap_on() else 0.0
                r = min(5, 1.5 + h / 4)
                ch.item = self.canvas.create_oval(ch.x - r, ch.y - r, ch.x + r, ch.y + r,
                                                  fill=self.pc(), outline=self.pe(),
                                                  tags="chunk")
                self.chunks.append(ch)

    def ledge_hit(self, f, prev_y):
        """Чи впала частинка на край якогось вікна (loop уже перевірив piles())."""
        for L in self.ledges.values():
            if L.left <= f.x < L.right:
                k = int((f.x - L.left) // BIN)
                if k >= len(L.bins) or not L.visible[k]:
                    continue
                top = L.top - L.bins[k]
                if prev_y <= top <= f.y + 1:
                    cap = max(3.0, self.depth * 0.6)
                    if L.bins[k] < cap:
                        L.bins[k] += f.size * (0.45 if f.kind == "dot" else 0.12) * self.rate
                    return True
        return False

    # ---------- ліплення й сніг на вікнах ----------
    def ledges_on(self):
        return bool(self.ledges) and self.on_windows.get() and self.piles()

    def ledge_k(self, L, x):
        return max(0, min(len(L.bins) - 1, int((x - L.left) // BIN)))

    def ledge_under(self, x, y, reach=80):
        """Сніг на вікні, до якого дотягується точка (x, y): найближчий виступ."""
        if not self.ledges_on():
            return None
        best, bd = None, 1e9
        for L in self.ledges.values():
            if L.left <= x < L.right:
                k = self.ledge_k(L, x)
                if not L.visible[k]:
                    continue
                d = (L.top - L.bins[k]) - y
                if -10 <= d <= reach and d < bd:
                    best, bd = L, d
        return best

    def ground_y(self, x, L=None):
        if L is not None:
            return L.top - L.bins[self.ledge_k(L, x)]
        return self.surface(x)

    def land_surface(self, x, y):
        """Куди ляже предмет, відпущений у (x, y): найближча знизу поверхня — вікно чи земля."""
        L, top = None, self.surface(x)
        if self.ledges_on():
            for q in self.ledges.values():
                if q.left <= x < q.right:
                    k = self.ledge_k(q, x)
                    if not q.visible[k]:
                        continue
                    ty = q.top - q.bins[k]
                    if y - 14 <= ty < top:
                        L, top = q, ty
        return L, top

    def sync_ledge_objects(self):
        """Кулі й сніговики на вікні їдуть разом із ним; зникло вікно — падають на землю."""
        busy = set()
        moved = False
        if self.dragging:
            busy |= {q.tag for q in self.dragging[0]}
        if self.rolling:
            busy.add(self.rolling.tag)
        for o in list(self.objects.values()):
            if not getattr(o, "ledge", None) or o.under or o.tag in busy:
                continue
            L = self.ledges.get(o.ledge) if self.ledges_on() else None
            grp = [o] + (self.above(o) if o.kind == "ball" else [])
            if L is None:
                nx, ny = o.x, self.surface(o.x)
                for q in grp:
                    q.ledge, q.lx = None, 0
            else:
                nx = min(max(L.left + o.lx, L.left + 1), L.right - 1)
                ny = L.top - L.bins[self.ledge_k(L, nx)]
            dx, dy = nx - o.x, ny - o.y
            if abs(dx) < 0.5 and abs(dy) < 0.5:
                continue
            moved = True
            for q in grp:
                self.canvas.move(q.tag, dx, dy)
                q.x += dx
                q.y += dy
        if moved:
            self.raise_layers()

    def chunk_ledge(self, ch, prev_y):
        """Грудка снігу впала на край вікна: сніг лишається там."""
        for L in self.ledges.values():
            if L.left <= ch.x < L.right:
                k = self.ledge_k(L, ch.x)
                if not L.visible[k]:
                    continue
                top = L.top - L.bins[k]
                if prev_y <= top <= ch.y + 1:
                    amt = ch.amount if ch.amount > 0 else 0.5
                    cap = max(6.0, self.depth * 1.2)
                    for dk, w in ((0, 0.5), (-1, 0.25), (1, 0.25)):
                        j = k + dk
                        if 0 <= j < len(L.bins) and L.visible[j]:
                            L.bins[j] = min(cap, L.bins[j] + amt * w)
                    return True
        return False

    def reset_ledge_items(self):
        """Прибрати всі полігони снігу на вікнах (і забути пул)."""
        self.canvas.delete("ledge")
        self._ledge_items = []
        self._ledge_sig = None

    def draw_ledges(self):
        cv = self.canvas
        if not self.piles():
            if self._ledge_items:
                self.reset_ledge_items()
            return
        fill, edge = self.pc(), self.pe()
        runs = []
        for L in self.ledges.values():
            b, vis = L.bins, L.visible
            for k in range(1, len(b) - 1):
                if vis[k] and vis[k - 1] and b[k] - b[k - 1] > 2:
                    t = (b[k] - b[k - 1] - 2) / 3
                    b[k] -= t
                    b[k - 1] += t
            k = 0
            n = len(b)
            while k < n:
                if not vis[k] or b[k] < 0.8:
                    k += 1
                    continue
                s = k
                while k < n and vis[k] and b[k] >= 0.8:
                    k += 1
                x0 = max(0, L.left + s * BIN)
                x1 = min(L.left + k * BIN, L.right, self.W)
                pts = [x0, L.top]
                for j in range(s, k):
                    x = min(x1, max(x0, L.left + j * BIN + BIN / 2))
                    pts += [x, L.top - b[j]]
                pts += [x1, L.top]
                if len(pts) >= 6:
                    runs.append(pts)
        # нічого не змінилось (з точністю до півпікселя) — Tk не чіпаємо взагалі
        sig = (fill, edge, tuple(tuple(int(v * 2) for v in p) for p in runs))
        if sig == self._ledge_sig:
            return
        self._ledge_sig = sig
        items = self._ledge_items
        if (fill, edge) != self._ledge_style:
            self._ledge_style = (fill, edge)
            for it in items:
                cv.itemconfigure(it[0], fill=fill, outline=edge)
        created = False
        for i, pts in enumerate(runs):
            if i < len(items):
                cv.coords(items[i][0], *pts)
                if not items[i][1]:
                    cv.itemconfigure(items[i][0], state="normal")
                    items[i][1] = True
            else:
                it = cv.create_polygon(*pts, fill=fill, outline=edge, smooth=True, tags="ledge")
                items.append([it, True])
                created = True
        for it in items[len(runs):]:
            if it[1]:
                cv.itemconfigure(it[0], state="hidden")
                it[1] = False
        if created:
            self.raise_layers()

    def col(self, x):
        return max(0, min(self.ncols - 1, int(x // BIN)))

    def best_col(self, x, r=4):
        c = self.col(x)
        lo, hi = max(0, c - r), min(self.ncols - 1, c + r)
        return max(range(lo, hi + 1), key=lambda i: self.heap[i])

    def surface(self, x):
        return self.floor - self.heap[self.col(x)] if self.heap_on() else self.floor

    def raise_layers(self):
        cv = self.canvas
        cv.tag_raise("ledge")
        cv.tag_raise("lights")
        cv.tag_raise(NAME_TAG)
        cv.tag_raise("heap_litter")
        cv.tag_raise("obj")
        cv.tag_raise("chunk")
        cv.tag_raise(PLOW_TAG)
        cv.tag_raise(FOX_TAG)
        cv.tag_raise("flight")
        cv.tag_raise("splat")

    # ---------- частинки ----------
    def pick_kind(self):
        shape = THEME[self.theme.get()]["shape"]
        if shape == "line":
            return "line"
        if shape:
            return "shape"
        return "dot"

    def shape_pts(self, f):
        s = f.size
        ca, sa = math.cos(f.rot), math.sin(f.rot)
        fl = 0.4 + 0.6 * abs(math.cos(f.phase * 0.8))
        pts = []
        for px, py in SHAPES[f.shape]:
            px *= s
            py *= s * fl
            pts.append(f.x + px * ca - py * sa)
            pts.append(f.y + px * sa + py * ca)
        return pts

    def new_flake(self, initial=False):
        T = THEME[self.theme.get()]
        f = Flake()
        f.extras = []
        f.hid = False
        f.shape = T["shape"]
        f.rot = random.uniform(0, math.tau)
        f.spin = random.uniform(-0.08, 0.08)
        f.kind = self.pick_kind()
        if f.kind == "dot":
            f.size = random.uniform(1.2, 4.0)
        elif f.kind == "shape":
            f.size = random.uniform(2.5, 5) if f.shape == "ember" else random.uniform(5, 10)
        else:
            f.size = random.uniform(8, 18)
        f.size *= self.flake_size.get()
        color = random.choice(T["colors"])
        self.reset_flake(f, initial)
        if f.kind == "dot":
            s = f.size
            f.item = self.canvas.create_oval(f.x - s, f.y - s, f.x + s, f.y + s,
                                             fill=color, outline="", tags="flake")
        elif f.kind == "shape":
            f.item = self.canvas.create_polygon(*self.shape_pts(f), fill=color, outline="",
                                                smooth=SMOOTH[f.shape], tags="flake")
        else:
            f.item = self.canvas.create_line(f.x, f.y, f.x, f.y - f.size, fill=color,
                                             width=random.choice((1, 1, 2)), tags="flake")
        return f

    def reset_flake(self, f, initial=False):
        f.x = random.uniform(0, self.W)
        if f.shape == "ember":     # іскри летять знизу вгору
            f.y = random.uniform(0, self.H) if initial else random.uniform(self.H + 10, self.H + 60)
        else:
            f.y = random.uniform(-self.H * 0.3, self.H) if initial else random.uniform(-60, -10)
        k = f.kind
        if k == "dot":
            f.vy = 0.6 + f.size * 0.35 + random.uniform(0, 0.6)
        elif k == "shape":
            f.vy = 0.7 + f.size * 0.08 + random.uniform(0, 0.7)
        else:
            f.vy = random.uniform(9, 15)
        if f.shape == "ember":
            f.vy = -abs(f.vy) * 0.7
        f.phase = random.uniform(0, math.tau)
        if k == "line":
            f.amp = 0.0
        elif k == "shape":
            f.amp = random.uniform(0.4, 1.6)
        else:
            f.amp = random.uniform(0.2, 1.2)

    def canvas_geometry(self, operation, item, *values):
        """У кадрі накопичуємо лише геометрію сніжинок; поза кадром — одразу."""
        command = (operation, item, *values)
        batch = getattr(self, "_flake_geometry", None)
        if batch is None:
            return self.canvas.tk.call(self.canvas._w, *command)
        batch.append(command)

    def flush_flake_geometry(self):
        batch = getattr(self, "_flake_geometry", None)
        self._flake_geometry = None
        if not batch:
            return
        interp = self.canvas.tk
        if not getattr(self, "_geometry_proc_ready", False):
            # Аргументи передаються як Tcl-списки, а не як зібраний рядок коду.
            interp.call("proc", "::nimbo_geometry", ("canvas", "commands"),
                        "foreach command $commands { $canvas {*}$command }")
            self._geometry_proc_ready = True
        interp.call("::nimbo_geometry", self.canvas._w, tuple(batch))

    def place(self, f, slant=0.0):
        # Canvas.coords() ще й розбирає відповідь Tcl у список float-ів, хоча ми лише
        # ставимо координати; прямий tk.call дешевший (це гаряча точка: сотні частинок × кадр).
        put = self.canvas_geometry
        if f.kind == "dot":
            s = f.size
            put("coords", f.item, f.x - s, f.y - s, f.x + s, f.y + s)
        elif f.kind == "shape":
            put("coords", f.item, *self.shape_pts(f))
        else:
            put("coords", f.item, f.x, f.y, f.x - slant, f.y - f.size)

    def target_count(self):
        if self.no_weather:
            return 0
        return int(self.count.get())

    def rebuild(self):
        self._rebuild_pending = None
        self.canvas.delete("flake")
        self.flakes = [self.new_flake(initial=True) for _ in range(self.target_count())]
        self.draw_heap()
        self.raise_layers()

    def adjust_count(self):
        target = self.target_count()
        while len(self.flakes) < target:
            self.flakes.append(self.new_flake(initial=True))
        while len(self.flakes) > target:
            popped = self.flakes.pop()
            self.canvas.delete(popped.item)
            for ex in popped.extras:
                self.canvas.delete(ex)
        self.raise_layers()

    # ---------- кучугури ----------
    def draw_heap(self):
        """Кучугури: перевикористовуємо ті самі полігони, міняємо лише їхні координати."""
        cv = self.canvas
        items = self._heap_items
        used = 0
        created = False
        if self.heap_on():
            fl, h, cap = self.floor, self.heap, self.heap_cap
            fill = self.pc()
            if fill != self._heap_fill:
                self._heap_fill = fill
                for it in items:
                    cv.itemconfigure(it[0], fill=fill)
            n = len(h)
            # видима висота стовпчика: під вікном програми сніг не показуємо
            vh = list(map(min, h, cap))
            call, wid = cv.tk.call, cv._w
            i = 0
            while i < n:
                if vh[i] < 0.5:
                    i += 1
                    continue
                s = i
                while i < n and vh[i] >= 0.5:
                    i += 1
                pts = [s * BIN, fl,
                       *itertools.chain.from_iterable((j * BIN, fl - vh[j]) for j in range(s, i)),
                       i * BIN, fl]
                if len(pts) < 6:
                    continue
                if used < len(items):
                    it = items[used]
                    if it[2] != pts:                  # координати ті самі — Tk не чіпаємо
                        call(wid, "coords", it[0], *pts)
                        it[2] = pts
                    if not it[1]:
                        cv.itemconfigure(it[0], state="normal")
                        it[1] = True
                else:
                    items.append([cv.create_polygon(*pts, fill=fill, outline="", tags="heap"),
                                  True, pts])
                    created = True
                used += 1
        for it in items[used:]:
            if it[1]:
                cv.itemconfigure(it[0], state="hidden")
                it[1] = False
        if created:
            cv.tag_lower("heap")
        self.draw_litter()

    def draw_litter(self):
        """Розсипати окремі листки або пелюстки поверх їхнього шару."""
        theme = self.pile_theme()
        if not self.heap_on() or theme not in ("autumn", "sakura"):
            if self._litter_key is not None:
                self.canvas.delete("heap_litter")
                self._litter_key = None
            return

        heights = [min(h, cap) for h, cap in zip(self.heap, self.heap_cap)]
        key = (theme, tuple(round(h / 2) for h in heights))
        if key == self._litter_key:
            return
        cv = self.canvas
        cv.delete("heap_litter")
        shape = "leaf" if theme == "autumn" else "petal"
        colors = THEME[theme]["colors"]
        # Розкладаємо природними невеликими групами, а не рівною сіткою:
        # восени — більші листки різних боків, у сакури — легші пелюстки.
        for col in range(0, len(heights), 4):
            end = min(len(heights), col + 4)
            height = max(heights[col:end])
            if height < 3:
                continue
            rnd = random.Random(col * 7919 + int(height / 2) * 104729 + (0 if theme == "autumn" else 37))
            count = min(5, 1 + int(height // (7 if theme == "autumn" else 9)))
            for layer in range(count):
                sample = min(end - 1, col + rnd.randrange(max(1, end - col)))
                local_height = heights[sample]
                if local_height < 2:
                    continue
                cx = sample * BIN + rnd.uniform(-1, BIN + 1)
                cy = self.floor - local_height + rnd.uniform(-1.5, 1.5) + layer * rnd.uniform(1, 2.7)
                size = rnd.uniform(4.2, 7.0) if theme == "autumn" else rnd.uniform(3.5, 5.5)
                angle = rnd.uniform(-math.pi, math.pi)
                ca, sa = math.cos(angle), math.sin(angle)
                points = []
                for px, py in SHAPES[shape]:
                    px, py = px * size, py * size * (0.42 if theme == "autumn" else 0.72)
                    points.extend((cx + px * ca - py * sa, cy + px * sa + py * ca))
                cv.create_polygon(*points, fill=rnd.choice(colors),
                                  outline=mix_hex(THEME[theme]["edge"], colors[0], 0.35),
                                  width=0.8 if theme == "autumn" else 0.5,
                                  smooth=SMOOTH[shape], tags="heap_litter")
                if theme == "autumn" or layer % 2 == 0:
                    vein = size * (0.72 if theme == "autumn" else 0.35)
                    cv.create_line(cx - math.sin(angle) * vein, cy + math.cos(angle) * vein,
                                   cx + math.sin(angle) * vein, cy - math.cos(angle) * vein,
                                   fill=THEME[theme]["edge"], width=0.6, tags="heap_litter")
        self._litter_key = key
        self.raise_layers()

    def settle_heap(self):
        h = self.heap
        cap = self.heap_cap
        n = len(h)
        moved = False
        # Сніг з'їжджає лише там, де сусідні стовпчики різняться більш ніж на 5. Якщо таких
        # немає (майже завжди) — жодного кроку цикл не змінив би: виходимо одразу (C-швидкість).
        if n < 3 or max(map(abs, map(operator.sub, h, h[1:]))) <= 5:
            return False
        for p in range(3):
            rng = range(1, n - 1) if p % 2 == 0 else range(n - 2, 0, -1)
            for i in rng:
                for j in (i - 1, i + 1):
                    diff = h[i] - h[j]
                    if diff > 5 and h[j] < cap[j]:   # під вікно сніг не з'їжджає
                        t = (diff - 5) / 2
                        h[i] -= t
                        h[j] += t
                        if t > 0.02:
                            moved = True
        return moved

    def deposit(self, x, amount):
        if not self.piles() or amount <= 0:
            return
        c = self.col(x)
        cap = self.heap_cap[c]
        if self.heap[c] >= cap:
            return                       # тут вікно програми — сніг не накопичуємо
        self.heap[c] = min(self.H * 0.6, cap, self.heap[c] + amount)

    def clear_heap(self):
        self.heap = [0.0] * self.ncols
        for L in self.ledges.values():
            L.bins = [0.0] * len(L.bins)
        self.reset_ledge_items()
        self.heap_dirty = True
        self.draw_heap()

    def add_snow(self):
        if not self.piles():
            self.say("Увімкнено «Не накопичувати сніг» або обрано тему без снігу.")
            return
        if not self.heap_on():
            self.on_taskbar.set(True)
        for i in range(self.ncols):
            self.heap[i] = max(self.heap[i], self.pile_depth.get() * 1.6
                               + random.uniform(0, 4))
        self.draw_heap()

    def clear_all(self):
        self.canvas.delete("obj")
        self.canvas.delete("chunk")
        self.canvas.delete("splat")
        self.canvas.delete("flight")
        self.flights.clear()
        self.splats.clear()
        self.objects.clear()
        self.chunks.clear()
        self.rolling = None
        self.clear_heap()

    # ---------- гра ----------
    def toggle_game(self):
        on = self.game.get()
        if on:
            self.catcher_geo = None
            self.catcher.deiconify()
            self.catcher.update_idletasks()
            self.catcher_hwnd = self.apply_exstyle(self.catcher, False)
            self.catcher_sig = None
            self.update_catcher()
            self.catcher.lift()
            if not self.piles():
                self.say("Зараз сніг не накопичується — увімкніть «Сніг накопичується» на вкладці «Погода» (і оберіть тему зі снігом).")
            elif sum(self.heap) < self.ncols * 15:
                self.say("Сніг накопичується внизу. Не хочете чекати — «Насипати снігу» на вкладці «Погода».")
            else:
                self.say("Ліва: клік — лопата, затиснути й тягнути — куля. Права: ялинка чи подарунок (клік по предмету — прибрати). Три кулі одна на одній — сніговик.")
        else:
            self.catcher.withdraw()
            self.catcher_hwnd = None
        self.draw_heap()
        self.update_cursor()

    def click_zones(self, top):
        """Повернути області кліків лише для предметів гри."""
        fl = self.floor
        hh = fl - top
        rects = []
        if self.heap_on():
            vis = self.heap_vis if len(self.heap_vis) == self.ncols else [True] * self.ncols
            cap = self.heap_cap
            start, cur = 0, 0
            for i in range(self.ncols + 1):
                q = 0
                hv = min(self.heap[i], cap[i]) if i < self.ncols else 0.0
                if i < self.ncols and vis[i] and hv > 1.5:
                    q = int(hv // 4) * 4 + 6
                if q != cur:
                    if cur:
                        rects.append((start * BIN, max(0, hh - cur), i * BIN, hh))
                    start, cur = i, q
        if self.ledges_on():                 # сніг на вікнах теж ловить клацання
            for L in self.ledges.values():
                b, vis = L.bins, L.visible
                k, n = 0, len(b)
                while k < n:
                    if not vis[k] or b[k] < 1.5:
                        k += 1
                        continue
                    s, mx = k, 0.0
                    while k < n and vis[k] and b[k] >= 1.5:
                        mx = max(mx, b[k])
                        k += 1
                    y0 = L.top - mx - 8 - top
                    if y0 < hh:
                        rects.append((L.left + s * BIN, max(0, y0),
                                      min(L.left + k * BIN, L.right), max(1, L.top + 2 - top)))
        for o in self.objects.values():
            if getattr(o, "hid", False):
                continue
            bb = self.canvas.bbox(o.tag)
            if bb:
                rects.append((bb[0] - 4, max(0, bb[1] - 4 - top), bb[2] + 4,
                              min(hh, bb[3] + 4 - top)))
        cuts = []
        if not self.over_apps.get():
            for (l, t, r, b) in self.cover:
                if b > top and t < fl:
                    cuts.append((l, t - top, r, b - top))
        tb = self.tb_rect
        if tb:
            cuts.append((tb[0], tb[1] - top, tb[2], tb[3] - top))
        if self._cd_shown and self.countdown_window is not None:
            x0, y0, x1, y1 = self.countdown_rect()  # кліки по картці відліку — лише їй
            if y1 > top:
                cuts.append((x0, y0 - top, x1, y1 - top))
        for nm in ("clock", "forecast", "music"):    # віджети самі ловлять кліки
            win_, _cv, pin_ = self.widget_parts(nm)
            rect = getattr(self, "_" + nm + "_rect")
            if win_ is None or not rect or (nm != "music" and pin_.get()):
                continue
            try:
                if not win_.winfo_ismapped():
                    continue
            except tk.TclError:
                continue
            if rect[3] > top:
                cuts.append((rect[0], rect[1] - top, rect[2], rect[3] - top))
        return rects, cuts

    def update_catcher(self):
        """Показувати зону кліків лише для ігрових предметів."""
        if not self.game.get():
            return
        if sys.platform == "win32" and not self.catcher_hwnd:
            self.catcher_hwnd = self.apply_exstyle(self.catcher, False)
            if not self.catcher_hwnd:
                return                      # без зони кліків велике вікно не показуємо
        fl = self.floor
        vis_h = max((min(h, c) for h, c in zip(self.heap, self.heap_cap)), default=0)
        top = fl - vis_h - 110
        for o in self.objects.values():
            top = min(top, o.y - (2 * o.r + 30 if o.kind == "ball"
                                  else max(200, 6 * o.r + 60)))
        if self.ledges_on():
            for L in self.ledges.values():
                if any(v and bb >= 1.5 for v, bb in zip(L.visible, L.bins)):
                    top = min(top, L.top - max(L.bins) - 120)
        top = int(max(0, min(top, fl - 130)) // 10 * 10)
        geo = f"{self.W}x{fl - top}+0+{top}"
        rects, cuts = self.click_zones(top)
        if geo != self.catcher_geo:
            if self.catcher_hwnd:
                set_click_region(self.catcher_hwnd, [], [])    # на мить нічого не ловимо
            self.catcher_geo = geo
            self.catcher_sig = None
            self.catcher.geometry(geo)
            self.catcher.update_idletasks()
            self.catcher.lift()
            self.widgets_to_desktop()             # віджети лишаються під вікнами
        if self.catcher_hwnd:
            sig = (geo, tuple(rects), tuple(cuts))
            if sig != self.catcher_sig:
                self.catcher_sig = sig
                set_click_region(self.catcher_hwnd, rects, cuts)

    def update_cursor(self):
        try:
            self.catcher.config(cursor=CURSORS[self.tool.get()])
        except tk.TclError:
            pass

    def bind_mouse(self):
        c = self.catcher
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.queue_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<ButtonPress-3>", self.on_right)

    def obj_at(self, x, y):
        """Об'єкт під курсором; з кількох — той, чий центр ближче (верхня куля стопки)."""
        best, bd = None, 1e9
        for item in self.canvas.find_overlapping(x - 3, y - 3, x + 3, y + 3):
            for t in self.canvas.gettags(item):
                o = self.objects.get(t)
                if o is None or getattr(o, "hid", False):
                    continue
                if o.kind == "ball":
                    d = math.hypot(x - o.x, y - (o.y - o.r)) - o.r
                else:
                    bb = self.canvas.bbox(o.tag)
                    if not bb:
                        continue
                    d = math.hypot(x - (bb[0] + bb[2]) / 2, y - (bb[1] + bb[3]) / 2) \
                        - max(bb[2] - bb[0], bb[3] - bb[1]) / 2
                if d < bd:
                    best, bd = o, d
        return best

    def on_press(self, e):
        if not self.game.get():
            return
        x, y = e.x_root, e.y_root
        if y >= self.floor or (not self.over_apps.get() and self.covered(x, y)):
            return                         # клік у вікні програми чи на панелі — не наш
        self.last_x = x
        self.dragging = None
        o = self.obj_at(x, y)
        if o is not None and o.kind == "gift":
            self.open_gift(o)
            return
        if self.tool.get() == "gift":
            self.tool.set("roll")          # подарунок ставиться один раз
            self.update_cursor()
            self.add_object("gift", x, 0)
            return
        if o is not None:                  # узяти кулю / сніговика / ялинку
            self.grab(o, x, y)
        else:
            self.press = (x, y)            # клік — лопата, тягнути — котити кулю

    _drag_xy = None            # (x_root, y_root) останньої ще не оброблюваної події

    def queue_drag(self, e):
        """Миша шле сотні подій за секунду — зберігаємо лише координати найсвіжішої.
        Сирий об'єкт події не тримаємо: Tk може перевикористати його після повернення."""
        first = self._drag_xy is None
        self._drag_xy = (e.x_root, e.y_root)
        if first:
            self.root.after_idle(self.flush_drag)

    def flush_drag(self):
        xy, self._drag_xy = self._drag_xy, None
        if xy is not None:
            self.on_drag_xy(*xy)

    def on_drag(self, e):
        self.on_drag_xy(e.x_root, e.y_root)

    def on_drag_xy(self, x, y):
        if not self.game.get():
            return
        if self.press and abs(x - self.press[0]) + abs(y - self.press[1]) >= 8:
            px, py = self.press
            self.press = None
            self.start_roll(px, py)
        if self.rolling:
            self.roll_to(x)
        elif self.dragging:
            group, px, py = self.dragging
            dx, dy = x - px, y - py
            self._moved += abs(dx) + abs(dy)
            self._trail.append((time.perf_counter(), x, y))
            del self._trail[:-8]
            for o in group:
                self.canvas.move(o.tag, dx, dy)
                o.x += dx
                o.y += dy
            self.dragging = (group, x, y)
        self.last_x = x

    def on_release(self, e):
        self.flush_drag()
        if self.press:                     # просто клацнули по снігу — лопата
            px, py = self.press
            self.press = None
            if self.piles():
                self.dig(px, py, 0)
        grp = [q for q in self.dragging[0] if q.tag in self.objects] if self.dragging else []
        if grp:
            if self._moved < 6 and grp[0].kind == "snowman":
                self.dress_click(grp[0])           # клік по сніговику — інший капелюх
            elif not self.try_throw(grp):
                self.drop(grp)
        self.dragging = None
        self.last_x = None
        if self.rolling and self.rolling.tag in self.objects:
            o = self.rolling
            self.rolling = None
            if o.snow < BALL_MIN_SNOW:
                self.remove_object(o)
            else:
                o.y = self.ground_y(o.x, self.ledges.get(getattr(o, "ledge", None)))
                self.draw_ball(o)
        self.rolling = None
        self.update_catcher()

    def on_right(self, e):
        if not self.game.get():
            return
        x, y = e.x_root, e.y_root
        o = self.obj_at(x, y)
        if o:
            self.remove_object(o)              # клік по предмету — прибрати
        else:
            self.add_object(random.choice(("tree", "gift")), x, 0)
        self.update_catcher()

    # ---------- стопки куль ----------
    def above(self, o):
        """Усі кулі, що лежать на o (вище по стопці)."""
        res, cur = [], o
        while True:
            nxt = next((q for q in self.objects.values() if q.under == cur.tag), None)
            if nxt is None:
                return res
            res.append(nxt)
            cur = nxt

    def grab(self, o, x, y):
        self._trail = []
        self._moved = 0
        if o.under:                        # знімаємо зі стопки
            o.under = None
        group = [o] + (self.above(o) if o.kind == "ball" else [])
        for q in group:
            self.canvas.tag_raise(q.tag)
        self.dragging = (group, x, y)

    def drop(self, group):
        """Поставити відпущене на кулю під ним або на землю. Нічого не падає й не з'їжджає."""
        o = group[0]
        target = None
        if o.kind == "ball":
            best = 1e9
            for q in self.objects.values():
                if q.kind != "ball" or q in group or q is self.rolling:
                    continue
                if any(z.under == q.tag for z in self.objects.values()):
                    continue                # зверху вже щось лежить
                if o.r >= q.r:
                    continue                # велика куля на меншу не лягає
                d = abs(o.x - q.x)
                if d <= q.r * 0.9 and d < best:
                    target, best = q, d
        if target is not None:
            nx = target.x
            ny = target.y - 2 * target.r + 2    # торкається верху нижньої кулі
            o.under = target.tag
            hw = getattr(target, "ledge", None)
        else:
            L, ny = self.land_surface(o.x, o.y)
            nx = o.x
            o.under = None
            hw = L.hwnd if L else None
        dx, dy = nx - o.x, ny - o.y
        for q in group:                          # вся стопка переїжджає разом
            self.canvas.move(q.tag, dx, dy)
            q.x += dx
            q.y += dy
        Lh = self.ledges.get(hw) if hw else None
        for q in group:
            q.ledge = hw
            q.lx = (q.x - Lh.left) if Lh else 0
        self.raise_layers()
        self.check_snowman()

    def check_snowman(self):
        """Лише три справжні снігові кулі можуть утворити сніговика."""
        if not self.snow_mode():
            return
        for low in list(self.objects.values()):
            if low.kind != "ball" or low.under or low.tag not in self.objects:
                continue
            st = [low] + self.above(low)
            if len(st) < 3:
                continue
            a, b, c = st[0], st[1], st[2]
            if not (a.r > b.r > c.r) or any(q.material != "snow" for q in (a, b, c)):
                continue
            radii = (a.r, b.r, c.r)
            # сніг куль, що лежали ще вище, теж іде в сніговика — при розбиранні повернеться
            snow = sum(q.snow for q in st)
            x, y = a.x, a.y
            lg, llx = getattr(a, "ledge", None), getattr(a, "lx", 0)
            for q in (a, b, c):
                self.canvas.delete(q.tag)
                self.objects.pop(q.tag, None)
            # те, що лежало ще вище, лишається на сніговику
            rest = st[3:]
            self.obj_counter += 1
            o = Obj()
            o.tag = f"obj_{self.obj_counter}"
            o.kind = "snowman"
            o.hid = False
            o.under = None
            o.radii = radii
            o.r = a.r
            o.x, o.y, o.snow, o.angle = x, y, snow, 0.0
            o.ledge, o.lx = lg, llx
            o.material = "snow"
            o.style = self.new_style()
            self.draw_snowman(x, y, radii, o.tag, o.style)
            self.objects[o.tag] = o
            for q in rest:
                self.canvas.delete(q.tag)
                self.objects.pop(q.tag, None)
            self.raise_layers()
            self.catcher_sig = None
            self.say("Сніговик готовий! Правий клік по ньому — розібрати.")
            return

    # ---------- куля ----------
    def start_roll(self, x, y):
        if not self.snow_mode() or not self.piles():
            self.say("Снігові кулі можна ліпити лише зі снігу. Оберіть тему «Сніг» і ввімкніть накопичення.")
            return
        c = self.best_col(x)
        L = self.ledge_under(x, y)
        fd = (self.floor - self.heap[c]) - y
        if L is not None and not (0 <= fd <= 80 and fd < (L.top - L.bins[self.ledge_k(L, x)]) - y):
            pass                                   # котимо по снігу на вікні
        else:
            L = None
            if y < self.floor - self.heap[c] - 80:
                self.say("Почніть котити кулю біля землі чи біля снігу на вікні.")
                return
        self.obj_counter += 1
        o = Obj()
        o.tag = f"obj_{self.obj_counter}"
        o.kind = "ball"
        o.hid = False
        o.under = None
        o.radii = None
        o.x = x
        o.snow = 0.0
        o.angle = 0.0
        o.ledge, o.lx = None, 0
        if L is not None:
            k = self.ledge_k(L, x)
            take = min(L.bins[k], 8)
            if take < 1:
                self.say("Тут замало снігу для кулі. Спершу дочекайтеся кучугури.")
                return
            L.bins[k] -= take
            o.ledge, o.lx = L.hwnd, x - L.left
        else:
            take = min(self.heap[c], 8)
            if take < 1:
                self.say("Тут замало снігу для кулі. Спершу дочекайтеся кучугури.")
                return
            self.heap[c] -= take
        o.snow = take
        o.material = "snow"
        o.r = self.ball_radius(o.snow)
        o.y = self.ground_y(x, L)
        self.objects[o.tag] = o
        self.rolling = o
        self.draw_ball(o)

    @staticmethod
    def ball_radius(snow):
        return 5 + math.sqrt(max(snow, 0)) * 1.25

    def roll_to(self, x):
        o = self.rolling
        if o is None or self.objects.get(o.tag) is not o:
            self.rolling = None
            return
        L = self.ledges.get(o.ledge) if getattr(o, "ledge", None) else None
        if getattr(o, "ledge", None) and L is None:
            o.ledge = None                         # вікно зникло — далі котимо по землі
        lo, hi = (L.left + 2, L.right - 2) if L else (0, self.W - 1)
        x = max(lo, min(hi, x))
        dx = x - o.x
        if abs(dx) < 0.5:
            return
        steps = max(1, int(abs(dx) // 4))
        sx = dx / steps
        for _ in range(steps):
            o.x += sx
            o.angle += sx / max(o.r, 1)
            if o.snow < BALL_MAX_SNOW:
                R = max(1, int(o.r * 0.7 // BIN))
                if L is not None:
                    c = self.ledge_k(L, o.x)
                    src, rng = L.bins, range(max(0, c - R), min(len(L.bins), c + R + 1))
                else:
                    c = self.col(o.x)
                    src, rng = self.heap, range(max(0, c - R), min(self.ncols, c + R + 1))
                for i in rng:
                    t = min(src[i], abs(sx) * 0.12)
                    src[i] -= t
                    o.snow += t
        o.r = self.ball_radius(o.snow)
        o.y = self.ground_y(o.x, L)
        if L is not None:
            o.lx = o.x - L.left
        self.roll_draw(o)

    def roll_draw(self, o):
        """Під час катання куля переважно лише зсувається; повний перемальовок — ~12 разів/с."""
        last = getattr(self, "_ball_drawn", None)
        if (last and last[0] == o.tag and time.perf_counter() - last[4] < 0.08
                and abs(o.r - last[3]) < 2):
            tag, x, cy, r, t = last
            self.canvas.move(tag, o.x - x, (o.y - o.r) - cy)
            self._ball_drawn = (tag, o.x, o.y - o.r, r, t)
        else:
            self.draw_ball(o)

    def draw_ball(self, o):
        cv = self.canvas
        cv.delete(o.tag)
        tg = (o.tag, "obj")
        cx, cy, r = o.x, o.y - o.r, o.r
        # об'ємна куля, що крутиться, коли її котять
        snow = THEME["snow"]
        self.snow_sphere(cv, tg, cx, cy, r, seed=int(o.tag.split("_")[-1]),
                         base=snow["pile"] or "#ffffff", edge=snow["edge"], angle=o.angle)
        self.raise_layers()
        self._ball_drawn = (o.tag, o.x, cy, r, time.perf_counter())

    # ---------- помічники ----------

    def rake(self, x, y, dx):
        """Граблі штовхають сніг у бік руху, перед граблями росте купа."""
        if abs(dx) < 1:
            return
        c = self.col(x)
        R = 4
        top = max(self.heap[max(0, c - 2):c + 3] or [0])
        if y < self.floor - top - 80:
            return
        d = 1 if dx > 0 else -1
        moved = 0.0
        for i in range(c - R, c + R + 1):
            if 0 <= i < self.ncols:
                t = min(self.heap[i], self.heap[i] * 0.45 + abs(dx) * 0.3)
                self.heap[i] -= t
                moved += t
        for k, wgt in enumerate((0.4, 0.3, 0.2, 0.1)):
            j = max(0, min(self.ncols - 1, c + d * (R + 1 + k)))
            self.heap[j] = min(self.H * 0.6, self.heap[j] + moved * wgt)

    def dig(self, x, y, dx):
        """Лопата набирає сніг і підкидає його грудками."""
        c = self.best_col(x)
        L = self.ledge_under(x, y)
        if L is not None and not (0 <= (self.floor - self.heap[c]) - y <= 80):
            k = self.ledge_k(L, x)
            total = 0.0
            for i in range(max(0, k - 3), min(len(L.bins), k + 4)):
                tk_ = min(L.bins[i], 5)
                L.bins[i] -= tk_
                total += tk_
            if total < 1:
                return
            n = min(10, int(total / 3) + 1, max(0, MAX_CHUNKS - len(self.chunks)))
            d = (1 if dx > 0 else -1) if dx else random.choice((-1, 1))
            for _ in range(n):
                self.spawn_chunk(x + random.uniform(-8, 8), L.top - L.bins[k] - 4,
                                 d * random.uniform(2, 6), random.uniform(-10, -6),
                                 total / max(n, 1), random.uniform(2.5, 4.5), soft=True)
            return
        if y < self.floor - self.heap[c] - 80:
            return
        total = 0.0
        for i in range(c - 3, c + 4):
            if 0 <= i < self.ncols:
                t = min(self.heap[i], 5)
                self.heap[i] -= t
                total += t
        if total < 1:
            return
        n = min(12, int(total / 3) + 1, max(0, MAX_CHUNKS - len(self.chunks)))
        d = (1 if dx > 0 else -1) if dx else random.choice((-1, 1))
        for _ in range(n):
            ch = Chunk()
            ch.x, ch.y = x + random.uniform(-8, 8), self.floor - self.heap[c] - 4
            ch.vx = d * random.uniform(2, 7)
            ch.vy = random.uniform(-11, -6)
            ch.amount = total / max(n, 1)
            r = random.uniform(3, 6)
            ch.item = self.canvas.create_oval(ch.x - r, ch.y - r, ch.x + r, ch.y + r,
                                              fill=self.pc(), outline=self.pe(),
                                              tags="chunk")
            self.chunks.append(ch)
        if n == 0:   # ліміт грудок — просто повертаємо сніг назад
            self.deposit(x, total)

    def add_object(self, kind, x, snow):
        self.obj_counter += 1
        o = Obj()
        o.tag = f"obj_{self.obj_counter}"
        o.kind = kind
        o.hid = False
        o.under = None
        o.radii = None
        o.r = 0
        o.x = x
        o.ledge, o.lx = None, 0
        o.material = None
        o.y = self.surface(x)
        o.snow = snow
        s = random.uniform(0.9, 1.15) * 1.0
        if kind == "gift":
            self.draw_gift(o.x, o.y, s, o.tag)
        else:
            self.draw_tree(o.x, o.y, s, o.tag)
        self.objects[o.tag] = o
        self.raise_layers()

    def remove_object(self, o):
        """Прибрати предмет; сніговика розібрати поступово зверху вниз."""
        if o.kind == "snowman":
            self.disassemble_snowman(o)
            return
        # предмет могли саме котити чи тягнути — забуваємо про нього, інакше
        # draw_ball/redraw_snowman намалювали б «привида», якого вже немає в objects
        if self.rolling is o:
            self.rolling = None
        if self.dragging and o in self.dragging[0]:
            grp = [q for q in self.dragging[0] if q is not o]
            self.dragging = (grp, self.dragging[1], self.dragging[2]) if grp else None
        for q in list(self.objects.values()):
            if q.under == o.tag:                 # те, що лежало зверху, лягає на землю
                top = self.above(q)
                q.under = None
                dy = self.ground_y(q.x, self.ledges.get(getattr(q, "ledge", None))) - q.y
                for z in [q] + top:
                    self.canvas.move(z.tag, 0, dy)
                    z.y += dy
        self.canvas.delete(o.tag)
        self.objects.pop(o.tag, None)
        L = self.ledges.get(getattr(o, "ledge", None)) if self.ledges_on() else None
        if o.snow:
            if L is not None:
                self.give_ledge_snow(L, o.x, o.snow)
            else:
                self.give_snow(o.x, o.snow)
        self.heap_dirty = True
        self._ledge_sig = None
        self.catcher_sig = None                  # зона кліків під предметом більше не потрібна

    def disassemble_snowman(self, o):
        """Замінити сніговика трьома кулями й розібрати їх зверху вниз."""
        if self.objects.get(o.tag) is not o:
            return
        r1, r2, r3 = o.radii
        scale = max(0.6, r2 / 17)
        c1 = o.y - r1
        c2 = c1 - r1 - r2 + 6 * scale
        c3 = c2 - r2 - r3 + 4 * scale
        radii = (r1, r2, r3)
        weights = [r ** 3 for r in radii]
        total_weight = sum(weights) or 1.0
        snow_parts = [o.snow * w / total_weight for w in weights]
        ys = (c1 + r1, c2 + r2, c3 + r3)
        parts = []
        self.canvas.delete(o.tag)
        self.objects.pop(o.tag, None)
        for radius, y, snow in zip(radii, ys, snow_parts):
            self.obj_counter += 1
            ball = Obj()
            ball.tag = f"obj_{self.obj_counter}"
            ball.kind = "ball"
            ball.x, ball.y = o.x, y
            ball.r, ball.snow, ball.angle = radius, snow, 0.0
            ball.hid, ball.radii, ball.style = o.hid, None, None
            ball.material = "snow"
            ball.under = parts[-1].tag if parts else None
            ball.ledge, ball.lx = o.ledge, getattr(o, "lx", 0)
            self.objects[ball.tag] = ball
            parts.append(ball)
            self.draw_ball(ball)
        self.raise_layers()
        self.catcher_sig = None
        self.update_catcher()
        self.say("Сніговика розібрано на три окремі кулі.")

    def give_ledge_snow(self, L, x, amount):
        if not self.piles():
            return
        k = self.ledge_k(L, x)
        ks = [i for i in range(k - 6, k + 7) if 0 <= i < len(L.bins) and L.visible[i]]
        if not ks:
            self.give_snow(x, amount)
            return
        cap = max(6.0, self.depth * 1.2)
        for i in ks:
            L.bins[i] = min(cap, L.bins[i] + amount / len(ks))

    def give_snow(self, x, amount):
        if not self.piles():
            return
        c = self.col(x)
        cols = [i for i in range(c - 8, c + 9) if 0 <= i < self.ncols]
        for i in cols:
            if self.heap[i] < self.heap_cap[i]:
                self.heap[i] = min(self.H * 0.6, self.heap_cap[i],
                                   self.heap[i] + amount / len(cols))
        self.heap_dirty = True

    # ---------- елфи ставлять ялинку на панелі завдань ----------
    def toggle_elves(self):
        if self.elves_on.get():
            self.elf_timer = ELF_FIRST_DELAY
        else:
            self.remove_elf()

    def remove_elf(self):
        self.canvas.delete(ELF_TAG)
        self.canvas.delete(TREE_TAG)
        self.canvas.delete("elf_mask")
        self.elf = None
        self.elf_timer = ELF_PAUSE

    def start_elf(self):
        tree_x = random.uniform(ELF_MARGIN, self.W - ELF_MARGIN)
        from_left = tree_x < self.W / 2
        elves = []
        for i in range(2):
            if from_left:
                start, stand, out = -30 - 30 * i, tree_x - 40 - 18 * i, -40 - 30 * i
            else:
                start, stand, out = self.W + 30 + 30 * i, tree_x + 40 + 18 * i, self.W + 40 + 30 * i
            elves.append({"x": start, "tx": stand, "out": out})
        self.elf = {"x": tree_x, "base": self.surface(tree_x), "elves": elves,
                    "phase": "walk", "progress": 0, "stay": 0, "step": 0.0}

    @staticmethod
    def walk_elf(el, target):
        d = target - el["x"]
        if abs(d) <= ELF_SPEED:
            el["x"] = target
            return True
        el["x"] += math.copysign(ELF_SPEED, d)
        return False

    def step_elf(self):
        if not self.elves_on.get():
            return
        e = self.elf
        if e is None:
            self.elf_timer -= 1
            if self.elf_timer <= 0:
                self.start_elf()
            return
        dy = self.surface(e["x"]) - e["base"]
        if abs(dy) > 0.5:
            self.canvas.move(ELF_TAG, 0, dy)
            self.canvas.move(TREE_TAG, 0, dy)
            e["base"] += dy
        e["step"] += 0.25
        phase = e["phase"]
        if phase == "walk":
            arrived = [self.walk_elf(el, el["tx"]) for el in e["elves"]]
            if all(arrived):
                e["phase"] = "build"
        elif phase == "build":
            e["progress"] += 1
            if e["progress"] >= ELF_GROW:
                e["phase"] = "stay"
        elif phase == "stay":
            e["stay"] += 1
            if e["stay"] >= ELF_STAY:
                e["phase"] = "leave"
                for el in e["elves"]:
                    el["tx"] = el["out"]
        else:
            arrived = [self.walk_elf(el, el["tx"]) for el in e["elves"]]
            if all(arrived):
                self.remove_elf()
                return
        self.draw_elf_scene()

    def draw_elf_scene(self):
        e = self.elf
        cv = self.canvas
        base = e["base"]
        # Поки ялинка стоїть (≈45 с) нічого не рухається — delete+create ~25 об'єктів щокадру
        # були марними. Малюємо лише коли змінився відбиток сцени.
        wsig = tuple((l, t, r, b) for (_, l, t, r, b) in self.wins)   # вікна рухаються — перемальовуємо
        phase_ = e["phase"]
        sig = (phase_, base, e["x"], self.floor, wsig,
               e["progress"] if phase_ == "build" else None,
               round(e["step"], 3) if phase_ in ("walk", "build", "leave") else None,
               tuple(el["x"] for el in e["elves"]))
        if e.get("sig") == sig:
            cv.tag_raise(ELF_TAG)
            cv.tag_raise(TREE_TAG)
            cv.tag_raise("elf_mask", TREE_TAG if cv.find_withtag(TREE_TAG) else ELF_TAG)
            return
        e["sig"] = sig
        cv.delete(ELF_TAG)
        cv.delete(TREE_TAG)
        cv.delete("elf_mask")
        if e["phase"] != "walk":
            grow = min(1.0, max(0.05, e["progress"] / ELF_GROW))
            self.draw_tree(e["x"], base, grow, TREE_TAG)
        for i, el in enumerate(e["elves"]):
            tag = f"{ELF_TAG}_{i}"
            moving = el["x"] != el["tx"]
            facing = 1 if e["x"] > el["x"] else -1
            busy = moving or e["phase"] == "build"
            swing = math.sin(e["step"] * 3) * 4 if busy else 0.0
            self.draw_elf(el["x"], base, facing, swing, tag)
        cv.tag_raise(ELF_TAG)
        cv.tag_raise(TREE_TAG)
        self.occlude("elf_mask", (ELF_TAG, TREE_TAG), TREE_TAG if cv.find_withtag(TREE_TAG) else ELF_TAG)


    def draw_elf(self, x, y, d, swing, tag):
        """Ельф: ковпак із бубонцем, гострі вуха, каптан із паском, смугасті панчохи."""
        cv = self.canvas
        tg = (ELF_TAG, tag)
        k = 1.0                                             # було 1.45 — ельфи менші

        def X(o):
            return x + d * o * k

        def Y(o):
            return y + o * k

        sw = swing / 4.0                                    # −1..1
        for i, sg in enumerate((-1, 1)):                    # ноги в смугастих панчохах
            fx_, hip = sg * sw * 4.2, sg * 2.2
            lift = -max(0.0, sg * sw) * 1.6
            cv.create_line(X(hip), Y(-8), X(hip + fx_), Y(-1.5 + lift), fill="#f4f4f4",
                           width=max(2, int(2.6 * k)), tags=tg)
            mx, my = (hip + hip + fx_) / 2, (-8 - 1.5 + lift) / 2
            cv.create_line(X(mx - fx_ * 0.12), Y(my - 0.9), X(mx + fx_ * 0.12), Y(my + 0.9),
                           fill="#d62828", width=max(2, int(2.6 * k)), tags=tg)
            bx_ = hip + fx_
            cv.create_polygon(X(bx_ - 2), Y(-2.6 + lift), X(bx_ + 3.4), Y(-2.2 + lift),
                              X(bx_ + 6.2), Y(-4.2 + lift), X(bx_ + 4.6), Y(0.2 + lift),
                              X(bx_ - 2.2), Y(0.2 + lift), fill="#5a3418", outline="#3a2010",
                              tags=tg)
        # рука позаду
        cv.create_line(X(-2.5), Y(-16), X(-5.5 - sw * 2.4), Y(-10.5), fill="#18662f",
                       width=max(2, int(2.6 * k)), capstyle="round", tags=tg)
        # каптан
        cv.create_polygon(X(-5.2), Y(-7), X(-4.4), Y(-18.5), X(4.4), Y(-18.5), X(5.6), Y(-7),
                          X(3.2), Y(-5.6), X(0), Y(-7.2), X(-3.2), Y(-5.6),
                          fill="#249a48", outline="#17642f", tags=tg)
        cv.create_polygon(X(1.2), Y(-18.5), X(4.4), Y(-18.5), X(5.6), Y(-7), X(3.2), Y(-5.6),
                          X(2), Y(-6.6), fill="#1b7a38", outline="", tags=tg)
        cv.create_rectangle(X(-5), Y(-12), X(5.2), Y(-10), fill="#2b2118", outline="", tags=tg)
        cv.create_rectangle(X(-1.3), Y(-12.5), X(1.5), Y(-9.5), fill="#ffd166",
                            outline="#b8862b", tags=tg)
        for cx in (-3.4, -1.1, 1.2, 3.5):                   # зубчастий комірець
            cv.create_polygon(X(cx - 1.5), Y(-18.8), X(cx + 1.5), Y(-18.8), X(cx), Y(-16),
                              fill="#e63946", outline="", tags=tg)
        # рука попереду з рукавичкою
        cv.create_line(X(2.5), Y(-16), X(6.2 + sw * 2.4), Y(-11), fill="#249a48",
                       width=max(2, int(2.8 * k)), capstyle="round", tags=tg)
        cv.create_oval(X(6.2 + sw * 2.4) - 1.7 * k, Y(-11) - 1.7 * k, X(6.2 + sw * 2.4) + 1.7 * k,
                       Y(-11) + 1.7 * k, fill="#f7d7b0", outline="#c99b6b", tags=tg)
        # голова
        cv.create_polygon(X(-3), Y(-24.5), X(-8), Y(-27.5), X(-3.4), Y(-21.6),
                          fill="#f1c27d", outline="#c99454", tags=tg)       # гостре вухо
        cv.create_oval(X(-4.6) if d > 0 else X(4.6), Y(-28), X(4.6) if d > 0 else X(-4.6), Y(-18.6),
                       fill="#f7d3a0", outline="#c99454", tags=tg)
        cv.create_oval(X(2.0) - 1.0 * k, Y(-22.9) - 1.2 * k, X(2.0) + 1.0 * k, Y(-22.9) + 1.2 * k,
                       fill="#20222c", outline="", tags=tg)
        cv.create_oval(X(4.5) - 1.1 * k, Y(-21.6) - 0.9 * k, X(4.5) + 1.1 * k, Y(-21.6) + 0.9 * k,
                       fill="#f0a57a", outline="", tags=tg)                 # ніс
        cv.create_oval(X(0.6) - 1.3 * k, Y(-20.9) - 0.8 * k, X(0.6) + 1.3 * k, Y(-20.9) + 0.8 * k,
                       fill="#ffb3b3", outline="", tags=tg)                 # рум'янець
        cv.create_line(X(2.0), Y(-19.7), X(3.6), Y(-19.9), fill="#8a4a2f", tags=tg)
        # ковпак: загнутий кінчик і бубонець
        cv.create_polygon(X(-5.2), Y(-25.4), X(5.2), Y(-25.4), X(3.2), Y(-31), X(-1.5), Y(-36),
                          X(-8.5), Y(-36.5), X(-4), Y(-32.5), fill="#e63946", outline="#a81d2a",
                          tags=tg)
        cv.create_polygon(X(-3.6), Y(-26), X(0), Y(-26), X(-1), Y(-33), X(-3.2), Y(-31.6),
                          fill="#f26a72", outline="", tags=tg)
        cv.create_rectangle(X(-5.6), Y(-26.6), X(5.6), Y(-24.4), fill="#ffffff",
                            outline="#c9d6e6", tags=tg)
        cv.create_oval(X(-9.2) - 2 * k, Y(-36.6) - 2 * k, X(-9.2) + 2 * k, Y(-36.6) + 2 * k,
                       fill="#ffd166", outline="#b8862b", tags=tg)

    def spawn_chunk(self, x, y, vx, vy, amount, r, soft=False):
        if len(self.chunks) >= MAX_CHUNKS:
            return
        ch = Chunk()
        ch.x, ch.y, ch.vx, ch.vy, ch.amount = x, y, vx, vy, amount
        ch.soft = soft
        ch.r = r
        ch.item = self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=self.pc(),
                                          outline="" if soft else self.pe(), tags="chunk")
        self.chunks.append(ch)

    def try_throw(self, group):
        """Різко відпущена куля летить до екрана й розбивається об нього."""
        o = group[0]
        if o.kind != "ball" or len(self._trail) < 2:
            return False
        t1, x1, y1 = self._trail[-1]
        if time.perf_counter() - t1 > 0.07:
            return False                      # перед відпусканням рука зупинилась
        t0, x0, y0 = next((q for q in self._trail if t1 - q[0] <= 0.11), self._trail[0])
        dt = t1 - t0
        if dt < 0.015:
            return False
        vx, vy = (x1 - x0) / dt, (y1 - y0) / dt
        sp = math.hypot(vx, vy)
        if sp < THROW_SPEED:
            return False
        cx, cy, r, snow = o.x, o.y - o.r, o.r, o.snow
        o.snow = 0
        self.remove_object(o)
        dist = max(160, min(900, sp * 0.35))
        ex = min(self.W - 50, max(50, cx + vx / sp * dist))
        ey = min(self.floor - 50, max(50, cy + vy / sp * dist))
        self.obj_counter += 1
        self.flights.append(dict(x0=cx, y0=cy, x1=ex, y1=ey, r=r, t=0, n=11, snow=snow,
                                 tag=f"flight_{self.obj_counter}"))
        return True

    def step_throw(self):
        cv = self.canvas
        if self.flights:
            alive = []
            for fl in self.flights:
                fl["t"] += 1
                k = fl["t"] / fl["n"]
                cv.delete(fl["tag"])
                if k >= 1:
                    self.make_splat(fl["x1"], fl["y1"], max(16, min(90, fl["r"] * 2.1)), fl["snow"])
                    continue
                tg = (fl["tag"], "flight")
                for j in (3, 2, 1):                       # шлейф
                    kk = max(0.0, k - j * 0.08)
                    px = fl["x0"] + (fl["x1"] - fl["x0"]) * kk
                    py = fl["y0"] + (fl["y1"] - fl["y0"]) * kk
                    rr = fl["r"] * (1 + 1.4 * kk) * (1 - j * 0.12)
                    cv.create_oval(px - rr, py - rr, px + rr, py + rr, fill=self.pc(),
                                   outline="", stipple="gray25", tags=tg)
                px = fl["x0"] + (fl["x1"] - fl["x0"]) * k
                py = fl["y0"] + (fl["y1"] - fl["y0"]) * k
                rr = fl["r"] * (1 + 1.4 * k)
                cv.create_oval(px - rr, py - rr, px + rr, py + rr, fill=self.pc(),
                               outline=self.pe(), width=2, tags=tg)
                alive.append(fl)
            self.flights = alive
            self.raise_layers()
        if self.splats:
            alive = []
            for sp in self.splats:
                sp["age"] += 1
                a = sp["age"]
                if a >= SPLAT_LIFE:
                    cv.delete(sp["tag"])
                    continue
                for dr in sp["drips"]:
                    if dr["len"] < dr["max"]:
                        dr["len"] += 0.1 + 0.45 * (1 - a / SPLAT_LIFE)
                        cv.coords(dr["item"], dr["x"], dr["y"], dr["x"], dr["y"] + dr["len"])
                stage = 2 if a >= SPLAT_LIFE - 20 else 1 if a >= SPLAT_LIFE - 45 else 0
                if stage != sp["stage"]:
                    sp["stage"] = stage
                    cv.itemconfigure(sp["tag"], stipple=("gray50", "gray25")[stage - 1])
                alive.append(sp)
            self.splats = alive

    def make_splat(self, x, y, R, snow):
        """Куля розбилась об екран: тріщини, сніг на склі, краплі й бризки."""
        cv = self.canvas
        self.obj_counter += 1
        tag = f"splat_{self.obj_counter}"
        tg = (tag, "splat")
        fill, edge = self.pc(), self.pe()

        def crack(cx, cy, ang, length, w, depth=0):
            pts = [cx, cy]
            px, py, a = cx, cy, ang
            segs = random.randint(4, 6)
            for i in range(segs):
                a += random.uniform(-0.38, 0.38)
                st = length / segs * random.uniform(0.7, 1.3)
                px += math.cos(a) * st
                py += math.sin(a) * st
                pts += [px, py]
                if depth < 1 and i in (1, 2) and random.random() < 0.55:
                    crack(px, py, a + random.choice((-1, 1)) * random.uniform(0.5, 1.0),
                          length * 0.4, w, depth + 1)
            cv.create_line(*pts, fill="#27384a", width=w + 2, tags=tg)
            cv.create_line(*pts, fill="#eaf5ff", width=w, tags=tg)

        n = random.randint(8, 10)
        for i in range(n):
            crack(x, y, i * math.tau / n + random.uniform(-0.2, 0.2),
                  R * random.uniform(2.1, 3.6), 2)
        pts = []
        m = 16
        for i in range(m):
            a = i * math.tau / m + random.uniform(-0.08, 0.08)
            rad = R * (random.uniform(0.85, 1.15) if i % 2 == 0 else random.uniform(1.25, 1.7))
            pts += [x + math.cos(a) * rad, y + math.sin(a) * rad]
        cv.create_polygon(*pts, fill=fill, outline=edge, width=2, tags=tg)
        cv.create_oval(x - R * 0.55, y - R * 0.55, x + R * 0.55, y + R * 0.55,
                       fill="#ffffff", outline="", tags=tg)
        for _ in range(14):
            a = random.uniform(0, math.tau)
            d = R * random.uniform(1.5, 3.0)
            r = random.uniform(2, 5)
            cv.create_oval(x + math.cos(a) * d - r, y + math.sin(a) * d - r,
                           x + math.cos(a) * d + r, y + math.sin(a) * d + r,
                           fill=fill, outline=edge, tags=tg)
        drips = []
        for _ in range(3):
            dx = x + random.uniform(-R * 0.6, R * 0.6)
            y0 = y + R * 0.7
            item = cv.create_line(dx, y0, dx, y0 + 1, width=random.uniform(4, 7),
                                  capstyle="round", fill=fill, tags=tg)
            drips.append(dict(x=dx, y=y0, len=1.0, max=R * random.uniform(0.8, 1.6), item=item))
        self.splats.append(dict(tag=tag, age=0, stage=0, drips=drips))
        for _ in range(16):
            self.spawn_chunk(x, y, random.uniform(-7, 7), random.uniform(-9, 3),
                             0.6, random.uniform(2, 5))
        self.raise_layers()

    # ---------- снігоприбиральна машина ----------
    def toggle_plow(self):
        if self.plow_on.get():
            self.plow_timer = 20
        else:
            self.canvas.delete(PLOW_TAG)
            self.plow = None

    def call_plow(self):
        self.plow_on.set(True)
        if self.plow is None:
            self.plow_timer = 0
        self.say("Снігоприбиральна машина виїжджає!")

    def step_plow(self):
        if not self.plow_on.get():
            if self.plow is not None:
                self.toggle_plow()
            return
        pl = self.plow
        if pl is None:
            self.plow_timer -= 1
            if self.plow_timer <= 0:
                d = random.choice((-1, 1))
                self.plow = {"x": -150.0 if d > 0 else self.W + 150.0, "dir": d}
            return
        d = pl["dir"]
        pl["x"] += d * PLOW_SPEED
        bx = pl["x"] + d * 86
        # відвал зрізає все від заднього краю машини до краю щита: так прибрана смуга
        # не має «зубців», які settle_heap потім знову засипав би з країв
        x_lo, x_hi = sorted((pl["x"] - d * 66, bx + d * 12))
        c0, c1 = self.col(max(0, x_lo)), self.col(min(self.W - 1, x_hi))
        moved = 0.0
        if x_hi >= 0 and x_lo < self.W:
            for i in range(c0, c1 + 1):
                if self.heap[i] > 0.0:
                    moved += self.heap[i]
                    self.heap[i] = 0.0
            if moved > 0.05:
                self.heap_dirty = True       # кучугуру перемалюємо в цьому ж кадрі
        if pl["x"] < -150 or pl["x"] > self.W + 150:
            self.canvas.delete(PLOW_TAG)
            self.plow = None
            self.plow_timer = PLOW_PAUSE
            return
        # машину повністю перемальовуємо раз на 3 кадри (мигалки, дим, колеса);
        # між ними просто зсуваємо вже намальовані об'єкти
        if "drawn" not in pl or self.frame % 3 == 0 or pl.get("fl") != self.floor:
            self.draw_plow()
            pl["drawn"], pl["fl"] = pl["x"], self.floor
            self.plow_visibility(fresh=True)
        else:
            self.canvas.move(PLOW_TAG, pl["x"] - pl["drawn"], 0)
            pl["drawn"] = pl["x"]
            self.plow_visibility()

    def plow_visibility(self, fresh=False):
        pl = self.plow
        x, d, y = pl["x"], pl["dir"], self.floor
        # дим над трубою сягає ~90 px, промінь фари — до +92, відвал — до +98
        h = self.box_under_window(x - d * 70, y - 90, x + d * 100, y)
        if fresh:
            if h:
                self.canvas.itemconfigure(PLOW_TAG, state="hidden")
        elif h != pl.get("hid"):
            self.canvas.itemconfigure(PLOW_TAG, state="hidden" if h else "normal")
        pl["hid"] = h

    def draw_plow(self):
        pl = self.plow
        cv = self.canvas
        cv.delete(PLOW_TAG)
        x, d, y = pl["x"], pl["dir"], self.floor
        tg = (PLOW_TAG,)
        hm = self.hxmix
        fr = self.frame

        def X(o):
            return x + d * o

        def poly(pts, fill, outline="", w=1, smooth=False, stipple=""):
            fl = []
            for ox, oy in pts:
                fl += [X(ox), y + oy]
            kw = {"stipple": stipple} if stipple else {}
            cv.create_polygon(*fl, fill=fill, outline=outline, width=w, smooth=smooth,
                              tags=tg, **kw)

        def rect(x0, y0, x1, y1, fill, outline=""):
            cv.create_rectangle(X(x0), y + y0, X(x1), y + y1, fill=fill, outline=outline, tags=tg)

        def line(x0, y0, x1, y1, fill, w=1):
            cv.create_line(X(x0), y + y0, X(x1), y + y1, fill=fill, width=w, tags=tg)

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(X(cx) - rx, y + cy - ry, X(cx) + rx, y + cy + ry, fill=fill,
                           outline=outline, tags=tg)

        steel, steel_d, ink = "#8b95a1", "#4a525c", "#1d1f24"
        yel, yel_d, yel_l = "#ffb703", "#a87100", "#ffd45c"
        org, org_d = "#f2800f", "#9b4f00"

        # дим з труби
        if (fr // 2) % 2 == 0:
            for k in range(3):
                oy = -66 - ((fr * 0.9 + k * 7) % 21)
                oval(-5 - k * 1.5, oy, 3 + k * 0.8, 3 + k * 0.8, hm("#cdd5de", "#6b7480", k * 0.3))
        rect(-6, -62, -3, -42, steel, steel_d)

        # рама, задній кузов із сіллю
        rect(-66, -24, 50, -13, "#2b2f36")
        poly([(-66, -24), (-66, -54), (-14, -54), (-8, -24)], org, org_d, 2)
        poly([(-62, -50), (-18, -50), (-14, -42), (-62, -42)], hm(org, "#ffffff", 0.28))
        for k in range(5):
            line(-60 + k * 9.5, -52, -58 + k * 9.5, -26, org_d, 1)
        poly([(-64, -54), (-48, -62), (-30, -63), (-16, -54)], "#eef4fb", "#aab6c4", 1, True)
        poly([(-58, -56), (-44, -61), (-32, -61.5)], "#ffffff")
        rect(-68, -46, -65, -38, "#d62828")                          # задній ліхтар
        rect(-68, -36, -65, -32, "#ffb703")
        # кабіна: підсвічений жовтий корпус, скло з відблиском, двері, дзеркало
        poly([(-6, -24), (-6, -60), (22, -60), (33, -43), (42, -41), (42, -24)],
             yel, yel_d, 2, False)
        poly([(-6, -60), (22, -60), (24, -57), (-6, -57)], yel_l)
        poly([(-2, -56), (21, -56), (29, -43), (-2, -43)], "#9ccdf0", "#5b7f9b", 1)
        poly([(2, -55), (10, -55), (-1, -44), (-2, -44), (-2, -50)], "#d9efff")
        line(10, -42, 10, -26, yel_d, 1)
        rect(12, -38, 18, -36, steel_d)
        rect(28, -46, 32, -42, ink)                                  # дзеркало
        line(24, -43, 29, -44, steel_d, 1)
        # капот, ґрати, фара з променем, бампер
        poly([(33, -42), (56, -38), (58, -26), (33, -24)], yel, yel_d, 2, True)
        poly([(34, -39), (54, -36), (55, -32), (34, -31)], yel_l)
        rect(55, -37, 59, -25, "#2b2f36", ink)
        for k in range(4):
            line(55, -35 + k * 3, 59, -35 + k * 3, steel, 1)
        poly([(59, -31), (92, -38), (92, -22)], "#fff6c0", "", 1, stipple="gray12")
        oval(57, -31, 3.4, 3.4, "#fff6c0", "#a8860b")
        oval(56, -32, 1.2, 1.2, "#ffffff")
        rect(54, -23, 66, -17, steel, steel_d)
        # мигалки на даху
        blink = (fr // 6) % 2
        c1, c2 = ("#ff9500", "#7a3d00") if blink else ("#7a3d00", "#ff9500")
        rect(4, -64, 20, -60, "#2b2f36")
        oval(8, -65, 4.4, 3.8, c1, "#222")
        oval(16, -65, 4.4, 3.8, c2, "#222")
        # відвал: гідравлічні штанги, зігнутий щит із шевронами, скребок
        line(52, -20, 78, -12, steel_d, 5)
        line(52, -28, 76, -26, steel, 3)
        poly([(70, -52), (84, -48), (96, -34), (96, -4), (80, -1), (70, -4)],
             "#ff8c1a", "#9b4f00", 2, True)
        poly([(72, -48), (84, -45), (93, -33), (93, -22), (76, -20), (72, -24)],
             "#ffb050", "", 1, True)
        for k in range(4):                                          # чорні шеврони на щиті
            poly([(72, -10 - k * 9), (96, -4 - k * 9), (96, -1 - k * 9), (72, -7 - k * 9)],
                 "#2b2f36")
        line(80, -50, 96, -34, "#ffd9a0", 2)
        line(78, -2, 98, -2, "#3c434b", 4)                           # скребок
        line(82, -4, 98, -4, "#aab6c4", 1)
        # колеса: шина, диск, болти, що крутяться
        for off, rr in ((-48, 13), (-20, 13), (34, 14)):
            oval(off, -rr, rr, rr, ink)
            oval(off, -rr, rr * 0.62, rr * 0.62, "#aab2bc", "#6b7480")
            oval(off, -rr, 2.6, 2.6, "#444b54")
            ang = pl["x"] * d / rr
            for k in range(5):
                a2 = ang + k * math.tau / 5
                oval(off + math.cos(a2) * rr * 0.42 * 1.0, -rr + math.sin(a2) * rr * 0.42,
                     1.3, 1.3, "#2b2f36")
        rect(-66, -17, -62, -4, "#14161a")                           # бризковик

    # ---------- лисиця-снігоприбиральник ----------
    def toggle_fox(self):
        if self.fox_on.get():
            self.fox = None
            self.fox_timer = 0
        else:
            self.canvas.delete(FOX_TAG)
            self.canvas.delete("fox_mask")
            self.fox = None

    def pointer_xy(self):
        try:
            return (self.canvas.winfo_pointerx() - self.canvas.winfo_rootx(),
                    self.canvas.winfo_pointery() - self.canvas.winfo_rooty())
        except tk.TclError:
            return None

    def fox_platform(self, x, y0, y1):
        """Найвища поверхня під лисицею в точці x: земля або верх вікна, яку перетинає
        ступня, що опускається з y0 до y1."""
        best = None
        sf = self.surface(x)
        if y0 <= sf + 1 and y1 >= sf:
            best = sf
        use_ledge = self.ledges_on()
        for idx, (hwnd, l, t_, r, b_) in enumerate(self.wins):
            if t_ <= 30 or t_ >= self.floor - 40 or r - l >= self.W * 2 or not (l + 4 <= x < r - 4):
                continue
            L = self.ledges.get(hwnd) if use_ledge else None
            top = t_ - (L.bins[self.ledge_k(L, x)] if L else 0.0)
            if best is not None and top >= best:
                continue
            if not (y0 <= top + 1 and y1 >= top):
                continue
            if any(al <= x < ar and at <= t_ - 3 < ab
                   for (_, al, at, ar, ab) in self.wins[:idx]):
                continue                                  # вікно перекрите іншим
            best = top
        return best

    def step_fox(self):
        if not self.fox_on.get():
            if self.fox is not None:
                self.toggle_fox()
            return
        p = self.pointer_xy()
        if p is None:
            return
        px, py = p
        G = 1.05
        fx = self.fox
        if fx is None:
            side = -1 if px < self.W / 2 else 1          # вибігає з протилежного краю
            x0 = -110.0 if side < 0 else self.W + 110.0
            fx = self.fox = {"x": x0, "y": float(self.floor), "vx": 0.0, "vy": 0.0,
                             "dir": 1 if side < 0 else -1, "ph": 0.0, "air": False,
                             "cool": 0, "v": 0.0}
        # курсор довго не рухається — лисиця засинає (і менше навантажує ЦП)
        now_m = time.monotonic()
        q = (px // 4, py // 4)
        if q != getattr(self, "_ptr_q", None):
            self._ptr_q, self._ptr_t = q, now_m
        sleepy = now_m - getattr(self, "_ptr_t", now_m) > FOX_SLEEP_AFTER
        tx = fx["x"] if sleepy else min(max(px, 40), self.W - 40)
        dx = tx - fx["x"]
        dist = abs(dx)
        if dist > 70:
            want = (1 if dx > 0 else -1) * min(FOX_SPEED, 2.0 + dist * 0.045)
            fx["dir"] = 1 if dx > 0 else -1
        else:
            want = 0.0
            if dist > 12:
                fx["dir"] = 1 if dx > 0 else -1
        fx["vx"] += (want - fx["vx"]) * (0.06 if fx["air"] else 0.18)
        if abs(fx["vx"]) < 0.05:
            fx["vx"] = 0.0
        fx["cool"] = max(0, fx["cool"] - 1)

        if not fx["air"]:
            fx["x"] += fx["vx"]
            ny = self.fox_platform(fx["x"], fx["y"] - 10, fx["y"] + 10)
            if ny is None:                                # зійшла з краю — падає
                fx["air"] = True
                fx["vy"] = 0.0
            else:
                fx["y"] += (ny - fx["y"]) * 0.5
                # курсор високо — стрибає на вікна
                if fx["cool"] == 0 and not sleepy and py < fx["y"] - 70 and dist < 700:
                    h = fx["y"] - py + 40
                    fx["vy"] = -min(33.0, max(12.0, math.sqrt(2 * G * h)))
                    fx["air"] = True
                    fx["cool"] = 22
        if fx["air"]:
            prev = fx["y"]
            fx["vy"] += G
            fx["y"] += fx["vy"]
            fx["x"] += fx["vx"]
            if fx["vy"] > 0:
                s = self.fox_platform(fx["x"], prev, fx["y"])
                if s is not None:
                    fx["y"], fx["vy"], fx["air"] = s, 0.0, False
            if fx["y"] < 70:
                fx["y"], fx["vy"] = 70.0, max(fx["vy"], 0.0)
            if fx["y"] > self.floor + 60:                 # страховка
                fx["y"], fx["vy"], fx["air"] = float(self.floor), 0.0, False
        fx["x"] = min(max(fx["x"], -140.0), self.W + 140.0)
        sp = abs(fx["vx"])
        fx["v"] = 6.0 if fx["air"] else sp
        fx["ph"] = (math.pi / 2 + max(-0.5, min(0.5, fx["vy"] * 0.04))) if fx["air"] \
            else fx["ph"] + sp * 0.16

        # відвал попереду: зрізає сніг із землі чи з вікна й жбурляє його
        d = fx["dir"]
        bx = fx["x"] + d * 78 * FOX_S
        moved = 0.0
        if not fx["air"] and sp > 0.8 and 0 <= bx < self.W:
            if abs(fx["y"] - self.surface(bx)) < 14:
                c = self.col(bx)
                for i in range(c - 5, c + 6):
                    if 0 <= i < self.ncols:
                        moved += self.heap[i]
                        self.heap[i] = 0.0
                if moved > 0.5:
                    self.heap_dirty = True
            elif self.ledges_on():
                for L in self.ledges.values():
                    if L.left <= bx < L.right:
                        k = self.ledge_k(L, bx)
                        if abs(L.top - L.bins[k] - fx["y"]) < 16:
                            for i in range(max(0, k - 5), min(len(L.bins), k + 6)):
                                moved += L.bins[i]
                                L.bins[i] = 0.0
                            break
            if moved > 1:
                n = 2 if moved > 6 else 1
                for _ in range(n):
                    self.spawn_chunk(bx, fx["y"] - 8, d * random.uniform(1.5, 5),
                                     -random.uniform(3, 8), moved * 0.8 / n,
                                     random.uniform(1.6, 3.2), soft=True)
        fx["sleep"] = bool(sleepy and not fx["air"] and abs(fx["vx"]) < 0.3)
        if (not fx["air"] and fx["vx"] == 0.0 and self.frame % 2 and not fx["sleep"]
                and self.canvas.find_withtag(FOX_TAG)):
            # стоїть на місці — досить малювати через кадр
            self.canvas.tag_raise(FOX_TAG)
            self.occlude("fox_mask", FOX_TAG, FOX_TAG, top_pad=10, grid=32)
        else:
            self.draw_fox(px, py)

    def draw_fox(self, px, py):
        fx = self.fox
        cv = self.canvas
        cv.delete(FOX_TAG)
        tg = (FOX_TAG,)
        s = FOX_S
        d = fx["dir"]
        run = min(1.0, fx["v"] / 5.0)
        ph = fx["ph"]
        air = fx["air"]
        g = fx["y"]                                    # лінія землі під лапами
        bob = abs(math.sin(ph)) * 3.2 * run + math.sin(self.frame * 0.09) * 0.5 * (1 - run)
        b = g - (bob + 5) * s                          # тіло на ногах, трохи підстрибує
        x = fx["x"]
        fur, fur_d, fur_l = "#ee7a1c", "#c4580f", "#f9a24a"
        cream, sock, ink, edge = "#fff3e0", "#3b2a24", "#1c1614", "#a8460b"

        def B(ox, oy):
            return (x + d * ox * s, b + oy * s)

        def G(ox, oy):
            return (x + d * ox * s, g + oy * s)

        def flat(pts):
            return [c for p in pts for c in p]

        def poly(pts, fill, outline="", smooth=False, w=1):
            cv.create_polygon(*flat(pts), fill=fill, outline=outline, width=w,
                              smooth=smooth, tags=tg)

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(cx - rx * s, cy - ry * s, cx + rx * s, cy + ry * s, fill=fill,
                           outline=outline, tags=tg)

        def leg(hip, ph_off, col, col_low, far=False):
            sw = math.sin(ph + ph_off) * 10 * run
            lift = max(0.0, math.cos(ph + ph_off)) * 6 * run
            hp = B(*hip)
            foot = G(hip[0] + sw + (2 if far else 0), -lift)
            knee = ((hp[0] + foot[0]) / 2 + d * 2.5 * s, (hp[1] + foot[1]) / 2 - 1)
            cv.create_line(hp[0], hp[1], knee[0], knee[1], foot[0], foot[1] - 3 * s, smooth=True,
                           fill=col, width=5.2 * s, capstyle="round", tags=tg)
            mid = ((knee[0] + foot[0]) / 2, (knee[1] + foot[1]) / 2)
            cv.create_line(mid[0], mid[1], foot[0], foot[1] - 2.5 * s, fill=col_low,
                           width=4.6 * s, capstyle="round", tags=tg)
            oval(foot[0] - d * 0 + d * 1.6 * s, foot[1] - 1.8 * s, 3.8, 2.4, col_low)

        # далекі лапи (за тілом)
        leg((-17, -17), math.pi, fur_d, "#241915", far=True)
        leg((19, -17), 0.0, fur_d, "#241915", far=True)

        # хвіст: пухнастий, з білим кінчиком, виляє
        tw = math.sin(self.frame * 0.27) * (1 - run) * 4 + math.sin(ph * 2) * 1.5 * run
        up = -5 * run
        tail = [B(-24, -26), B(-34, -35 + up), B(-48, -40 + up * 1.3 + tw * 0.4),
                B(-63, -40 + up * 1.4 + tw * 0.8), B(-76, -33 + tw), B(-77, -24 + tw),
                B(-66, -15 + tw * 0.7), B(-50, -13 + tw * 0.3), B(-34, -15), B(-25, -19)]
        poly(tail, fur, edge, True, 1.5)
        poly([B(-38, -33 + up), B(-52, -37 + up + tw * 0.3), B(-66, -37 + tw * 0.7),
              B(-52, -31 + tw * 0.2), B(-38, -28)], fur_l, "", True)
        poly([B(-64, -39.5 + up * 1.4 + tw * 0.8), B(-77, -33 + tw), B(-77.5, -24 + tw),
              B(-66, -15.5 + tw * 0.7), B(-62, -22 + tw * 0.6), B(-61, -32 + tw * 0.8)],
             cream, "", True)

        # тіло, світліший хребет, кремове черево та груди
        body = [B(-27, -27), B(-14, -36), B(6, -37), B(22, -33), B(30, -24), B(26, -14),
                B(10, -10), B(-8, -10.5), B(-22, -13), B(-30, -20)]
        poly(body, fur, edge, True, 1.5)
        poly([B(-20, -33), B(-4, -37), B(14, -36), B(4, -33), B(-12, -32)], fur_l, "", True)
        poly([B(-16, -12.5), B(4, -10.4), B(22, -14), B(27, -21), B(18, -17), B(0, -14.5)],
             cream, "", True)
        # шлея
        cv.create_line(*B(8, -36), *B(14, -18), *B(14, -11), fill="#5b3a29", width=3 * s,
                       smooth=True, tags=tg)

        # близькі лапи
        leg((-19, -17), 0.0, fur, sock)
        leg((17, -17), math.pi, fur, sock)

        # голова
        hy = -3.0 * min(1.0, max(0.0, (self.floor - 160 - py) / 80)) * (1 - run) + 1.2 * run

        def H(ox, oy):
            return B(ox, oy + hy)
        poly([H(24, -29), H(30, -42), H(38, -47), H(47, -42), H(48, -32), H(40, -26)],
             fur, edge, True, 1.5)
        # далеке вухо, ближнє вухо
        tw2 = math.sin(self.frame * 0.13) * 1.2
        poly([H(29, -43), H(30, -58 + tw2), H(39, -46)], fur_d, edge, False, 1)
        poly([H(36, -46), H(42, -62 + tw2), H(48, -43)], fur, edge, False, 1.5)
        poly([H(39, -47), H(42.5, -57 + tw2), H(45, -45)], "#3b2a24", "", False)
        # морда
        poly([H(41, -41), H(52, -37), H(60, -33.5), H(60, -31.5), H(52, -29.5), H(41, -28)],
             fur, edge, True, 1.2)
        poly([H(42, -33), H(54, -31.5), H(52, -28.2), H(44, -26.5), H(37, -27)],
             cream, "", True)
        poly([H(30, -34), H(40, -31), H(36, -26), H(29, -28)], cream, "", True)
        oval(*H(60.3, -34.5), 2.8, 2.3, ink)
        oval(*H(59.6, -35.2), 0.9, 0.7, "#8a8a92")
        # око з блиском (іноді кліпає)
        if (self.frame // 3) % 70 == 0:
            cv.create_line(*H(40.5, -39), *H(45, -39.5), fill=ink, width=1.6 * s, tags=tg)
        else:
            oval(*H(43, -39.2), 2.1, 2.6, ink)
            oval(*H(43.6, -40.2), 0.8, 0.9, "#ffffff")
        cv.create_line(*H(40, -43), *H(46, -43.8), fill=fur_d, width=1.4 * s, tags=tg)
        for k in (-1, 1):                                  # вуса
            cv.create_line(*H(52, -32), *H(61, -32 + k * 3), fill=cream, width=1, tags=tg)

        # навісний відвал: рама від грудей, жовтий щит зі скребком
        steel, blade, blade_l, blade_d = "#6b7480", "#ffc21a", "#ffe07a", "#b88200"
        cv.create_line(*B(24, -16), *B(52, -12), *B(72, -9), fill=steel, width=3.2 * s,
                       tags=tg)
        cv.create_line(*B(24, -20), *B(54, -22), *B(74, -19), fill=steel, width=2.4 * s,
                       tags=tg)
        tilt = 3 * run
        poly([B(66, -31), B(80 + tilt, -27), B(86 + tilt, -2), B(72, -3.5)], blade, blade_d,
             True, 1.8)
        poly([B(70, -29), B(78, -26.5), B(83, -8), B(75, -9.5)], blade_l, "", True)
        cv.create_line(*B(72, -2.2), *B(86 + tilt, -1), fill="#3c434b", width=3 * s,
                       capstyle="round", tags=tg)
        for k in range(3):
            oval(*B(76 + k * 3.4, -22 + k * 5), 0.8, 0.8, blade_d)
        # маячок на шлеї
        lamp = "#ff9500" if (self.frame // 6) % 2 else "#ff3b30"
        cv.create_rectangle(*B(1, -38), *B(5, -41), fill="#4a4f57", outline="", tags=tg)
        oval(*B(3, -43), 3.4, 3.4, lamp, "#8a2a00")
        oval(*B(2.2, -44), 1.1, 1.1, "#fff6c0")
        if fx.get("sleep"):                                   # сплячка: літають «z»
            up = (self.frame // 3) % 14
            for k, ch in enumerate(("z", "Z", "Z")):
                zy = g - (62 + k * 16) * s - up * (1 + 0.3 * k)
                cv.create_text(fx["x"] + d * (34 + k * 9) * s, zy, text=ch, fill="#cfe3ff",
                               font=("Segoe UI", int((8 + 3 * k) * s), "bold italic"), tags=tg)
        # лисиця на задньому плані: вікна закривають її, але вона не зникає
        self.occlude("fox_mask", FOX_TAG, FOX_TAG, top_pad=10, grid=32)

    def pick_theme(self):
        self.on_theme()

    def new_style(self):
        return dict(hat=self.sm_hat.get(), scarf=self.sm_scarf.get(), extra=self.sm_extra.get())

    def restyle_snowmen(self):
        for o in self.objects.values():
            if o.kind == "snowman":
                o.style = self.new_style()
                self.redraw_snowman(o)

    def redraw_snowman(self, o):
        if self.objects.get(o.tag) is not o:
            return                               # сніговика вже розібрали
        self.canvas.delete(o.tag)
        self.draw_snowman(o.x, o.y, o.radii, o.tag, getattr(o, "style", None))
        if getattr(o, "hid", False):
            self.canvas.itemconfigure(o.tag, state="hidden")
        self.raise_layers()

    def dress_click(self, o):
        st = getattr(o, "style", None) or self.new_style()
        i = HATS.index(st["hat"]) if st.get("hat") in HATS else 0
        st["hat"] = HATS[(i + 1) % len(HATS)]
        o.style = st
        self.redraw_snowman(o)
        self.say("Новий капелюх! Клацніть ще раз — зміниться знову.")

    @staticmethod
    def hxmix(a, b, t):
        """Суміш двох кольорів '#rrggbb' (t=0 → a, t=1 → b)."""
        ra, ga, ba = int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)
        rb, gb, bb = int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16)
        return "#%02x%02x%02x" % (int(ra + (rb - ra) * t), int(ga + (gb - ga) * t),
                                  int(ba + (bb - ba) * t))

    def snow_sphere(self, cv, tg, cx, cy, r, seed=0, base="#ffffff", edge="#8fa4cb",
                    angle=0.0):
        """Об'ємна снігова куля: холодна тінь, світло зверху-ліворуч, відблиск знизу, фактура."""
        lit = base
        deep = self.hxmix(base, "#5470ab", 0.42)
        mid = self.hxmix(deep, base, 0.6)
        bounce = self.hxmix(deep, base, 0.4)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=deep, outline=edge,
                       width=2, tags=tg)
        # відблиск від землі — світла смуга внизу-праворуч
        cv.create_arc(cx - r * 0.84, cy - r * 0.84, cx + r * 0.84, cy + r * 0.84,
                      start=-75, extent=65, style="arc", outline=bounce,
                      width=max(2, int(r * 0.12)), tags=tg)
        steps = 14
        ux, uy = -0.52, -0.85                       # напрямок на джерело світла
        for i in range(1, steps + 1):
            f = i / steps
            rr = r * (0.97 - 0.64 * f)
            m = (r - rr) * 0.8
            col = self.hxmix(deep, mid, min(1.0, f * 1.6)) if f < 0.62 else \
                self.hxmix(mid, lit, (f - 0.62) / 0.38)
            cv.create_oval(cx + ux * m - rr, cy + uy * m - rr, cx + ux * m + rr,
                           cy + uy * m + rr, fill=col, outline="", tags=tg)
        # тонка світла кромка зверху-ліворуч
        cv.create_arc(cx - r * 0.93, cy - r * 0.93, cx + r * 0.93, cy + r * 0.93,
                      start=100, extent=80, style="arc",
                      outline=self.hxmix(lit, "#ffffff", 0.6), width=max(1, int(r * 0.05)),
                      tags=tg)
        # борозни від котіння: обертаються разом із кулею
        if r >= 9:
            groove = self.hxmix(deep, base, 0.55)
            for k, f in enumerate((0.72, 0.5, 0.33)):
                q = r * f
                cv.create_arc(cx - q, cy - q, cx + q, cy + q, style="arc",
                              start=(-math.degrees(angle) + k * 137) % 360, extent=55 - k * 8,
                              outline=groove, width=max(1, int(r * 0.04)), tags=tg)
        # крупинки снігу: дрібна фактура кірки
        rnd = random.Random(seed * 7919 + int(r * 10))
        dent, crest = self.hxmix(deep, base, 0.35), self.hxmix(base, "#ffffff", 0.7)
        for _ in range(int(10 + r * 0.9)):
            a = rnd.uniform(0, math.tau) + angle
            d = math.sqrt(rnd.random()) * r * 0.9
            px, py = cx + math.cos(a) * d, cy + math.sin(a) * d
            lit_side = (px - cx) * ux + (py - cy) * uy > 0
            cv.create_rectangle(px, py, px + 1.4, py + 1.4, outline="",
                                fill=crest if lit_side else dent, tags=tg)
        # грудки снігу в тіні
        for _ in range(7):
            a = rnd.uniform(-0.2, math.pi * 0.95) + angle
            d = rnd.uniform(0.35, 0.82) * r
            px, py = cx + math.cos(a) * d * 0.9, cy + math.sin(a) * d
            q = rnd.uniform(0.05, 0.1) * r
            cv.create_oval(px - q, py - q * 0.8, px + q, py + q * 0.8,
                           fill=dent, outline="", tags=tg)
            cv.create_oval(px - q, py - q * 0.8 - 1, px + q * 0.6, py + q * 0.2 - 1,
                           fill=crest, outline="", tags=tg)
        # крижані іскорки (чотирипроменеві зірочки) на освітленому боці
        for k, (sx, sy, sz) in enumerate(((-0.2, -0.55, 0.11), (0.28, -0.2, 0.08),
                                          (-0.5, 0.05, 0.07))):
            if r < 9 and k:
                break
            a = math.radians(angle * 57.3 * 0.25 * (k + 1))
            px, py = cx + sx * r, cy + sy * r
            z, w = sz * r + 1, sz * r * 0.28 + 0.4
            cv.create_polygon(px, py - z, px + w, py - w, px + z, py, px + w, py + w,
                              px, py + z, px - w, py + w, px - z, py, px - w, py - w,
                              fill="#ffffff", outline="", tags=tg)
        # блиск
        cv.create_oval(cx - r * 0.55, cy - r * 0.62, cx - r * 0.25, cy - r * 0.4,
                       fill="#ffffff", outline="", tags=tg)

    def draw_snowman(self, x, y, radii, tag, style=None):
        st = style or {}
        hat = st.get("hat", "top")
        scarf = SCARVES.get(st.get("scarf", "red"))
        extra = st.get("extra", "none")
        cv = self.canvas
        tg = (tag, "obj")
        r1, r2, r3 = radii
        s = max(0.6, r2 / 17)
        c1 = y - r1
        c2 = c1 - r1 - r2 + 6 * s
        c3 = c2 - r2 - r3 + 4 * s
        bark, bark_d, bark_l = "#6b4423", "#3e2410", "#9a6a3a"
        aw = max(2, int(4 * s))

        # руки-гілки (за кулями): вигнуті, з розгалуженнями
        for sg in (-1, 1):
            sx0, sy0 = x + sg * (r2 - 7 * s), c2 + 2 * s
            hx, hy = x + sg * (r2 + 20 * s), c2 - 16 * s
            pts = (sx0, sy0, x + sg * (r2 + 9 * s), c2 - 1 * s, x + sg * (r2 + 14 * s),
                   c2 - 8 * s, hx, hy)
            cv.create_line(*pts, smooth=True, fill=bark_d, width=aw + 2,
                           capstyle="round", tags=tg)
            cv.create_line(*pts, smooth=True, fill=bark, width=aw,
                           capstyle="round", tags=tg)
            cv.create_line(*pts, smooth=True, fill=bark_l, width=max(1, aw // 3),
                           capstyle="round", tags=tg)
            for ang, ln in ((-62, 8), (-12, 7), (38, 5)):    # пальці-гілочки на кінці
                a = math.radians(ang if sg > 0 else 180 - ang)
                ex, ey = hx + math.cos(a) * ln * s, hy + math.sin(a) * ln * s
                cv.create_line(hx, hy, ex, ey, fill=bark, width=max(2, int(2.4 * s)),
                               capstyle="round", tags=tg)
            mx, my = x + sg * (r2 + 11 * s), c2 - 5 * s              # бічна гілочка
            cv.create_line(mx, my, mx + sg * 6 * s, my + 5 * s, fill=bark,
                           width=max(2, int(2.2 * s)), capstyle="round", tags=tg)
            if scarf:                                                # рукавичка в колір шарфа
                md, ml = self.hxmix(scarf, "#000000", 0.3), self.hxmix(scarf, "#ffffff", 0.4)
                gx, gy = hx + sg * 3.2 * s, hy - 4.2 * s
                gy += 1.6 * s
                cv.create_oval(gx - sg * 4.6 * s - 2.2 * s, gy - 0.6 * s, gx - sg * 4.6 * s + 2.2 * s,
                               gy + 4.4 * s, fill=scarf, outline=md, tags=tg)      # великий палець
                cv.create_oval(gx - 4.5 * s, gy - 6 * s, gx + 4.5 * s, gy + 5 * s, fill=scarf,
                               outline=md, tags=tg)
                cv.create_oval(gx - 2.8 * s, gy - 4.6 * s, gx - 0.4 * s, gy - 1.4 * s, fill=ml,
                               outline="", tags=tg)
                cv.create_polygon(hx - sg * 4.6 * s, hy + 1.6 * s, hx + sg * 1.6 * s, hy + 6.6 * s,
                                  hx - sg * 0.6 * s, hy + 9.4 * s, hx - sg * 6.8 * s, hy + 4.4 * s,
                                  fill="#ffffff", outline=SNOW_EDGE, tags=tg)      # манжета
        if extra == "broom":
            hx, hy = x + r2 + 20 * s, c2 - 16 * s
            bx = hx - 4 * s
            cv.create_line(hx + 3 * s, hy - 26 * s, bx, y, fill="#7a4a24",
                           width=max(2, int(3 * s)), tags=tg)
            cv.create_polygon(bx - 7 * s, y - 15 * s, bx + 7 * s, y - 15 * s,
                              bx + 11 * s, y, bx - 11 * s, y, fill="#d9a441",
                              outline="#a87420", tags=tg)
            for k in range(-2, 3):
                cv.create_line(bx + k * 3.2 * s, y - 14 * s, bx + k * 4.4 * s, y - 1,
                               fill="#a87420", tags=tg)

        # тінь на землі, потім три кулі знизу догори
        cv.create_oval(x - r1 * 1.15, y - 4 * s, x + r1 * 1.3, y + 4 * s,
                       fill="#98abd1", outline="", tags=tg)
        self.snow_sphere(cv, tg, x, c1, r1, 1)
        cv.create_oval(x - r2 * 0.62, c2 + r2 - 4 * s, x + r2 * 0.62, c2 + r2 + 3 * s,
                       fill="#98abd1", outline="", tags=tg)     # тінь середньої на нижній
        self.snow_sphere(cv, tg, x, c2, r2, 2)
        cv.create_oval(x - r3 * 0.62, c3 + r3 - 4 * s, x + r3 * 0.62, c3 + r3 + 3 * s,
                       fill="#98abd1", outline="", tags=tg)     # тінь голови на середній
        self.snow_sphere(cv, tg, x, c3, r3, 3)

        # шарф: смуга довкола шиї + кінець, що звисає
        if scarf:
            sd, sl = self.hxmix(scarf, "#000000", 0.28), self.hxmix(scarf, "#ffffff", 0.35)
            ra = r2 - 2.6 * s
            cv.create_arc(x - ra, c2 - ra, x + ra, c2 + ra, start=48, extent=84,
                          style="arc", outline=sd, width=max(3, int(7 * s)), tags=tg)
            cv.create_arc(x - ra, c2 - ra, x + ra, c2 + ra, start=48, extent=84,
                          style="arc", outline=scarf, width=max(2, int(5.4 * s)), tags=tg)
            cv.create_arc(x - ra - 1.3 * s, c2 - ra - 1.3 * s, x + ra + 1.3 * s,
                          c2 + ra + 1.3 * s, start=52, extent=76, style="arc",
                          outline=sl, width=max(1, int(1.4 * s)), tags=tg)
            ty = c2 - r2 + 5 * s
            cv.create_polygon(x + 2 * s, ty, x + 10 * s, ty - 1 * s, x + 13 * s, ty + 18 * s,
                              x + 5 * s, ty + 19 * s, fill=scarf, outline=sd, width=1,
                              tags=tg)
            cv.create_polygon(x + 4 * s, ty + 9 * s, x + 11.6 * s, ty + 8 * s,
                              x + 12.4 * s, ty + 13 * s, x + 4.8 * s, ty + 14 * s,
                              fill=sl, outline="", tags=tg)
            for k in range(4):
                fx = x + (5.6 + k * 2.3) * s
                cv.create_line(fx, ty + 18.5 * s, fx + 0.8 * s, ty + 22.5 * s, fill=scarf,
                               width=max(1, int(1.5 * s)), tags=tg)

        # ґудзики з блиском
        for k in range(3):
            by = c2 - 1 * s + k * 7.5 * s
            cv.create_oval(x - 2.6 * s, by - 2.6 * s, x + 2.6 * s, by + 2.6 * s,
                           fill="#1f2230", outline="", tags=tg)
            cv.create_oval(x - 1.4 * s, by - 1.8 * s, x - 0.2 * s, by - 0.6 * s,
                           fill="#8d96b0", outline="", tags=tg)

        s = max(0.5, r3 / 12.5)          # далі масштаб за головою
        # обличчя: очі з блиском, рум'янець, усмішка з вугликів, морквина
        for ex in (-4.8, 4.8):
            cv.create_oval(x + ex * s - 2.7 * s, c3 - 3.8 * s - 3 * s,
                           x + ex * s + 2.7 * s, c3 - 3.8 * s + 3 * s,
                           fill="#1f2230", outline="", tags=tg)
            cv.create_oval(x + ex * s - 1.7 * s, c3 - 3.8 * s - 2.2 * s,
                           x + ex * s - 0.1 * s, c3 - 3.8 * s - 0.5 * s,
                           fill="#ffffff", outline="", tags=tg)
            cv.create_oval(x + ex * s + 0.5 * s, c3 - 3.8 * s + 0.8 * s,
                           x + ex * s + 1.3 * s, c3 - 3.8 * s + 1.6 * s,
                           fill="#aeb8d4", outline="", tags=tg)
            cv.create_oval(x + ex * 1.8 * s - 3.1 * s, c3 + 1.8 * s - 2 * s,
                           x + ex * 1.8 * s + 3.1 * s, c3 + 1.8 * s + 2 * s,
                           fill="#ffc3c8", outline="", tags=tg)
        for dx, dy in ((-6.2, 3.4), (-4.4, 5.2), (-2.1, 6.3), (0.4, 6.7), (2.9, 6.3),
                       (5.2, 5.2), (7.0, 3.4)):
            cv.create_oval(x + dx * s - 0.95 * s, c3 + dy * s - 0.95 * s,
                           x + dx * s + 0.95 * s, c3 + dy * s + 0.95 * s,
                           fill="#1f2230", outline="", tags=tg)
        if extra == "glasses":
            for ex in (-4.8, 4.8):
                cv.create_oval(x + ex * s - 4.8 * s, c3 - 4 * s - 4.8 * s,
                               x + ex * s + 4.8 * s, c3 - 4 * s + 4.8 * s,
                               fill="", outline="#111111", width=max(1, int(1.6 * s)), tags=tg)
            cv.create_line(x - 0.2 * s, c3 - 4 * s, x + 0.2 * s, c3 - 4 * s,
                           fill="#111111", width=max(1, int(1.6 * s)), tags=tg)
        cv.create_polygon(x, c3 - 1.9 * s, x + 15 * s, c3 + 1.8 * s, x, c3 + 0.6 * s,
                          fill="#ff9a2e", outline="", tags=tg)
        cv.create_polygon(x, c3 + 0.6 * s, x + 15 * s, c3 + 1.8 * s, x, c3 + 3.2 * s,
                          fill="#e06a00", outline="", tags=tg)

        for f in (0.3, 0.55):                       # кільця на морквині
            cv.create_line(x + 15 * f * s, c3 - (1.7 - 3 * f) * s,
                           x + 15 * f * s - 0.6 * s, c3 + (1.6 - f) * s, fill="#b84f00", tags=tg)
        # капелюх
        top = c3 - r3 + 2 * s
        if hat == "top":
            cv.create_oval(x - 15 * s, top - 3.5 * s, x + 15 * s, top + 3 * s,
                           fill="#17171c", outline="#000000", tags=tg)
            cv.create_rectangle(x - 9 * s, top - 19 * s, x + 9 * s, top - 0.5 * s,
                                fill="#1b1b22", outline="", tags=tg)
            cv.create_rectangle(x - 7.4 * s, top - 18 * s, x - 5.2 * s, top - 2 * s,
                                fill="#3b3b46", outline="", tags=tg)
            cv.create_oval(x - 9 * s, top - 21.2 * s, x + 9 * s, top - 16.8 * s,
                           fill="#2c2c36", outline="#0e0e12", tags=tg)
            cv.create_rectangle(x - 9 * s, top - 8 * s, x + 9 * s, top - 3.6 * s,
                                fill="#d62828", outline="", tags=tg)
            cv.create_rectangle(x - 2.2 * s, top - 8.2 * s, x + 2.2 * s, top - 3.4 * s,
                                fill="#ffd166", outline="#c79a2b", tags=tg)
            for sg in (-1, 1):                                       # гостролист на стрічці
                cv.create_polygon(x + 6.5 * s, top - 5.6 * s, x + (6.5 + sg * 2.2) * s, top - 9.6 * s,
                                  x + (6.5 + sg * 5.6) * s, top - 8.8 * s, x + (6.5 + sg * 4.4) * s,
                                  top - 5 * s, fill="#2b8a4b", outline="#17532b", tags=tg)
            for bx, by in ((5.6, -5), (7.6, -5.4), (6.6, -3.6)):
                cv.create_oval(x + bx * s - 1.1 * s, top + by * s - 1.1 * s, x + bx * s + 1.1 * s,
                               top + by * s + 1.1 * s, fill="#ff4d4d", outline="#a81d2a", tags=tg)
            cv.create_polygon(x - 14 * s, top - 1.6 * s, x - 9 * s, top - 3.6 * s, x - 3 * s,
                              top - 2.4 * s, x - 9 * s, top - 0.6 * s, smooth=True,
                              fill="#f6fbff", outline="", tags=tg)   # сніг на крисах
        elif hat == "santa":
            cv.create_polygon(x - r3 * 0.9, top + 3 * s, x + r3 * 0.9, top + 3 * s,
                              x + r3 * 0.6, top - 12 * s, x + r3 * 0.45, top - 21 * s,
                              fill="#d62828", outline="#a81d1d", smooth=True, tags=tg)
            cv.create_polygon(x - r3 * 0.55, top + 2 * s, x - r3 * 0.2, top + 2 * s,
                              x + r3 * 0.2, top - 14 * s, x + r3 * 0.05, top - 14 * s,
                              fill="#ee4a4a", outline="", tags=tg)
            cv.create_oval(x + r3 * 0.45 - 5 * s, top - 26 * s, x + r3 * 0.45 + 5 * s,
                           top - 16 * s, fill="#ffffff", outline=SNOW_EDGE, tags=tg)
            cv.create_oval(x - r3 * 1.08, top - 2 * s, x + r3 * 1.08, top + 6 * s,
                           fill="#ffffff", outline=SNOW_EDGE, tags=tg)
        elif hat == "beanie":
            cv.create_arc(x - r3, top - r3 * 0.9, x + r3, top + r3 * 1.1, start=0, extent=180,
                          fill="#3a86ff", outline="#2a62c4", style="chord", tags=tg)
            for k in (-0.55, -0.2, 0.2, 0.55):
                cv.create_line(x + k * r3, top + r3 * 0.1,
                               x + k * r3 * 0.55, top - r3 * 0.82 + abs(k) * 2 * s,
                               fill="#2f6fe0", tags=tg)
            cv.create_rectangle(x - r3 * 1.02, top + r3 * 0.1 - 1, x + r3 * 1.02,
                                top + r3 * 0.1 + 5.5 * s, fill="#f4f7ff", outline="#c9d6e6",
                                tags=tg)
            cv.create_oval(x - 4.6 * s, top - r3 * 0.9 - 8 * s, x + 4.6 * s,
                           top - r3 * 0.9 + 1.4 * s, fill="#ff4d4d", outline="#c92a2a",
                           tags=tg)


    def draw_tree(self, x, y, s, tag):
        """Пухнаста ялинка: зубчасті яруси, сніг на гілках, намисто, кулі та зірка."""
        cv = self.canvas
        tg = (tag, "obj")
        hm = self.hxmix

        def poly(pts, fill, outline="", smooth=False):
            cv.create_polygon(*[v for px, py in pts for v in (x + px * s, y + py * s)],
                              fill=fill, outline=outline, smooth=smooth, tags=tg)

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(x + (cx - rx) * s, y + (cy - ry) * s, x + (cx + rx) * s,
                           y + (cy + ry) * s, fill=fill, outline=outline, tags=tg)

        dark, mid, lit, snow, snow_d = "#14532d", "#1f7a44", "#35a35d", "#f6fbff", "#cfdff2"
        oval(3, 0, 31, 3.2, "#8ea2c9")                               # тінь на снігу
        poly([(-5, -15), (5, -15), (6.5, 0), (-6.5, 0)], "#7a4a24")   # стовбур
        poly([(1, -15), (5, -15), (6.5, 0), (2, 0)], "#55310f")
        oval(0, -0.5, 14, 3.4, snow)                                  # замет біля стовбура
        tiers = ((-9, 36, 28, 7), (-25, 31, 26, 6), (-40, 25, 24, 5), (-53, 18, 23, 4))
        for ti, (base, half, h, n) in enumerate(tiers):
            top = base - h
            tips = []
            for k in range(n + 1):                                    # кінчики гілок по низу яруса
                tx = -half + 2 * half * k / n
                tips.append((tx, base + 3 - abs(tx) / half * 1.5))
            def tier(scale, shift):
                pts = [(0, top)]
                pts.append((half * 0.42 * scale, top + h * 0.55))
                for k in range(n, -1, -1):
                    tx, ty = tips[k]
                    pts.append((tx * scale, ty + shift))
                    if k:
                        nx = (tips[k][0] + tips[k - 1][0]) / 2
                        pts.append((nx * scale, base - 5 + shift))
                pts.append((-half * 0.42 * scale, top + h * 0.55))
                return pts
            if ti:                                                    # тінь від яруса вище
                pass
            poly(tier(1.0, 0), dark)
            poly([(px, py) for px, py in tier(0.93, -1.6) if px <= 1] + [(1, top + 2)], mid)
            poly([(0, top + 1), (-half * 0.3, top + h * 0.5), (-half * 0.62, base - 4),
                  (-half * 0.36, base - 6), (-half * 0.12, top + h * 0.55)], lit)
            # сніг: шапка на верхівці яруса й грудочки на кінчиках гілок
            cap = [(0, top - 0.5), (half * 0.3, top + h * 0.44), (half * 0.17, top + h * 0.36),
                   (half * 0.06, top + h * 0.5), (-half * 0.08, top + h * 0.38),
                   (-half * 0.2, top + h * 0.5), (-half * 0.34, top + h * 0.46)]
            poly(cap, snow_d)
            poly([(px * 0.86, py - 1.2) for px, py in cap], snow)
            for k, (tx, ty) in enumerate(tips):
                if 0 < k < n and k % 2 == ti % 2:
                    oval(tx * 0.8, ty - 6.4, 2.9, 1.6, snow_d)
                    oval(tx * 0.8 - 0.3, ty - 6.9, 2.4, 1.2, snow)
        # намисто: дві провислі золоті нитки
        for (x0, y0, x1, y1, sag) in ((-25, -19, 26, -26, 9), (-18, -46, 19, -52, 7)):
            pts = []
            for k in range(9):
                f = k / 8
                pts += [x + (x0 + (x1 - x0) * f) * s,
                        y + (y0 + (y1 - y0) * f + math.sin(f * math.pi) * sag) * s]
            cv.create_line(*pts, smooth=True, fill="#b8862b", width=max(1, int(2.2 * s)), tags=tg)
            cv.create_line(*pts, smooth=True, fill="#ffd978", width=max(1, int(1.1 * s)), tags=tg)
        # кулі з блиском і вушком
        for bx, by, col in ((-20, -11, "#e63946"), (14, -15, "#ffd166"), (-3, -20, "#4cc9f0"),
                            (-13, -30, "#ff8fb8"), (12, -34, "#e63946"), (-1, -43, "#ffd166"),
                            (-9, -52, "#4cc9f0"), (8, -57, "#e63946"), (23, -9, "#4cc9f0")):
            r = 3.1
            oval(bx, by - r, 0.9, 0.9, "#c9a548")
            oval(bx, by, r, r, col, hm(col, "#000000", 0.35))
            oval(bx + 0.7, by + 0.8, r * 0.62, r * 0.62, hm(col, "#000000", 0.16))
            oval(bx - 0.2, by - 0.2, r * 0.7, r * 0.7, col)
            oval(bx - 1.1, by - 1.1, 0.95, 0.95, "#ffffff")
        # зірка
        sx, sy = x, y - 79 * s
        for R, col, edge in ((8.2 * s, "#f2a900", "#b97a00"), (5.6 * s, "#ffe066", "")):
            pts = []
            for k in range(10):
                a = -math.pi / 2 + k * math.pi / 5
                rr = R if k % 2 == 0 else R * 0.46
                pts += [sx + rr * math.cos(a), sy + rr * math.sin(a)]
            cv.create_polygon(*pts, fill=col, outline=edge, tags=tg)
        cv.create_oval(sx - 1.6 * s, sy - 2.4 * s, sx + 0.4 * s, sy - 0.4 * s,
                       fill="#fffbe0", outline="", tags=tg)

    # ---------- затишний декор ----------

    def draw_gift(self, x, y, s, tag):
        """Коробка з кришкою, стрічкою навхрест, пишним бантом і візерунком."""
        cv = self.canvas
        tg = (tag, "obj")
        hm = self.hxmix
        box, rib = random.choice(GIFT_COLORS)
        box_d, box_l = hm(box, "#000000", 0.28), hm(box, "#ffffff", 0.3)
        rib_d, rib_l = hm(rib, "#000000", 0.25), hm(rib, "#ffffff", 0.45)
        w, h = 12 * s, 19 * s
        lt = y - h                                         # низ кришки
        cv.create_oval(x - w * 1.25, y - 2.4 * s, x + w * 1.45, y + 2.6 * s,
                       fill="#8ea2c9", outline="", tags=tg)
        cv.create_rectangle(x - w, lt, x + w, y, fill=box, outline=box_d, tags=tg)
        cv.create_rectangle(x + w * 0.55, lt, x + w, y, fill=box_d, outline="", tags=tg)
        cv.create_rectangle(x - w + 1, lt, x - w + 2.4 * s, y - 1, fill=box_l, outline="",
                            tags=tg)
        for k, (dx, dy) in enumerate(((-7.5, -5), (7, -6), (-6.5, -13), (7.5, -13.5))):   # горошок
            q = 1.25 * s
            cv.create_oval(x + dx * s - q, y + dy * s - q, x + dx * s + q, y + dy * s + q,
                           fill=box_l if k % 2 == 0 else hm(box, "#ffffff", 0.16), outline="",
                           tags=tg)
        cv.create_rectangle(x - 2.6 * s, lt, x + 2.6 * s, y, fill=rib, outline="", tags=tg)
        cv.create_rectangle(x + 1.2 * s, lt, x + 2.6 * s, y, fill=rib_d, outline="", tags=tg)
        cv.create_rectangle(x - w, lt, x + w, lt + 2.6 * s, fill=box_d, outline="", tags=tg)  # тінь кришки
        # кришка
        cv.create_rectangle(x - w - 2.2 * s, lt - 6.5 * s, x + w + 2.2 * s, lt + 1.2 * s,
                            fill=box, outline=box_d, tags=tg)
        cv.create_rectangle(x - w - 2.2 * s + 1, lt - 6.5 * s + 1, x + w + 2.2 * s - 1,
                            lt - 4.6 * s, fill=box_l, outline="", tags=tg)
        cv.create_rectangle(x + w * 0.62, lt - 6.5 * s + 1, x + w + 2.2 * s - 1, lt + 1.2 * s - 1,
                            fill=box_d, outline="", tags=tg)
        cv.create_rectangle(x - 2.9 * s, lt - 6.5 * s, x + 2.9 * s, lt + 1.2 * s, fill=rib,
                            outline="", tags=tg)
        cv.create_rectangle(x + 1.3 * s, lt - 6.5 * s, x + 2.9 * s, lt + 1.2 * s, fill=rib_d,
                            outline="", tags=tg)
        # бант: дві петлі, хвостики й вузол
        ty = lt - 6.5 * s
        for sg in (-1, 1):
            cv.create_polygon(x, ty - 1.2 * s, x + sg * 3.5 * s, ty + 3.2 * s, x + sg * 7.5 * s,
                              ty + 2.6 * s, x + sg * 5.2 * s, ty - 0.6 * s, fill=rib_d,
                              outline="", tags=tg)
            loop = (x, ty - 1.5 * s, x + sg * 3 * s, ty - 8.5 * s, x + sg * 10.5 * s, ty - 9 * s,
                    x + sg * 11.5 * s, ty - 3 * s, x + sg * 6 * s, ty - 0.2 * s)
            cv.create_polygon(*loop, smooth=True, fill=rib, outline=rib_d, tags=tg)
            cv.create_polygon(x + sg * 2 * s, ty - 2.2 * s, x + sg * 4.5 * s, ty - 6 * s,
                              x + sg * 8.5 * s, ty - 6.2 * s, x + sg * 6 * s, ty - 2.6 * s,
                              smooth=True, fill=rib_l if sg < 0 else hm(rib, "#ffffff", 0.2),
                              outline="", tags=tg)
        cv.create_oval(x - 2.8 * s, ty - 4.2 * s, x + 2.8 * s, ty + 1.2 * s, fill=rib,
                       outline=rib_d, tags=tg)
        cv.create_oval(x - 1.7 * s, ty - 3.4 * s, x + 0.2 * s, ty - 1.4 * s, fill=rib_l,
                       outline="", tags=tg)

    def open_gift(self, o):
        """Подарунок відкривається: конфеті та маленький сюрприз."""
        cx, cy = o.x, o.y - 30
        n = min(18, max(0, MAX_CHUNKS - len(self.chunks)))
        for _ in range(n):
            ch = Chunk()
            ch.x, ch.y = cx, cy
            ch.vx = random.uniform(-5, 5)
            ch.vy = random.uniform(-12, -5)
            ch.amount = 0.0
            r = random.uniform(2, 4)
            ch.item = self.canvas.create_rectangle(
                ch.x - r, ch.y - r, ch.x + r, ch.y + r,
                fill=random.choice(CONFETTI_COLORS), outline="", tags="chunk")
            self.chunks.append(ch)
        self.remove_object(o)
        self.say(random.choice(SURPRISES))

    @staticmethod
    def dim(c, k=0.4):
        r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
        return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))

    LIGHT_LEVELS = 12        # скільки «кроків» яскравості має лампочка

    def draw_lights(self):
        """Гірлянди, що звисають із верхнього краю вікон: дріт-ланцюжок, патрони, скляні лампочки.
        Геометрію будуємо лише коли вікна зсунулись/змінився стиль; у решту кадрів
        лампочки тільки міняють кольори (itemconfigure) — без delete/create."""
        cv = self.canvas
        if not self.lights.get():
            if self._lights_key is not None:
                cv.delete("lights")
                self._lights_key = None
                self._lights_bulbs = []
            return
        key = (tuple(self.wins), self.light_style.get(), self.floor, self.W)
        if key != self._lights_key:
            self._lights_key = key
            self.build_lights()
        self.animate_lights()

    def light_colors(self, col, q):
        """Кольори лампочки кольору col на рівні яскравості q (кешуються)."""
        ck = (col, q)
        got = self._light_cache.get(ck)
        if got is not None:
            return got
        hm = self.hxmix
        lv = 0.15 + 0.85 * (q / (self.LIGHT_LEVELS - 1))
        on = lv > 0.3
        bulb = hm(self.dim(col, 0.42), col, max(0.0, min(1.0, (lv - 0.15) / 0.7)))
        glass = []
        for gi in range(5):
            f = gi / 4
            k = (0.1 + 0.8 * f) * (0.35 + 0.65 * max(0.0, min(1.0, lv)))
            glass.append(hm(bulb, "#ffffff", k if on else 0.0))
        got = dict(on=on, ln=5 + 6 * lv, bulb=bulb, bulb_ol=hm(bulb, "#000000", 0.35),
                   glow=hm(bulb, "#0b1410", 0.45), glass=glass,
                   hi=hm(bulb, "#ffffff", 0.8 if on else 0.3))
        self._light_cache[ck] = got
        return got

    def build_lights(self):
        cv = self.canvas
        cv.delete("lights")
        self._lights_bulbs = []
        cols = LIGHT_STYLES[self.light_style.get()][1]
        wins = self.wins
        hm = self.hxmix
        wire, wire_hi, cap = "#173f27", "#3f8a5a", "#2d3b33"
        tg = "lights"
        for idx, (_, l, t, r, b) in enumerate(wins):
            if t <= 8 or t >= self.floor - 10 or r - l >= self.W * 2:
                continue
            x0, x1 = max(l + 6, 4), min(r - 6, self.W - 4)
            if x1 - x0 < 60:
                continue
            n = max(1, int((x1 - x0) // 130))
            seg = (x1 - x0) / n
            m = max(6, int(seg // 13))
            if m % 2:
                m += 1
            for sw in range(n):
                ax = x0 + sw * seg
                pts = []
                for j in range(m + 1):
                    u = j / m
                    x = ax + u * seg
                    y = t + 3 + 12 * (1 - (2 * u - 1) ** 2) * 0.95
                    # гірлянду видно лише там, де над вікном немає вищого вікна
                    ok = not self.blocked_above(x, y, idx)
                    pts.append((x, y, ok))
                run = []
                for j in range(m + 1):
                    if pts[j][2]:
                        run.append(pts[j])
                    if (not pts[j][2] or j == m) and len(run) > 1:
                        flat = [c for p in run for c in (p[0], p[1])]
                        cv.create_line(*flat, smooth=True, fill=wire, width=3, tags=tg)
                        cv.create_line(*[c for p in run for c in (p[0], p[1] - 0.8)],
                                       smooth=True, fill=wire_hi, width=1, tags=tg)
                    if not pts[j][2]:
                        run = []
                for end in (0, m):                      # кріплення на краях
                    x, y, ok = pts[end]
                    if ok:
                        cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#c9d3cc",
                                       outline="#6c7a72", tags=tg)
                for j in range(1, m, 2):
                    x, y, ok = pts[j]
                    if not ok:
                        continue
                    col = cols[(j // 2 + sw) % len(cols)]
                    cy = y + 12.5                       # центр лампочки
                    ray_col = hm(col, "#ffffff", 0.35)
                    cv.create_line(x, y, x, y + 3, fill=wire, width=2, tags=tg)
                    rays = [cv.create_line(x, cy, x, cy, fill=ray_col, width=1, tags=tg)
                            for _ in range(4)]
                    cv.create_rectangle(x - 2.2, y + 2.5, x + 2.2, y + 7.2, fill=cap,
                                        outline="#111a14", tags=tg)
                    cv.create_line(x - 2.2, y + 4.2, x + 2.2, y + 4.2, fill="#5d6f64", tags=tg)
                    glow = cv.create_polygon(x - 3, y + 6.5, x + 3, y + 6.5, x + 5.8, y + 11,
                                             x + 5.2, y + 16, x + 2.4, y + 19.6, x - 2.4, y + 19.6,
                                             x - 5.2, y + 16, x - 5.8, y + 11, smooth=True,
                                             fill=col, outline="", tags=tg)
                    body = cv.create_polygon(x - 2.2, y + 7, x + 2.2, y + 7, x + 4.4, y + 11,
                                             x + 3.9, y + 15.2, x + 1.6, y + 18, x - 1.6, y + 18,
                                             x - 3.9, y + 15.2, x - 4.4, y + 11, smooth=True,
                                             fill=col, outline="", tags=tg)
                    glass = []
                    for gi in range(5):
                        f = gi / 4
                        glass.append(cv.create_oval(
                            x - 3.6 * (1 - f * 0.75), cy + 0.6 - 4.6 * (1 - f * 0.7),
                            x + 3.6 * (1 - f * 0.75), cy + 0.6 + 4.6 * (1 - f * 0.7),
                            fill=col, outline="", tags=tg))
                    hi = cv.create_oval(x - 3.1, y + 9, x - 1.5, y + 12.8, fill=col,
                                        outline="", tags=tg)
                    self._lights_bulbs.append(dict(
                        x=x, cy=cy, col=col, ph=j * 0.8 + sw * 1.7 + idx, q=None,
                        rays=rays, glow=glow, body=body, glass=glass, hi=hi))
        self.raise_layers()

    def animate_lights(self):
        cv = self.canvas
        top = self.LIGHT_LEVELS - 1
        fr = self.frame * 0.07
        diag = (0.7071, 0.7071)
        for bl in self._lights_bulbs:
            lv = 0.5 + 0.5 * math.sin(fr + bl["ph"])
            q = int(round(lv * top))
            if q == bl["q"]:
                continue                        # яскравість не змінилась — нічого не чіпаємо
            was_on = bl["q"] is not None and self.light_colors(bl["col"], bl["q"])["on"]
            bl["q"] = q
            c = self.light_colors(bl["col"], q)
            on = c["on"]
            if on:
                x, cy, ln = bl["x"], bl["cy"], c["ln"]
                r0, r1, r2, r3 = bl["rays"]
                dd = ln * 0.7 * diag[0]
                cv.coords(r0, x - ln, cy, x + ln, cy)
                cv.coords(r1, x - dd, cy - dd, x + dd, cy + dd)
                cv.coords(r2, x, cy - ln, x, cy + ln)
                cv.coords(r3, x + dd, cy - dd, x - dd, cy + dd)
                cv.itemconfigure(bl["glow"], fill=c["glow"])
            if on != was_on or bl.get("st") is None:
                st = "normal" if on else "hidden"
                for it in bl["rays"]:
                    cv.itemconfigure(it, state=st)
                cv.itemconfigure(bl["glow"], state=st)
                bl["st"] = st
            cv.itemconfigure(bl["body"], fill=c["bulb"], outline=c["bulb_ol"])
            for it, gc in zip(bl["glass"], c["glass"]):
                cv.itemconfigure(it, fill=gc)
            cv.itemconfigure(bl["hi"], fill=c["hi"])

    def toggle_lights(self):
        if self.lights.get():
            self.refresh_windows()
            self.draw_lights()
        else:
            self.canvas.delete("lights")
            self._lights_key = None
            self._lights_bulbs = []

    def on_light_style(self):
        self._lights_key = None
        self.draw_lights()

    # ---------- ім'я вогниками над панеллю завдань ----------
    NAME_PITCH = 7           # відстань між вогниками, px
    NAME_LEVELS = 8

    def name_effective_text(self):
        """Текст для вогників: у свято (якщо ввімкнено) — вітання, інакше ім'я."""
        if self.name_auto.get():
            g = name_greeting()
            if g:
                return g
        return self.name_text.get()

    def name_palette(self):
        mode = self.name_color.get()
        if mode == "rainbow":
            return NAME_RAINBOW
        if mode in NAME_COLORS:
            return [NAME_COLORS[mode]]
        return LIGHT_STYLES[self.light_style.get()][1]

    def draw_name_lights(self):
        cv = self.canvas
        if self.name_on.get():
            source = (self.name_effective_text(), self.name_cyr.get())
            if source != getattr(self, "_name_glyph_source", None):
                self._name_glyph_source = source
                self._name_glyph_cache = name_glyphs(*source)
            glyphs = self._name_glyph_cache
        else:
            glyphs = []
        if not glyphs:
            if self._name_key is not None or self._name_letters:
                cv.delete(NAME_TAG)
            self._name_key = None
            self._name_letters = []
            self._name_box = None
            self._name_blocked = None
            return
        key = ("".join(g[0] for g in glyphs), self.light_style.get(), self.name_pos.get(),
               self.name_size.get(), self.floor, self.W, self.name_color.get(),
               self.name_fx.get())
        if key != self._name_key:
            self._name_key = key
            self.build_name_lights(glyphs)
        self.animate_name_lights()

    def build_name_lights(self, glyphs):
        cv = self.canvas
        cv.delete(NAME_TAG)
        P = self.NAME_PITCH * CLOCK_SIZES.get(self.name_size.get(), 1.0)
        r = P * 0.36
        dots, width = name_layout(glyphs, P)
        top = self.floor - 6 - 6 * P - r          # нижній ряд — трохи над панеллю завдань
        pos = self.name_pos.get()
        if pos == "left":
            left = 48
        elif pos == "center":
            left = (self.W - width) / 2
        else:
            left = self.W - 48 - width
        cols = self.name_palette()
        letters = []
        ci = 0
        for i, (ch, _) in enumerate(glyphs):
            if ch == " ":
                letters.append(None)
                continue
            col = NAME_SPECIAL_COLORS.get(ch) or cols[ci % len(cols)]
            ci += 1
            letters.append(dict(col=col, items=[], his=[], halo=[], halo2=[], q=None, st=None,
                                cx=0.0, ph=i * 0.85, i=i))
        h = r * 1.55                              # ореол малюємо першим шаром
        h2 = r * 2.15                             # зовнішній м'який ореол — ще нижче, щоб не різало око на світлих шпалерах
        for x, y, i in dots:
            L = letters[i]
            if L is not None:
                cx, cy = left + x, top + y
                L["halo2"].append(cv.create_oval(cx - h2, cy - h2, cx + h2, cy + h2, outline="",
                                                 fill=self.dim(L["col"], 0.09), tags=NAME_TAG))
        for x, y, i in dots:
            L = letters[i]
            if L is not None:
                cx, cy = left + x, top + y
                L["halo"].append(cv.create_oval(cx - h, cy - h, cx + h, cy + h, outline="",
                                                fill=self.dim(L["col"], 0.25), tags=NAME_TAG))
        for x, y, i in dots:
            L = letters[i]
            if L is None:
                continue
            cx, cy = left + x, top + y
            L["items"].append(cv.create_oval(cx - r * 1.08, cy - r * 1.08, cx + r * 1.08, cy + r * 1.08,
                                             fill=L["col"], outline=self.dim(L["col"], 0.6),
                                             width=1, tags=NAME_TAG))
            L["his"].append(cv.create_oval(cx + r * 0.05, cy - r * 0.62, cx + r * 0.55, cy - r * 0.14,
                                           fill="#ffffff", outline="", tags=NAME_TAG))
            L["cx"] = cx
        for L in letters:
            if L is not None:
                L["cy"] = top + 3 * P
        self._name_letters = [L for L in letters if L is not None]
        self._name_box = (left - 2 * r, top - 2 * r, left + width + 2 * r, top + 7 * P + 2 * r)
        self._name_blocked = None
        self.raise_layers()

    def animate_name_lights(self):
        cv = self.canvas
        top = self.NAME_LEVELS - 1
        fr = self.frame * 0.06
        hm = self.hxmix
        # ніколи не поверх програм: будь-яке вікно зачепило ім'я — ховаємо все ім'я
        blocked = False
        if self._name_box:
            x0, y0, x1, y1 = self._name_box
            for (_, l, t, r, b) in self.wins:
                if l < x1 and x0 < r and t < y1 and y0 < b:
                    blocked = True
                    break
        self._name_blocked = blocked
        fxm = self.name_fx.get()
        frm = self.frame
        for L in self._name_letters:
            st = "hidden" if blocked else "normal"
            if st != L["st"]:
                L["st"] = st
                for it in L["halo2"] + L["halo"] + L["items"] + L["his"]:
                    cv.itemconfigure(it, state=st)
            if st == "hidden":
                continue
            if fxm == "wave":
                lv = 0.5 + 0.5 * math.sin(fr * 2.6 - L["cx"] * 0.025)
            elif fxm == "blink":
                lv = 1.0 if ((frm // 14) + L["i"]) % 2 == 0 else 0.1
            elif fxm == "steady":
                lv = 1.0
            else:
                lv = 0.5 + 0.5 * math.sin(fr + L["ph"])
            q = int(round(lv * top))
            if q == L["q"]:
                continue
            L["q"] = q
            k = 0.45 + 0.55 * q / top
            fill = hm(self.dim(L["col"], 0.35), L["col"], k)
            shine = hm(L["col"], "#ffffff", 0.35 + 0.55 * k)
            ring = hm(self.dim(L["col"], 0.18), self.dim(L["col"], 0.55), q / top)
            ring2 = hm(self.dim(L["col"], 0.07), self.dim(L["col"], 0.3), q / top)
            for it in L["halo2"]:
                cv.itemconfigure(it, fill=ring2)
            for it in L["halo"]:
                cv.itemconfigure(it, fill=ring)
            for it in L["items"]:
                cv.itemconfigure(it, fill=fill)
            for it in L["his"]:
                cv.itemconfigure(it, fill=shine)

    def on_name_change(self):
        self._name_key = None
        try:
            self._refresh_windows()      # одразу знати, які вікна закривають ім'я
        except Exception:
            pass
        self.draw_name_lights()
        self.schedule_save()

    # ---------- святкові ефекти: падаючі зірки, Санта, феєрверки ----------
    FX_PALETTE = ["#ff4d4d", "#ffd23f", "#4dd2ff", "#7dff7d", "#ff7ad9", "#b48cff", "#ffffff"]

    def fx_next_in(self, kind):
        lo, hi = {"star": (150, 420), "santa": (1800, 3600), "fire": (45, 120),
                  "bolt": (90, 330)}[kind]
        return self.frame + random.randint(lo, hi)

    def fx_fire_active(self):
        mode = self.fx_fire.get()
        if mode == "on":
            return True
        if mode == "ny":
            n = datetime.datetime.now()
            return (n.month == 12 and n.day == 31 and n.hour >= 18) or \
                   (n.month == 1 and n.day == 1 and n.hour < 4)
        return False

    def fx_tag(self):
        self._fx_id += 1
        return "fx%d" % self._fx_id

    def fx_hidden(self, x0, y0, x1, y1):
        """Ефект ховається під вікнами так само, як сніг (якщо «поверх програм» вимкнено)."""
        return bool(self.cover) and not self.over_apps.get() and self.box_under_window(x0, y0, x1, y1)

    def fx_spawn_star(self):
        cv = self.canvas
        x = random.uniform(self.W * 0.25, self.W)
        y = random.uniform(0, max(60.0, self.floor * 0.3))
        ang = math.radians(random.uniform(18, 32))
        v = random.uniform(22, 30)
        tag = self.fx_tag()
        T = ("fx", tag)
        segs = [cv.create_line(x, y, x, y, fill=c, width=w, capstyle="round", tags=T)
                for c, w in (("#ffffff", 3), ("#e3f1ff", 3), ("#aecfff", 2), ("#6f9ee0", 2),
                             ("#3b5d9a", 1))]
        glint = [cv.create_line(x, y, x, y, fill="#ffffff", width=1, tags=T) for _ in range(2)]
        head = cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#ffffff", outline="", tags=T)
        self._fx.append(dict(kind="star", tag=tag, x=x, y=y, dx=-math.cos(ang) * v,
                             dy=math.sin(ang) * v, life=34, segs=segs, glint=glint, head=head,
                             hid=False))
        cv.tag_raise("fx")

    def fx_spawn_santa(self):
        """Санта на санях із чотирма оленями. Упряжка летить хвилястою стежкою: кожен
        олень і сани йдуть по ній у своїй точці, тож ланцюжок вигинається, як стрічка.
        Олені скачуть галопом, віжки тягнуться за ними, Санта махає рукою, ліхтар на
        санях мерехтить, ніс Рудольфа світиться, за санями летять іскри."""
        cv = self.canvas
        s = 1.35
        d = random.choice((1, -1))
        tag = self.fx_tag()
        TG = [("fx", tag, tag + "g0")]          # поточна група: сани (g0) чи олень (g1..g4)
        anim = []                                   # (елемент, група, функція(x, y, t) -> координати)
        RED, DRED, LRED, GOLD, DGOLD = "#d62828", "#8f1d1d", "#f0554f", "#f4c542", "#b8902a"
        BROWN, BROWN_D, BROWN_L, BELLY, HORN = "#8d5a2b", "#5e3b1c", "#a8703a", "#d9ac78", "#e9dbb6"
        SKIN, WHITE, FUR, FUR_D, INK = "#f6c9a4", "#ffffff", "#f6f9fd", "#cdd8e8", "#2a1d1d"

        def X(v):
            return v * s * d

        def Y(v):
            return v * s

        def W(v):
            return max(1, int(round(v * s)))

        def pts(a):
            out = []
            for k in range(0, len(a), 2):
                out += [X(a[k]), Y(a[k + 1])]
            return out

        def poly(a, **kw):
            return cv.create_polygon(pts(a), tags=TG[0], **kw)

        def oval(x0, y0, x1, y1, **kw):
            if "width" in kw:
                kw["width"] = W(kw["width"])
            return cv.create_oval(X(x0), Y(y0), X(x1), Y(y1), tags=TG[0], **kw)

        def line(*a, **kw):
            if "width" in kw:
                kw["width"] = W(kw["width"])
            return cv.create_line(pts(a), tags=TG[0], **kw)

        def rrect(x0, y0, x1, y1, r, **kw):
            return poly([x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
                         x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0],
                        smooth=True, **kw)

        def bow(cx, cy, col):
            oval(cx - 6, cy - 4, cx - 0.5, cy + 1, fill=col, outline="")
            oval(cx + 0.5, cy - 4, cx + 6, cy + 1, fill=col, outline="")
            oval(cx - 1.8, cy - 2.6, cx + 1.8, cy + 1, fill=self.dim(col, 0.75), outline="")

        def gift(x0, y0, x1, y1, col, rib):
            rrect(x0, y0, x1, y1, 1.5, fill=col, outline=self.dim(col, 0.6))
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            line(mx, y0, mx, y1, fill=rib, width=2.4)
            line(x0 + 1, my, x1 - 1, my, fill=rib, width=2.4)
            bow(mx, y0 - 0.5, rib)

        # ---- мішок із подарунками (за санями) ----
        poly([-100, -12, -105, -32, -99, -50, -86, -57, -72, -50, -68, -32, -72, -12],
             smooth=True, fill="#a8723c", outline=BROWN_D, width=W(1.2))
        line(-98, -42, -92, -30, -94, -18, smooth=True, fill=BROWN_D, width=1)       # складки
        line(-80, -44, -76, -32, -78, -18, smooth=True, fill=BROWN_D, width=1)
        gift(-100, -66, -86, -52, "#3f8fe0", WHITE)
        gift(-85, -72, -70, -57, "#38b26a", GOLD)
        gift(-76, -62, -64, -50, "#c04ad8", WHITE)
        line(-79, -60, -79, -76, -74, -82, -69, -78, smooth=True, fill=WHITE, width=3.2, capstyle="round")
        line(-79, -60, -79, -76, -74, -82, -69, -78, smooth=True, fill="#e23a3a", width=2.2,
             capstyle="round", dash=(4, 4))                                             # льодяник
        line(-96, -53, -90, -56, -84, -53, smooth=True, fill="#e23a3a", width=3.5, capstyle="round")
        # ---- полози ----
        line(-94, 13, -80, 15, -30, 15, -10, 12, 1, 3, 0, -8, -6, -11, smooth=True,
             fill=DGOLD, width=5.5, capstyle="round")
        line(-94, 11, -80, 13, -30, 13, -10, 10, 0, 1, -1, -8, -7, -10, smooth=True,
             fill=GOLD, width=3.5, capstyle="round")
        line(-84, 11.5, -32, 11.5, fill="#fff3b0", width=1)
        oval(-10.5, -14, -3.5, -7, outline=GOLD, width=2.2)
        for px in (-72, -34):
            line(px, 0, px, 11, fill=DGOLD, width=3)
            line(px, 0, px, 11, fill=GOLD, width=1.6)
        # ---- кузов саней ----
        poly([-90, -40, -92, -22, -86, -6, -66, 0, -26, 0, -8, -6, -2, -20, -6, -34, -14, -30,
              -30, -23, -60, -24, -79, -30, -86, -38],
             smooth=True, fill=RED, outline=DRED, width=W(1.5))
        poly([-85, -9, -65, -2, -26, -2, -8, -9, -6, -15, -28, -8, -64, -8, -83, -15],
             smooth=True, fill=DRED, outline="")
        line(-82, -27, -60, -21, -30, -20, -10, -27, smooth=True, fill=LRED, width=1.6)
        line(-88, -39, -84, -31, -60, -25, -30, -24, -14, -31, -6, -35, smooth=True,
             fill=GOLD, width=3.2, capstyle="round")
        line(-85, -8, -65, -1.5, -26, -1.5, -8, -8, smooth=True, fill=GOLD, width=2)
        line(-90, -40, -95, -47, -90, -52, -85, -47, smooth=True, fill=GOLD, width=3, capstyle="round")
        line(-70, -15, -60, -20, -50, -13, -40, -19, -30, -13, -22, -17, smooth=True,
             fill=GOLD, width=2, capstyle="round")
        for gx in (-58, -45, -33):
            oval(gx - 1.4, -11.4, gx + 1.4, -8.6, fill=WHITE, outline="")
        # ліхтар на передку (мерехтить)
        line(-6, -33, -6, -42, fill=DGOLD, width=2)
        oval(-10.5, -51, -1.5, -41, fill="#ffe9a0", outline=GOLD, width=1.4)
        oval(-8, -48.5, -4, -43.5, fill="#fffbe6", outline="")
        halo = oval(0, 0, 1, 1, outline="#ffe9a0", width=1)
        anim.append((halo, 0, lambda x, y, t: [x + X(-6) - (8 + 1.4 * math.sin(t * 7)) * s,
                                             y + Y(-46) - (8 + 1.4 * math.sin(t * 7)) * s,
                                             x + X(-6) + (8 + 1.4 * math.sin(t * 7)) * s,
                                             y + Y(-46) + (8 + 1.4 * math.sin(t * 7)) * s]))
        # ---- Санта ----
        poly([-58, -20, -57, -40, -47, -50, -33, -50, -24, -40, -23, -20], smooth=True,
             fill=RED, outline=DRED, width=W(1.2))
        poly([-46, -49, -34, -49, -34, -20, -46, -20], fill=FUR, outline=FUR_D)           # хутряна планка
        for by in (-44, -38, -24):
            oval(-41.5, by - 1.2, -38.5, by + 1.8, fill=INK, outline="")
        line(-57, -30, -24, -30, fill="#1d1717", width=5)                                 # пасок
        rrect(-43.5, -34, -36.5, -26, 1.2, fill=GOLD, outline=DGOLD)
        rrect(-41.5, -32, -38.5, -28, 0.8, fill="#1d1717", outline="")
        oval(-55, -54, -26, -44, fill=FUR, outline=FUR_D)                                 # комір
        # голова
        oval(-52, -71, -31, -49, fill=SKIN, outline="#d9a982")
        oval(-47, -60, -40, -54, fill="#f4a09a", outline="")                              # щічка
        oval(-39, -66, -35, -61, fill=WHITE, outline="")                                  # око
        oval(-38, -65.5, -35.5, -62, fill=INK, outline="")
        oval(-37.4, -65, -36.5, -63.8, fill=WHITE, outline="")
        line(-41, -69, -38, -70.5, -34, -69, smooth=True, fill=WHITE, width=2.6, capstyle="round")
        oval(-37, -60, -30.5, -54, fill="#f08c86", outline="#d77a74")                     # ніс
        # борода й вуса
        poly([-55, -62, -53, -50, -48, -39, -40, -33, -31, -37, -28, -47, -32, -55, -42, -53],
             smooth=True, fill=WHITE, outline=FUR_D)
        line(-50, -48, -46, -42, -40, -40, smooth=True, fill=FUR_D, width=1)
        line(-43, -44, -38, -38, -33, -41, smooth=True, fill=FUR_D, width=1)
        oval(-46, -58, -34, -50, fill=WHITE, outline=FUR_D)                               # вуса
        oval(-38, -59, -27, -51, fill=WHITE, outline=FUR_D)
        oval(-40.5, -54.5, -35, -50.5, fill="#c24b4b", outline="")                        # усмішка
        oval(-40, -54, -35.5, -52, fill=WHITE, outline="")
        # шапка
        poly([-54, -66, -53, -78, -46, -87, -36, -82, -32, -68], smooth=True,
             fill=RED, outline=DRED, width=W(1.2))
        line(-47, -83, -58, -83, -67, -76, -69, -66, smooth=True, fill=DRED, width=10, capstyle="round")
        line(-47, -83, -58, -83, -67, -76, -69, -66, smooth=True, fill=RED, width=7.5, capstyle="round")
        oval(-56, -71, -29, -61, fill=FUR, outline=FUR_D)                                 # хутро
        for fx_ in (-52, -43, -34):
            oval(fx_ - 4, -73, fx_ + 4, -66, fill=FUR, outline="")
        pom = oval(0, 0, 1, 1, fill=WHITE, outline=FUR_D)
        anim.append((pom, 0, lambda x, y, t: [x + X(-69) - 5.5 * s, y + Y(-65 + 2.6 * math.sin(t * 5)) - 5.5 * s,
                                            x + X(-69) + 5.5 * s, y + Y(-65 + 2.6 * math.sin(t * 5)) + 5.5 * s]))
        # друга рука тримає віжки
        line(-33, -36, -22, -34, -13, -31, smooth=True, fill=DRED, width=8.5, capstyle="round")
        line(-33, -36, -22, -34, -13, -31, smooth=True, fill=RED, width=6.5, capstyle="round")
        oval(-16.5, -34.5, -9.5, -27.5, fill=WHITE, outline=FUR_D)
        # рука, що махає
        arm_o = cv.create_line(0, 0, 0, 0, 0, 0, fill=DRED, width=W(8.5), capstyle="round",
                               joinstyle="round", smooth=True, tags=TG[0])
        arm = cv.create_line(0, 0, 0, 0, 0, 0, fill=RED, width=W(6.5), capstyle="round",
                             joinstyle="round", smooth=True, tags=TG[0])
        cuff = oval(0, 0, 1, 1, fill=FUR, outline=FUR_D)
        glove = oval(0, 0, 1, 1, fill=WHITE, outline=FUR_D)

        def hand(t):
            return -12 + 6 * math.sin(t * 6), -60 + 5 * math.cos(t * 6)

        def arm_xy(x, y, t):
            hx, hy = hand(t)
            return [x + X(-34), y + Y(-40), x + X(-24), y + Y(-46), x + X(hx), y + Y(hy)]

        def cuff_xy(x, y, t):
            hx, hy = hand(t)
            cx, cy = -24 + 0.82 * (hx + 24), -46 + 0.82 * (hy + 46)
            return [x + X(cx) - 3.6 * s, y + Y(cy) - 3.6 * s, x + X(cx) + 3.6 * s, y + Y(cy) + 3.6 * s]

        def glove_xy(x, y, t):
            hx, hy = hand(t)
            return [x + X(hx) - 4.6 * s, y + Y(hy) - 4.6 * s, x + X(hx) + 4.6 * s, y + Y(hy) + 4.6 * s]
        anim.append((arm_o, 0, arm_xy))
        anim.append((arm, 0, arm_xy))
        anim.append((cuff, 0, cuff_xy))
        anim.append((glove, 0, glove_xy))
        # ---- віжки: тягнуться від саней до кожного оленя ----
        DEER = (42, 86, 130, 174)
        GAIT = 5.2                                   # темп галопу
        reins = cv.create_line(0, 0, 0, 0, fill="#e9dfba", width=W(1.2), smooth=True, tags=TG[0])
        trace = cv.create_line(0, 0, 0, 0, fill=BROWN_D, width=W(1.4), tags=TG[0])

        def reins_xy(x, y, offs):
            a = [x + X(-13), y + Y(-31) + offs[0], x + X(14), y + Y(-22) + (offs[0] + offs[1]) / 2]
            for k, ox in enumerate(DEER):
                a += [x + X(ox + 9), y + Y(-17) + offs[k + 1]]
            return a

        def trace_xy(x, y, offs):
            a = [x + X(-6), y + Y(-6) + offs[0]]
            for k, ox in enumerate(DEER):
                a += [x + X(ox - 12), y + Y(-6) + offs[k + 1], x + X(ox + 12), y + Y(-6) + offs[k + 1]]
            return a

        # ---- олені: галоп — передні ноги викидаються вперед, задні назад, потім збираються ----
        def leg(g, hx, front, ph0, col):
            it = cv.create_line(0, 0, 0, 0, 0, 0, fill=col, width=W(3.2), capstyle="round",
                                joinstyle="round", tags=TG[0])
            hoof = oval(0, 0, 1, 1, fill="#2a1a14", outline="")
            side = 1 if front else -1

            def pose(t):
                st = math.sin(t * GAIT + ph0)        # +1 — ноги розкинуті в стрибку, −1 — зібрані
                reach = side * (3 + 11 * st)
                fx, fy = hx + reach, 15 - 5 * max(0.0, st) - 3 * max(0.0, -st)
                kx = hx + reach * 0.45 + side * 2.5 * (1 - st)
                ky = 8 - 2.5 * max(0.0, -st)
                return kx, ky, fx, fy

            def f(x, y, t):
                kx, ky, fx, fy = pose(t)
                return [x + X(hx), y + Y(1), x + X(kx), y + Y(ky), x + X(fx), y + Y(fy)]

            def h(x, y, t):
                fx, fy = pose(t)[2:]
                return [x + X(fx) - 2.2 * s, y + Y(fy) - 1.6 * s, x + X(fx) + 2.2 * s, y + Y(fy) + 1.9 * s]
            anim.append((it, g, f))
            anim.append((hoof, g, h))

        groups = [(tag + "g0", -45, None)]           # (тег, де на стежці, фаза галопу)
        for k, ox in enumerate(DEER):
            ph0 = k * 0.85
            g = k + 1
            TG[0] = ("fx", tag, tag + "g%d" % g)
            groups.append((tag + "g%d" % g, ox, ph0))
            leg(g, ox - 9, False, ph0 + 0.35, BROWN_D)                           # дальні ноги
            leg(g, ox + 11, True, ph0 + 0.35, BROWN_D)
            # антлери дальнього рогу
            line(ox + 22, -35, ox + 22, -46, ox + 27, -53, smooth=True, fill=self.dim(HORN, 0.7), width=2,
                 capstyle="round")
            line(ox + 22, -46, ox + 26, -49, fill=self.dim(HORN, 0.7), width=1.6, capstyle="round")
            oval(ox - 22, -19, ox - 13, -9, fill=WHITE, outline=FUR_D)           # хвостик
            oval(ox - 16, -20, ox + 16, 3, fill=BROWN, outline=BROWN_D)          # тулуб
            oval(ox - 12, -19, ox + 9, -11, fill=BROWN_L, outline="")            # світліша спина
            oval(ox - 11, -7, ox + 11, 3, fill=BELLY, outline="")                # живіт
            poly([ox + 7, -14, ox + 14, -32, ox + 22, -30, ox + 17, -9], smooth=True,
                 fill=BROWN, outline="")                                         # шия
            poly([ox - 8, -20, ox + 3, -20, ox + 2, -11, ox - 8, -11], fill=RED, outline=GOLD)   # попона
            oval(ox + 13, -37, ox + 29, -24, fill=BROWN, outline=BROWN_D)        # голова
            oval(ox + 23, -33, ox + 33, -25, fill=BELLY, outline="")             # мордочка
            oval(ox + 30, -31.5, ox + 34, -27.5, fill="#2a1a14", outline="")     # ніс
            poly([ox + 15, -35, ox + 9, -43, ox + 20, -38], fill=BROWN_D, outline="")   # вухо
            poly([ox + 15.5, -36, ox + 12, -41, ox + 18, -37.5], fill="#e79a8c", outline="")
            oval(ox + 20.5, -34, ox + 25, -29.5, fill=WHITE, outline="")         # око
            oval(ox + 22, -33, ox + 24.6, -30, fill=INK, outline="")
            line(ox + 17, -36, ox + 15, -47, ox + 10, -54, smooth=True, fill=HORN, width=2.2, capstyle="round")
            line(ox + 15, -47, ox + 19, -52, fill=HORN, width=1.8, capstyle="round")
            line(ox + 13, -50, ox + 8, -48, fill=HORN, width=1.8, capstyle="round")
            line(ox + 9, -9, ox + 10, 1, fill=RED, width=3.2)                    # упряж
            line(ox + 9, -16, ox + 17, -24, fill=RED, width=2)
            oval(ox + 6.5, 0, ox + 13, 6.5, fill=GOLD, outline=DGOLD)           # дзвіночок
            line(ox + 8, 3, ox + 11.5, 3, fill=DGOLD, width=1)
            leg(g, ox - 6, False, ph0, BROWN_D)                                  # ближні ноги
            leg(g, ox + 8, True, ph0, BROWN_D)
            if k == 3:                                                           # Рудольф
                cxn, cyn = ox + 36, -28
                outer = oval(0, 0, 1, 1, outline="#ff9a9a", width=1)
                inner = oval(0, 0, 1, 1, outline="#ff6b6b", width=1)
                oval(cxn - 3.6, cyn - 3.6, cxn + 3.6, cyn + 3.6, fill="#ff2a2a", outline="#b81616")
                oval(cxn - 1.8, cyn - 2.8, cxn + 0.2, cyn - 0.8, fill="#ffd0d0", outline="")
                anim.append((outer, g, lambda x, y, t, c=cxn, e=cyn: [
                    x + X(c) - (11 + 2 * math.sin(t * 4)) * s, y + Y(e) - (11 + 2 * math.sin(t * 4)) * s,
                    x + X(c) + (11 + 2 * math.sin(t * 4)) * s, y + Y(e) + (11 + 2 * math.sin(t * 4)) * s]))
                anim.append((inner, g, lambda x, y, t, c=cxn, e=cyn: [
                    x + X(c) - (7.2 + 1.2 * math.sin(t * 4 + 1)) * s, y + Y(e) - (7.2 + 1.2 * math.sin(t * 4 + 1)) * s,
                    x + X(c) + (7.2 + 1.2 * math.sin(t * 4 + 1)) * s, y + Y(e) + (7.2 + 1.2 * math.sin(t * 4 + 1)) * s]))
        TG[0] = ("fx", tag, tag + "g0")
        # ---- «Хо-хо-хо!» — червоний напис без фону ----
        fnt = ("Segoe UI", int(15 * s), "bold")
        words = cv.create_text(0, 0, text="Хо-хо-хо!", font=fnt, fill="#e8101f", state="hidden", tags=TG[0])
        anim.append((words, 0, lambda x, y, t: [x + X(-47), y + Y(-108)]))

        amp = random.uniform(16, 26) * s             # розмах хвилі польоту
        y0 = random.uniform(150, max(170.0, self.floor * 0.24))
        x0 = -300 * s if d == 1 else self.W + 300 * s
        cv.move(tag, x0, y0)
        o = dict(kind="santa", tag=tag, x=x0, y=y0, base=y0, d=d, s=s, n=0,
                 vx=random.uniform(4.5, 6.0), t=0.0, hid=False, anim=anim,
                 words=(words,), groups=groups, offs=[0.0] * len(groups),
                 amp=amp, lam=random.uniform(150, 190) * s, phi=random.uniform(0, 6.28),
                 gait=GAIT, reins=(reins, reins_xy), trace=(trace, trace_xy))
        self.fx_santa_pose(o)
        bb = cv.bbox(tag)
        if bb:                                       # межі упряжки відносно (x, base) — один раз
            o["ext"] = (bb[0] - x0, bb[1] - y0, bb[2] - x0, bb[3] - y0)
        self._fx.append(o)
        cv.tag_raise("fx")

    def fx_santa_pose(self, o):
        """Поставити сани й кожного оленя на хвилясту стежку та оновити ноги й віжки."""
        cv = self.canvas
        x, base, t, s, d = o["x"], o["base"], o["t"], o["s"], o["d"]
        offs = o["offs"]
        for i, (sub, ox, ph0) in enumerate(o["groups"]):
            v = o["amp"] * math.sin((x + ox * s * d) / o["lam"] + o["phi"])
            if ph0 is None:
                v += 2.0 * s * math.sin(t * 1.3)                 # сани ледь гойдаються
            else:
                v -= 2.6 * s * math.sin(t * o["gait"] + ph0 - 0.5)   # олень підстрибує в такт
            if v != offs[i]:
                cv.move(sub, 0, v - offs[i])
                offs[i] = v
        for it, g, fn in o["anim"]:
            cv.coords(it, *fn(x, base + offs[g], t))
        for it, fn in (o["reins"], o["trace"]):
            cv.coords(it, *fn(x, base, offs))
        o["y"] = base + offs[0]

    def fx_spawn_rocket(self):
        cv = self.canvas
        x = random.uniform(self.W * 0.1, self.W * 0.9)
        y = self.floor - 4
        tag = self.fx_tag()
        T = ("fx", tag)
        trail = [cv.create_line(x, y, x, y, fill=c, width=w, capstyle="round", tags=T)
                 for c, w in (("#ffb347", 3), ("#ff8a3d", 2), ("#c9552a", 1))]
        head = cv.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#fff3c4", outline="", tags=T)
        self._fx.append(dict(kind="rocket", tag=tag, x=x, y=y, vy=-random.uniform(11, 15),
                             top=random.uniform(self.floor * 0.12, self.floor * 0.5),
                             col=random.choice(self.FX_PALETTE), trail=trail, head=head,
                             hid=False))
        cv.tag_raise("fx")

    def fx_salute(self):
        for k in range(4):
            self.root.after(k * 450, self.fx_spawn_rocket)

    def fx_burst(self, x, y, col):
        cv = self.canvas
        tag = self.fx_tag()
        T = ("fx", tag)
        col2 = random.choice(self.FX_PALETTE)
        parts = []
        n = random.randint(30, 44)
        for k in range(n):                                    # зовнішнє коло
            a = 2 * math.pi * k / n + random.uniform(-0.08, 0.08)
            sp = random.uniform(5.0, 7.8)
            it = cv.create_oval(x - 2, y - 2, x + 2, y + 2, fill=(col, "#ffffff")[k % 2],
                                outline="", tags=T)
            parts.append([x, y, math.cos(a) * sp, math.sin(a) * sp, it])
        for k in range(16):                                   # внутрішнє коло іншого кольору
            a = 2 * math.pi * k / 16 + 0.2
            sp = random.uniform(2.0, 3.6)
            it = cv.create_oval(x - 2, y - 2, x + 2, y + 2, fill=col2, outline="", tags=T)
            parts.append([x, y, math.cos(a) * sp, math.sin(a) * sp, it])
        return dict(kind="burst", tag=tag, x=x, y=y, parts=parts, life=56, hid=False)

    def fx_spawn_bolt(self):
        """Блискавка під час грози: рвана лінія зверху вниз і коротке блимання екрана."""
        cv = self.canvas
        tag = self.fx_tag()
        T = ("fx", tag)
        x = random.uniform(self.W * 0.1, self.W * 0.9)
        y_end = random.uniform(self.floor * 0.35, self.floor * 0.8)
        pts, y = [x, 0.0], 0.0
        while y < y_end:
            y += random.uniform(24, 46)
            x += random.uniform(-30, 30)
            pts += [x, min(y, y_end)]
        flash = cv.create_rectangle(0, 0, self.W, self.floor, fill="#dfe6ff", stipple="gray12",
                                    outline="", tags=T)
        glow = cv.create_line(*pts, fill="#8fa8ff", width=7, joinstyle="round", tags=T)
        core = cv.create_line(*pts, fill="#ffffff", width=2, joinstyle="round", tags=T)
        self._fx.append(dict(kind="bolt", tag=tag, life=9, items=(flash, glow, core), hid=False))
        cv.tag_raise("fx")

    def fx_spawn_gift_drop(self, x, y, vx):
        """Санта скидає подарунок: він падає й лягає на стіл — клікніть, щоб відкрити."""
        cv = self.canvas
        tag = self.fx_tag()
        T = ("fx", tag)
        col = random.choice(CONFETTI_COLORS)
        cv.create_rectangle(x - 9, y - 9, x + 9, y + 9, fill=col, outline="#ffffff", tags=T)
        cv.create_line(x, y - 9, x, y + 9, fill="#ffe27a", width=3, tags=T)
        cv.create_line(x - 9, y, x + 9, y, fill="#ffe27a", width=3, tags=T)
        self._fx_new.append(dict(kind="gift_drop", tag=tag, x=x, y=y, vx=vx * 0.25, vy=1.0, hid=False))
        cv.tag_raise("fx")

    def fx_flash(self, x, y):
        tag = self.fx_tag()
        it = self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, outline="#ffffff", width=4,
                                     tags=("fx", tag))
        return dict(kind="flash", tag=tag, x=x, y=y, life=9, item=it, hid=False)

    def fx_spark(self, x, y, d):
        tag = self.fx_tag()
        col = random.choice(("#ffe27a", "#ffffff", "#ffd23f", "#bfe8ff", "#ffb3d9", "#b8ffd9"))
        it = self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=col, outline="",
                                     tags=("fx", tag, "fx_spark"))
        return dict(kind="spark", tag=tag, x=x, y=y, vx=-d * random.uniform(0.4, 1.6),
                    vy=random.uniform(0.2, 1.4), life=26, item=it, hid=False)

    def fx_set_hidden(self, o, hid):
        if hid != o["hid"]:
            o["hid"] = hid
            self.canvas.itemconfigure(o["tag"], state="hidden" if hid else "normal")

    def fx_update(self, o):
        cv = self.canvas
        kind = o["kind"]
        if kind == "star":
            o["x"] += o["dx"]
            o["y"] += o["dy"]
            o["life"] -= 1
            x, y = o["x"], o["y"]
            if o["life"] <= 0 or x < -80 or y > self.floor:
                return False
            for k, sg in enumerate(o["segs"]):
                cv.coords(sg, x - o["dx"] * 0.55 * k, y - o["dy"] * 0.55 * k,
                          x - o["dx"] * 0.55 * (k + 1), y - o["dy"] * 0.55 * (k + 1))
            r = random.uniform(5, 9)
            cv.coords(o["glint"][0], x - r, y, x + r, y)
            cv.coords(o["glint"][1], x, y - r, x, y + r)
            cv.coords(o["head"], x - 3, y - 3, x + 3, y + 3)
            return True
        if kind == "santa":
            o["t"] += 0.07
            o["n"] += 1
            nx = o["x"] + o["vx"] * o["d"]
            cv.move(o["tag"], nx - o["x"], 0)
            o["x"] = nx
            s, d = o["s"], o["d"]
            if (d == 1 and nx > self.W + 330 * s) or (d == -1 and nx < -330 * s):
                return False
            self.fx_santa_pose(o)
            ny = o["y"]
            if (o["n"] % 70 == 0 and self.game.get() and 0.12 * self.W < nx < 0.88 * self.W
                    and random.random() < 0.35):
                self.fx_spawn_gift_drop(nx, ny + 24 * s, o["vx"] * d)
            if o["n"] % 2 == 0 and not o["hid"]:
                self._fx_new.append(self.fx_spark(nx - d * 100 * s + random.uniform(-6, 6),
                                                  ny - 18 * s + random.uniform(-14, 14), d))
            # Санта — на задньому плані: вікна закривають його, але він не зникає.
            # Маска щокадру (інакше з краю видно смужку), але без cv.bbox по сотнях елементів.
            ext = o.get("ext")
            if ext:
                pad = 45 * s
                self.occlude(o["tag"] + "_m", o["tag"], o["tag"], grid=48,
                             box=(nx + ext[0] - pad, o["base"] + ext[1] - pad - o["amp"],
                                  nx + ext[2] + pad, o["base"] + ext[3] + pad + o["amp"]))
            elif o["n"] % 2 == 0:
                self.occlude(o["tag"] + "_m", o["tag"], o["tag"])
            talk = "normal" if 12.0 < o["t"] < 15.0 and not o["hid"] else "hidden"
            for it in o["words"]:
                cv.itemconfigure(it, state=talk)
            return True
        if kind == "spark":
            o["life"] -= 1
            if o["life"] <= 0:
                return False
            o["x"] += o["vx"]
            o["y"] += o["vy"]
            r = 0.6 + 2.6 * o["life"] / 26
            cv.coords(o["item"], o["x"] - r, o["y"] - r, o["x"] + r, o["y"] + r)
            return True
        if kind == "bolt":
            o["life"] -= 1
            if o["life"] <= 0:
                return False
            flash, glow, core = o["items"]
            on = o["life"] % 4 != 1                       # мерехтіння
            cv.itemconfigure(glow, state="normal" if on else "hidden")
            cv.itemconfigure(core, state="normal" if on else "hidden")
            cv.itemconfigure(flash, state="normal" if o["life"] >= 7 else "hidden")
            return True
        if kind == "gift_drop":
            o["vy"] += 0.55
            dx, dy = o["vx"], o["vy"]
            o["x"] += dx
            o["y"] += dy
            cv.move(o["tag"], dx, dy)
            if o["y"] >= self.surface(o["x"]) - 10 or o["y"] > self.floor:
                if sum(1 for q in self.objects.values() if q.kind == "gift") < 6:
                    self.add_object("gift", o["x"], 0)
                    self.say("Санта залишив подарунок — клікніть, щоб відкрити!")
                return False
            return True
        if kind == "flash":
            o["life"] -= 1
            if o["life"] <= 0:
                return False
            r = 6 + (9 - o["life"]) * 5
            cv.coords(o["item"], o["x"] - r, o["y"] - r, o["x"] + r, o["y"] + r)
            cv.itemconfigure(o["item"], width=max(1, o["life"] // 2))
            return True
        if kind == "rocket":
            o["y"] += o["vy"]
            o["vy"] *= 0.985
            x, y = o["x"], o["y"]
            if y <= o["top"] or abs(o["vy"]) < 3:
                self._fx_new.append(self.fx_flash(x, y))
                self._fx_new.append(self.fx_burst(x, y, o["col"]))
                return False
            cv.coords(o["head"], x - 2, y - 2, x + 2, y + 2)
            for k, tr in enumerate(o["trail"]):
                cv.coords(tr, x + random.uniform(-1, 1), y + 10 * k, x, y + 10 * (k + 1))
            return True
        if kind == "burst":
            o["life"] -= 1
            if o["life"] <= 0:
                return False
            r = max(0.4, 2.8 * o["life"] / 56)
            tw = o["life"] < 30 and not o["hid"]
            for p in o["parts"]:
                p[0] += p[2]
                p[1] += p[3]
                p[3] += 0.16
                p[2] *= 0.975
                cv.coords(p[4], p[0] - r, p[1] - r, p[0] + r, p[1] + r)
                if tw:                                       # мерехтіння наприкінці
                    cv.itemconfigure(p[4], state="hidden" if random.random() < 0.3 else "normal")
            return True
        return False

    def step_fx(self):
        frame = self.frame
        if self.fx_stars.get() and frame >= self._fx_due["star"]:
            self._fx_due["star"] = self.fx_next_in("star")
            self.fx_spawn_star()
        if self.fx_santa.get() and frame >= self._fx_due["santa"]:
            self._fx_due["santa"] = self.fx_next_in("santa")
            self.fx_spawn_santa()
        if self.fx_fire.get() != "off" and self.fx_fire_active() and frame >= self._fx_due["fire"]:
            self._fx_due["fire"] = self.fx_next_in("fire")
            self.fx_spawn_rocket()
        if getattr(self, "_storm", False) and frame >= self._fx_due.setdefault("bolt", frame + 60):
            self._fx_due["bolt"] = self.fx_next_in("bolt")
            self.fx_spawn_bolt()
        if not self._fx:
            self.canvas.delete("fx_spark_m")
            self.canvas.delete("fx_all_m")
            occ = self.__dict__.setdefault("_occ", {})
            occ.pop("fx_spark_m", None)
            occ.pop("fx_all_m", None)
            return
        cv = self.canvas
        keep = []
        for o in self._fx:
            if self.fx_update(o):
                keep.append(o)
            else:
                cv.delete(o["tag"])
                cv.delete(o["tag"] + "_m")            # і маска вікон, якщо була
                self.__dict__.setdefault("_occ", {}).pop(o["tag"] + "_m", None)
        self._fx = keep + self._fx_new
        self._fx_new = []
        # іскри Санти — теж на задньому плані: вікна закривають їх, а не лишають поверх
        self.occlude("fx_spark_m", "fx_spark", "fx_spark", grid=32)
        # зірки, ракети й салюти — так само на задньому плані (одна спільна маска)
        if any(o["kind"] in ("star", "rocket", "burst", "gift_drop") for o in self._fx):
            self.occlude("fx_all_m", "fx", "fx", grid=64)
        else:
            cv.delete("fx_all_m")
            self.__dict__.setdefault("_occ", {}).pop("fx_all_m", None)

    # ---------- тихий режим, економія, гарячі клавіші, дзвіночки ----------
    def _quiet_tick(self):
        """True, поки на передньому плані повноекранна програма (ефекти сховані)."""
        if not self.quiet_on.get():
            if self._quiet:
                self._quiet_off()
            return False
        now = time.monotonic()
        if now - self._quiet_t >= 1.0:
            self._quiet_t = now
            skip = {h for h in (self.overlay_hwnd, self.catcher_hwnd, self.countdown_hwnd,
                                self.clock_hwnd, self.forecast_hwnd, self.music_hwnd) if h}
            full = foreground_fullscreen(skip)
            if full and not self._quiet:
                self._quiet_on()
            elif not full and self._quiet:
                self._quiet_off()
        return self._quiet

    def _quiet_on(self):
        self._quiet = True
        try:
            self.overlay.withdraw()
            self.catcher.withdraw()
        except tk.TclError:
            pass

    def _quiet_off(self):
        self._quiet = False
        if not self.running:
            return
        try:
            self.overlay.deiconify()
            self.overlay.attributes("-topmost", True)
            self.overlay_hwnd = self.apply_exstyle(self.overlay, True)
            if self.game.get():
                self.catcher_geo = None
                self.catcher.deiconify()
                self.catcher_hwnd = self.apply_exstyle(self.catcher, False)
                self.catcher_sig = None
                self.update_catcher()
        except tk.TclError:
            pass

    def poll_hotkeys(self):
        """Ctrl+Alt+Shift+S — пауза, +N — вогники з іменем, +P — відкрити панель."""
        try:
            if self.hotkeys_on.get() and sys.platform == "win32":
                u = ctypes.windll.user32

                def down(vk):
                    return bool(u.GetAsyncKeyState(vk) & 0x8000)
                if down(0x11) and down(0x12) and down(0x10):
                    for vk, act in ((0x53, self.toggle_pause),
                                    (0x4E, lambda: self.name_on.set(not self.name_on.get())),
                                    (0x50, self.show_panel)):
                        pressed = down(vk)
                        if pressed and not self._hk_state.get(vk):
                            act()
                        self._hk_state[vk] = pressed
                else:
                    self._hk_state.clear()
        except Exception:
            pass
        self.root.after(100 if self.hotkeys_on.get() else 500, self.poll_hotkeys)

    def chime_tick(self):
        try:
            if self.chime_on.get() and sys.platform == "win32":
                n = datetime.datetime.now()
                key = (n.date(), n.hour)
                if n.minute == 0 and key != self._chime_last and 9 <= n.hour <= 22:
                    self._chime_last = key
                    threading.Thread(target=self.play_chime, daemon=True).start()
        except Exception:
            pass
        self.root.after(15000, self.chime_tick)

    @staticmethod
    def play_chime():
        try:
            import winsound
            for freq, ms in ((1319, 150), (1568, 150), (1047, 150), (1319, 380)):
                winsound.Beep(freq, ms)
        except Exception:
            pass

    # ---------- експорт / імпорт налаштувань ----------
    def export_settings(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                            initialfile="nimbo-settings.json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            data = {name: var.get() for name, var in self.saved_vars().items()}
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
            self.say("Налаштування збережено у файл.")
        except OSError:
            self.say("Не вдалося записати файл.")

    def import_settings(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                new = json.load(fh)
            if not isinstance(new, dict):
                raise ValueError
        except (OSError, ValueError):
            self.say("Файл налаштувань не прочитався.")
            return
        data = load_settings()
        allowed = set(self.saved_vars())
        data.update({k: v for k, v in new.items() if k in allowed})
        save_settings(data)
        self.load_choices()
        self.rebuild()
        self.on_name_change()
        self.schedule_panel_rebuild()
        self.say("Налаштування завантажено.")

    def draw_aurora(self):
        """Північне сяйво: хвилясті стрічки вгорі екрана (напівпрозорі).
        Шість полігонів створюються один раз, далі лише міняються їхні координати."""
        cv = self.canvas
        if not self.aurora.get() or self.no_weather:
            if self._aurora_items:
                cv.delete("aurora")
                self._aurora_items = []
            return
        t = self.frame * 0.02
        W = self.W
        N = 36
        bands = [("#2dd4a0", 0.0, 95), ("#38bdf8", 0.9, 75), ("#a78bfa", 1.8, 65)]
        create = not self._aurora_items
        k = 0
        for ci, (col, ph, hg) in enumerate(bands):
            base = 25 + ci * 28
            top, bot = [], []
            for i in range(N + 1):
                x = i * W / N
                y = base + 26 * math.sin(x / 260 + t + ph) + 12 * math.sin(x / 110 - t * 1.3 + ph)
                h = hg * (0.6 + 0.4 * math.sin(x / 180 + t * 0.7 + ph * 2))
                top += [x, y]
                bot += [x, y + h]
            rev = []
            for i in range(len(bot) - 2, -1, -2):
                rev += [bot[i], bot[i + 1]]
            core = []
            for i in range(0, len(top), 2):
                core += [top[i], top[i + 1] + (bot[i + 1] - top[i + 1]) * 0.3]
            rcore = []
            for i in range(len(core) - 2, -1, -2):
                rcore += [core[i], core[i + 1]]
            for pts, stip in ((top + rev, "gray25"), (top + rcore, "gray50")):
                if create:
                    self._aurora_items.append(cv.create_polygon(
                        *pts, fill=col, stipple=stip, outline="", tags="aurora"))
                else:
                    cv.coords(self._aurora_items[k], *pts)
                k += 1
        if create:
            cv.tag_lower("aurora")

    def toggle_aurora(self):
        if not self.aurora.get():
            self.canvas.delete("aurora")
            self._aurora_items = []

    def update_objects(self):
        """Кулі й сніговики стоять де поставили — не падають і не їздять разом зі снігом."""
        hide = not self.over_apps.get() and bool(self.cover)
        for o in self.objects.values():
            h = hide and self.covered(o.x, (o.y - 4) if getattr(o, "ledge", None)
                                      else self.floor - 3)
            if h != o.hid:
                o.hid = h
                self.canvas.itemconfigure(o.tag, state="hidden" if h else "normal")

    def update_chunks(self):
        alive = []
        cov = not self.over_apps.get()
        wl = self.ledges_on()
        for ch in self.chunks:
            py = ch.y
            ch.vy += 0.45
            ch.x += ch.vx
            ch.y += ch.vy
            self.canvas.move(ch.item, ch.vx, ch.vy)
            if self.wins:
                # Ховаємо всю грудку, щойно її контур перетинає вікно.
                # М'які бризки прибиральників приховані над програмами завжди.
                r = getattr(ch, "r", 4.0)
                h = (cov or ch.soft) and self.box_under_window(
                    ch.x - r, ch.y - r, ch.x + r, ch.y + r)
                if h != ch.hid:
                    ch.hid = h
                    self.canvas.itemconfigure(ch.item, state="hidden" if h else "normal")
            if ch.x < 0 or ch.x > self.W:
                self.deposit(min(max(ch.x, 0), self.W - 1), ch.amount)
                self.canvas.delete(ch.item)
            elif wl and ch.vy > 0 and self.chunk_ledge(ch, py):
                self.canvas.delete(ch.item)
            elif ch.vy > 0 and ch.y >= self.floor - self.heap[self.col(ch.x)]:
                self.deposit(ch.x, ch.amount)
                self.canvas.delete(ch.item)
            else:
                alive.append(ch)
        self.chunks = alive

    # ---------- анімація ----------
    # ---------- картка відліку до свята ----------
    def cd_px(self, v):
        """Базові пікселі картки → реальні з урахуванням масштабу екрана."""
        return int(round(v * self._cd_scale))

    def countdown_bounds(self, refresh=False):
        """Робоча область екрана (без панелі завдань), де може стояти картка."""
        if refresh or self._cd_bounds is None:
            wa = work_area()
            if wa and wa[2] - wa[0] > 200 and wa[3] - wa[1] > 200:
                l, t, r, b = wa
            else:
                l, t, r, b = 0, 0, self.W, self.H
            b = min(b, self.floor)
            tb = self.tb_rect
            if tb:                                   # панель завдань зліва/справа/зверху
                tl, tt, tr, tbm = tb
                if tbm - tt > (tr - tl) and tr - tl < self.W / 3:
                    if tl <= l + 2:
                        l = max(l, tr)
                    elif tr >= r - 2:
                        r = min(r, tl)
                elif tt <= t + 2 and tbm < self.H / 3:
                    t = max(t, tbm)
            self._cd_bounds = (l, t, r, b)
        return self._cd_bounds

    def clamp_countdown(self, x, y, snap=False):
        """Не випускати картку за межі екрана й не ставити на панель завдань."""
        l, t, r, b = self.countdown_bounds()
        m = self.cd_px(10)
        w, h = self.cd_w, self.cd_h
        lo_x, hi_x = l + m, max(l + m, r - w - m)
        lo_y, hi_y = t + m, max(t + m, b - h - m)
        if snap:                                     # м'яко «прилипає» до країв
            s = self.cd_px(14)
            if abs(x - lo_x) < s:
                x = lo_x
            elif abs(x - hi_x) < s:
                x = hi_x
            if abs(y - lo_y) < s:
                y = lo_y
            elif abs(y - hi_y) < s:
                y = hi_y
        return int(max(lo_x, min(hi_x, x))), int(max(lo_y, min(hi_y, y)))

    def countdown_rect(self):
        if self._countdown_drag and self._countdown_position:
            x, y = self._countdown_position          # під час перетягування — поточна точка
        else:
            x = self.countdown_x.get()
            y = self.countdown_y.get()
            if x < 0:                                 # за замовчуванням — правий верхній кут
                l, t, r, b = self.countdown_bounds()
                x = r - self.cd_w - self.cd_px(24)
                y = max(y, t + self.cd_px(24))
            x, y = self.clamp_countdown(x, y)
        return x, y, x + self.cd_w, y + self.cd_h

    def countdown_visible(self):
        if not self.countdown_on.get() or self.countdown_window is None:
            return False
        if self._countdown_drag:
            return True                               # під час перетягування не ховаємо
        return not self.widget_blocked(self.countdown_rect())

    @staticmethod
    def round_rect_points(x0, y0, x1, y1, r):
        r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
        return (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
                x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0)

    def build_countdown_widget(self):
        """Окрема плаваюча картка на Canvas: точна розкладка, жодних «наїжджань»."""
        import tkinter.font as tkfont
        self._cd_scale = (getattr(self, "_dpi", 1.0)
                          * CLOCK_SIZES.get(self.countdown_size.get(), 1.0))
        S = self.cd_px
        W, H = S(COUNTDOWN_WIDTH), S(COUNTDOWN_HEIGHT)
        self.cd_w, self.cd_h = W, H
        pad = S(22)

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.geometry(f"{W}x{H}+{S(20)}+{S(24)}")
        win.withdraw()
        self.countdown_window = win
        cv = tk.Canvas(win, width=W, height=H, highlightthickness=0, bd=0, bg="#10263a")
        cv.pack(fill="both", expand=True)
        self.countdown_canvas = cv

        fam, semi = "Segoe UI", "Segoe UI Semibold"
        self._cd_fonts = {
            "head": tkfont.Font(family=semi, size=-S(10)),
            "name": tkfont.Font(family=semi, size=-S(24)),
            "date": tkfont.Font(family=fam, size=-S(13)),
            "value": tkfont.Font(family=semi, size=-S(36)),
            "value_s": tkfont.Font(family=semi, size=-S(26)),
            "colon": tkfont.Font(family=semi, size=-S(22)),
            "unit": tkfont.Font(family=fam, size=-S(11)),
            "big": tkfont.Font(family=semi, size=-S(28)),
            "small": tkfont.Font(family=fam, size=-S(12)),
            "btn": tkfont.Font(family=semi, size=-S(12)),
        }
        F = self._cd_fonts
        self._cd_text_w = W - 2 * pad - S(58)
        self._cd_head_label = None
        self._cd_pad = pad

        # фон: м'який вертикальний градієнт смугами + рамка + тонка акцентна смужка зверху
        bands = max(28, min(120, H // 2))
        self._cd_bands = []
        for i in range(bands):
            y0, y1 = H * i // bands, H * (i + 1) // bands + 1
            self._cd_bands.append(cv.create_rectangle(0, y0, W, y1, width=0))
        # м'яке сяйво в правому верхньому куті (три кола, що ледь відрізняються від фону)
        self._cd_glow = [cv.create_oval(W - S(40) - r, -S(30) - r, W - S(40) + r, -S(30) + r,
                                        width=0) for r in (S(170), S(125), S(80))]
        # велика бліда сніжинка (лише в зимовій палітрі) і зірочки, що мерехтять
        self._cd_flake = []
        fx_, fy_, fr_ = W - S(58), S(82), S(30)
        for k in range(6):
            a = math.pi / 3 * k + math.pi / 6
            ca, sa = math.cos(a), math.sin(a)
            self._cd_flake.append(cv.create_line(fx_, fy_, fx_ + fr_ * ca, fy_ + fr_ * sa,
                                                 width=max(1, S(2)), capstyle="round"))
            for q, ln in ((0.55, 0.30), (0.8, 0.2)):
                bx_, by_ = fx_ + fr_ * q * ca, fy_ + fr_ * q * sa
                for da in (-math.pi / 3, math.pi / 3):
                    self._cd_flake.append(cv.create_line(
                        bx_, by_, bx_ + fr_ * ln * math.cos(a + da),
                        by_ + fr_ * ln * math.sin(a + da), width=max(1, S(1.5)),
                        capstyle="round"))
        self._cd_stars = []
        for sx, sy, sr in ((W - S(26), S(58), S(7)), (W - S(104), S(66), S(5)),
                           (W - S(22), S(104), S(5.5)), (W - S(132), S(100), S(4)),
                           (W - S(170), S(30), S(4.5))):
            q = sr * 0.28
            self._cd_stars.append(cv.create_polygon(
                sx, sy - sr, sx + q, sy - q, sx + sr, sy, sx + q, sy + q,
                sx, sy + sr, sx - q, sy + q, sx - sr, sy, sx - q, sy - q, width=0, outline=""))
        self._cd_tw_sec = None
        self._cd_border = cv.create_rectangle(0, 0, W - 1, H - 1, width=1)
        self._cd_topbar = cv.create_rectangle(0, 0, W, S(3), width=0)

        # 1) бейдж-заголовок («пігулка» з крапкою) і підпис «через …» справа
        pmid = S(31)
        self._cd_pill = cv.create_polygon(
            self.round_rect_points(pad, S(20), pad + S(150), S(42), S(11)),
            smooth=True, width=0)
        self._cd_dot = cv.create_oval(pad + S(8), pmid - S(3.5), pad + S(15), pmid + S(3.5),
                                      width=0)
        self._cd_head = cv.create_text(pad + S(22), pmid, anchor="w", font=F["head"])
        self._cd_rel_pill = cv.create_polygon(0, 0, 0, 0, smooth=True, width=0)
        self._cd_rel = cv.create_text(W - pad - S(10), S(96), anchor="e", font=F["head"])
        self._cd_icon_box = cv.create_polygon(self.round_rect_points(pad, S(52), pad + S(44), S(100), S(12)), smooth=True, width=1)
        self._cd_icon_name = None
        # 2) назва події та 3) дата
        self._cd_name = cv.create_text(pad + S(56), S(53), anchor="nw", font=F["name"])
        self._cd_date = cv.create_text(pad + S(56), S(88), anchor="nw", font=F["date"])

        # 4) таймер: чотири «перекидні» таблички з тінню, підписи під ними,
        #    нижче — смужка «секунд у хвилині» з вогником на кінці
        ty0, ty1 = S(116), S(176)
        tmid = (ty0 + ty1) // 2
        gap = S(14)
        cw = (W - 2 * pad - 3 * gap) / 4
        rc = S(13)
        self._cd_cells, self._cd_values, self._cd_units = [], [], []
        self._cd_cell_sh, self._cd_cell_lo, self._cd_cell_split = [], [], []
        widths = [cw + S(24)] + [cw - S(8)] * 3
        cell_edges = []
        for i in range(4):
            x0 = pad + sum(widths[:i]) + i * gap
            x1 = x0 + widths[i]
            cell_edges.append(x1)
            self._cd_cell_sh.append(cv.create_polygon(
                self.round_rect_points(x0 + S(1), ty0 + S(4), x1 + S(1), ty1 + S(5), rc),
                smooth=True, width=0, outline="", tags=("cd_timer",)))
            self._cd_cells.append(cv.create_polygon(
                self.round_rect_points(x0, ty0, x1, ty1, rc), smooth=True, width=1,
                tags=("cd_timer",)))
            # нижня половинка таблички трохи темніша за верхню
            lx0, lx1, ly1, lr = x0 + 1, x1 - 1, ty1 - 1, max(1, rc - 1)
            self._cd_cell_lo.append(cv.create_polygon(
                lx0, tmid, lx0, tmid, lx1, tmid, lx1, tmid, lx1, ly1 - lr, lx1, ly1,
                lx1 - lr, ly1, lx0 + lr, ly1, lx0, ly1, lx0, ly1 - lr,
                smooth=True, width=0, outline="", tags=("cd_timer",)))
            self._cd_values.append(cv.create_text((x0 + x1) / 2, tmid,
                                                  font=F["value"], tags=("cd_timer",)))
            self._cd_cell_split.append(cv.create_line(x0 + 1, tmid, x1 - 1, tmid, width=1,
                                                      tags=("cd_timer",)))
            self._cd_units.append(cv.create_text((x0 + x1) / 2, ty1 + S(14),
                                                 font=F["unit"], tags=("cd_timer",)))
        # двокрапки між комірками (мигають щосекунди)
        self._cd_colons = [cv.create_text(cell_edges[i] + gap / 2,
                                          tmid - S(2), text=":", font=F["colon"],
                                          tags=("cd_timer",)) for i in range(3)]
        self._cd_colon_par = None
        self._cd_days_small = None
        self._cd_prog_y = ty1 + S(31)
        self._cd_prog_len = W - 2 * pad
        self._cd_prog_track = cv.create_line(pad, self._cd_prog_y, W - pad, self._cd_prog_y,
                                             width=max(3, S(4)), capstyle="round",
                                             tags=("cd_timer",))
        self._cd_prog_fill = cv.create_line(pad, self._cd_prog_y, pad + S(4), self._cd_prog_y,
                                            width=max(3, S(4)), capstyle="round",
                                            tags=("cd_timer",))
        self._cd_prog_halo = cv.create_oval(0, 0, 1, 1, width=0, tags=("cd_timer",))
        self._cd_prog_knob = cv.create_oval(0, 0, 1, 1, width=0, tags=("cd_timer",))
        ty1 = ty1 + S(22)                               # святкова комірка займає і місце підписів
        # стан «Сьогодні!» / «Настало!» — одна широка комірка на місці таймера
        self._cd_party = cv.create_polygon(
            self.round_rect_points(pad, ty0, W - pad, ty1, S(14)), smooth=True, width=1,
            tags=("cd_party",))
        self._cd_party_big = cv.create_text(pad + S(20), (ty0 + ty1) / 2 - S(10), anchor="w",
                                            font=F["big"], tags=("cd_party",))
        self._cd_party_sub = cv.create_text(pad + S(20), (ty0 + ty1) / 2 + S(18), anchor="w",
                                            font=F["small"], tags=("cd_party",))
        self._cd_spark = []
        for k, (dx, dy, r) in enumerate(((-S(50), -S(14), S(4.5)), (-S(30), S(12), S(3.5)),
                                         (-S(20), -S(20), S(3)), (-S(68), S(14), S(3)))):
            cx, cy = W - pad + dx, (ty0 + ty1) / 2 + dy
            self._cd_spark.append(cv.create_oval(cx - r, cy - r, cx + r, cy + r, width=0,
                                                 tags=("cd_party",)))

        # Кругла шпилька у верхньому куті; нижнього рядка немає.
        bx0, by0, bx1, by1 = W - pad - S(28), S(17), W - pad, S(45)
        self._cd_btn_box = (bx0, by0, bx1, by1)
        self._cd_btn = cv.create_oval(bx0, by0, bx1, by1, width=1, tags=("cd_btn",))
        ic, icy = (bx0 + bx1) / 2, (by0 + by1) / 2
        self._cd_pin_head = cv.create_oval(ic - S(4), icy - S(6), ic + S(4), icy + S(2), width=0, tags=("cd_btn",))
        self._cd_pin_needle = cv.create_line(ic, icy + S(2), ic, icy + S(8), width=max(1, S(2)), tags=("cd_btn",))
        self._cd_btn_text = cv.create_text(0, 0, state="hidden")
        self._cd_hint = cv.create_text(0, 0, state="hidden")
        self._cd_rule = cv.create_line(0, 0, 0, 0, state="hidden")

        cv.tag_bind("cd_btn", "<Enter>", lambda e: self.countdown_button_hover(True))
        cv.tag_bind("cd_btn", "<Leave>", lambda e: self.countdown_button_hover(False))
        cv.bind("<ButtonPress-1>", self.begin_countdown_drag)
        cv.bind("<B1-Motion>", self.move_countdown_drag)
        cv.bind("<ButtonRelease-1>", self.end_countdown_drag)
        cv.bind("<Motion>", self.countdown_pointer)
        cv.bind("<Leave>", lambda e: self.countdown_button_hover(False))

        win.update_idletasks()
        self.countdown_hwnd = None
        if sys.platform == "win32":
            try:
                self.countdown_hwnd = int(
                    ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id())
            except Exception:
                self.countdown_hwnd = None
        self._cd_dwm_round = self.round_countdown_corners()
        self._countdown_position = None
        self._cd_texts = {}
        self._cd_palette_key = None
        self.paint_countdown_palette()

    def rebuild_countdown_widget(self):
        """Новий розмір картки відліку: перебудувати її з новим масштабом."""
        if self.countdown_window is None:
            return
        if self._countdown_drag:                       # спершу хай відпустять мишку
            self.root.after(300, self.rebuild_countdown_widget)
            return
        want = getattr(self, "_dpi", 1.0) * CLOCK_SIZES.get(self.countdown_size.get(), 1.0)
        if abs(self._cd_scale - want) < 1e-6:
            return
        old = self.countdown_window
        if self._cd_move_after:
            try:
                self.root.after_cancel(self._cd_move_after)
            except tk.TclError:
                pass
        self._cd_move_after = None
        self._cd_shown = False
        self._cd_mode = None
        self._cd_days_small = None
        self._cd_prog_sec = None
        self._cd_cursor = None
        self._cd_btn_hover = False
        self._cd_bounds = None
        self._wfade.pop("countdown", None)
        self.build_countdown_widget()
        try:
            old.destroy()
        except tk.TclError:
            pass
        try:
            self.refresh_countdown()
        except tk.TclError:
            pass
        self.update_catcher()

    def round_countdown_corners(self):
        """Windows 11: справжні заокруглені кути картки (на Windows 10 — звичайні)."""
        if sys.platform != "win32" or not self.countdown_hwnd:
            return False
        try:
            pref = ctypes.c_int(2)                     # DWMWCP_ROUND
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                self.countdown_hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
            return res == 0
        except Exception:
            return False

    def countdown_palette_colors(self):
        return COUNTDOWN_PALETTES.get(self.countdown_palette.get(), COUNTDOWN_PALETTES["winter"])

    def paint_countdown_palette(self):
        """Перефарбувати картку (лише коли змінилась палітра чи стан кнопки)."""
        cv = getattr(self, "countdown_canvas", None)
        if cv is None:
            return
        P = self.countdown_palette_colors()
        pinned = bool(self.countdown_pinned.get())
        key = (self.countdown_palette.get(), pinned, self._cd_btn_hover)
        if key == self._cd_palette_key:
            return
        self._cd_palette_key = key
        n = len(self._cd_bands)
        for i, band in enumerate(self._cd_bands):
            cv.itemconfigure(band, fill=mix_hex(P["top"], P["bottom"], i / max(1, n - 1)))
        cv.configure(bg=P["bottom"])
        if self._cd_dwm_round:
            cv.itemconfigure(self._cd_border, state="hidden")
            try:                                       # рамку малює сама Windows
                line = P["line"]
                ref = ctypes.c_uint(int(line[1:3], 16) | (int(line[3:5], 16) << 8)
                                    | (int(line[5:7], 16) << 16))
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    self.countdown_hwnd, 34, ctypes.byref(ref), ctypes.sizeof(ref))
            except Exception:
                pass
        else:
            cv.itemconfigure(self._cd_border, outline=P["line"], state="normal")
        cv.itemconfigure(self._cd_topbar, fill=P["accent"])
        cv.itemconfigure(self._cd_pill, fill=P.get("soft", P["cell"]))
        cv.itemconfigure(self._cd_dot, fill=P["accent"])
        cv.itemconfigure(self._cd_head, fill=P["accent"])
        cv.itemconfigure(self._cd_rel, fill=P["accent"])
        cv.itemconfigure(self._cd_rel_pill, fill=P.get("soft", P["cell"]))
        cv.itemconfigure(self._cd_icon_box, fill=P.get("soft", P["cell"]), outline=P["cell_line"])
        cv.itemconfigure("cd_holiday_icon", fill=P["accent"])
        cv.itemconfigure("cd_holiday_outline", outline=P["accent"])
        cv.itemconfigure(self._cd_prog_track, fill=P["cell_line"])
        cv.itemconfigure(self._cd_prog_fill, fill=P["accent"])
        cv.itemconfigure(self._cd_prog_halo, fill=mix_hex(P["bottom"], P["accent"], 0.38))
        cv.itemconfigure(self._cd_prog_knob, fill=P["fg"])
        dark = int(P["top"][1:3], 16) + int(P["top"][3:5], 16) + int(P["top"][5:7], 16) < 384
        winter = self.countdown_palette.get() == "winter"
        for it in self._cd_flake:
            cv.itemconfigure(it, fill=mix_hex(P["top"], P["accent"], 0.2),
                             state="normal" if winter else "hidden")
        self._cd_tw_sec = None
        cv.itemconfigure(self._cd_name, fill=P["fg"])
        cv.itemconfigure(self._cd_date, fill=P["muted"])
        for cell, value, unit in zip(self._cd_cells, self._cd_values, self._cd_units):
            cv.itemconfigure(cell, fill=P["cell"], outline=P["cell_line"])
            cv.itemconfigure(value, fill=P["fg"])
            cv.itemconfigure(unit, fill=P["muted"])
        # комірка днів — головна: підсвічена акцентом
        cv.itemconfigure(self._cd_cells[0], fill=P.get("soft", P["cell"]), outline=P["accent"])
        cv.itemconfigure(self._cd_values[0], fill=P["accent"])
        # «перекидні» таблички: світліша верхня половина, темніша нижня, щілина й тінь
        shade = mix_hex(P["bottom"], "#000000", 0.30 if dark else 0.10)
        for i in range(4):
            base = P.get("soft", P["cell"]) if i == 0 else P["cell"]
            hi = mix_hex(base, "#ffffff", 0.07) if dark else base
            lo = mix_hex(base, P["bottom"], 0.30) if dark else mix_hex(base, P["bottom"], 0.45)
            cv.itemconfigure(self._cd_cells[i], fill=hi)
            cv.itemconfigure(self._cd_cell_lo[i], fill=lo)
            cv.itemconfigure(self._cd_cell_split[i], fill=mix_hex(lo, P["bottom"], 0.55))
            cv.itemconfigure(self._cd_cell_sh[i], fill=shade)
        for oval, t in zip(self._cd_glow, (0.035, 0.06, 0.09)):
            cv.itemconfigure(oval, fill=mix_hex(P["top"], P["accent"], t))
        for colon in self._cd_colons:
            cv.itemconfigure(colon, fill=P["muted"])
        self._cd_colon_par = None
        cv.itemconfigure(self._cd_party, fill=P["cell"], outline=P["accent"])
        cv.itemconfigure(self._cd_party_big, fill=P["accent"])
        cv.itemconfigure(self._cd_party_sub, fill=P["muted"])
        for k, sp in enumerate(self._cd_spark):
            cv.itemconfigure(sp, fill=P["accent"] if k % 2 == 0 else P["muted"])
        cv.itemconfigure(self._cd_rule, fill=P["line"])
        cv.itemconfigure(self._cd_hint, fill=P["muted"])
        hover = self._cd_btn_hover
        if pinned:       # закріплено: спокійна «контурна» кнопка
            fill = mix_hex(P["cell"], P["accent"], 0.18) if hover else P["cell"]
            cv.itemconfigure(self._cd_btn, fill=fill, outline=P["accent"])
            ink = P["accent"]
        else:            # не закріплено: заповнена акцентна кнопка
            fill = mix_hex(P["accent"], P["fg"], 0.18) if hover else P["accent"]
            cv.itemconfigure(self._cd_btn, fill=fill, outline=fill)
            ink = P["accent_fg"]
        cv.itemconfigure(self._cd_btn_text, fill=ink)
        cv.itemconfigure(self._cd_pin_head, fill=ink)
        cv.itemconfigure(self._cd_pin_needle, fill=ink)
        self.set_countdown_text(self._cd_btn_text, "Відкріпити" if pinned else "Закріпити")
        self.set_countdown_text(
            self._cd_hint, "Позицію закріплено" if pinned else "Перетягніть картку мишкою")

    def layout_countdown_head(self, label):
        """Бейдж-«пігулка» підлаштовується під довжину заголовка."""
        if label == self._cd_head_label:
            return
        self._cd_head_label = label
        S, pad = self.cd_px, self._cd_pad
        x1 = pad + S(22) + self._cd_fonts["head"].measure(label) + S(14)
        self.countdown_canvas.coords(
            self._cd_pill, *self.round_rect_points(pad, S(20), x1, S(42), S(11)))

    def set_countdown_progress(self, seconds):
        """Смужка під таймером: скільки секунд поточної хвилини вже минуло."""
        if seconds == getattr(self, "_cd_prog_sec", None):
            return
        self._cd_prog_sec = seconds
        pad, y = self._cd_pad, self._cd_prog_y
        x1 = pad + max(self.cd_px(4), self._cd_prog_len * (seconds + 1) / 60.0)
        cv = self.countdown_canvas
        cv.coords(self._cd_prog_fill, pad, y, x1, y)
        r, h = self.cd_px(4), self.cd_px(8)
        cv.coords(self._cd_prog_halo, x1 - h, y - h, x1 + h, y + h)
        cv.coords(self._cd_prog_knob, x1 - r, y - r, x1 + r, y + r)

    def twinkle_countdown(self, sec):
        """Зірочки на картці по черзі спалахують і пригасають — раз на секунду."""
        if sec == self._cd_tw_sec:
            return
        self._cd_tw_sec = sec
        P = self.countdown_palette_colors()
        cv = self.countdown_canvas
        for k, star in enumerate(self._cd_stars):
            level = (0.3, 0.6, 1.0, 0.6)[(sec + k) % 4]
            cv.itemconfigure(star, fill=mix_hex(P["top"], P["accent"], level))

    def set_countdown_text(self, item, text):
        """Змінювати текст лише тоді, коли він справді інший (без мерехтіння)."""
        if self._cd_texts.get(item) != text:
            self._cd_texts[item] = text
            self.countdown_canvas.itemconfigure(item, text=text)

    def fit_countdown_text(self, text, font, width):
        """Обрізати задовгий текст «…», щоб він не вилазив за картку."""
        f = self._cd_fonts[font]
        if f.measure(text) <= width:
            return text
        while text and f.measure(text + "…") > width:
            text = text[:-1]
        return text.rstrip() + "…"

    def countdown_in_button(self, x, y):
        x0, y0, x1, y1 = self._cd_btn_box
        m = self.cd_px(3)
        return x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m

    def countdown_button_hover(self, on):
        if on != self._cd_btn_hover:
            self._cd_btn_hover = on
            self.paint_countdown_palette()

    def countdown_pointer(self, event):
        """Курсор: рука над кнопкою, «перехрестя» над карткою, звичайний — якщо закріплено."""
        if self._countdown_drag:
            return
        over = self.countdown_in_button(event.x, event.y)
        self.countdown_button_hover(over)
        cursor = "hand2" if over else ("arrow" if self.countdown_pinned.get() else "fleur")
        if self._cd_cursor != cursor:
            self._cd_cursor = cursor
            self.countdown_canvas.configure(cursor=cursor)

    # --- перетягування ---
    def begin_countdown_drag(self, event):
        self._cd_press_pin = False
        if self.countdown_in_button(event.x, event.y):
            self._cd_press_pin = True                  # спрацює на відпусканні, як кнопка
            return "break"
        if self.countdown_pinned.get():
            return "break"
        win = self.countdown_window
        self.countdown_bounds(refresh=True)
        x, y = win.winfo_rootx(), win.winfo_rooty()
        self._countdown_position = (x, y)
        self._countdown_drag = (event.x_root - x, event.y_root - y)
        self._cd_drag_moved = False
        return "break"

    def move_countdown_drag(self, event):
        if not self._countdown_drag or self.countdown_pinned.get():
            return "break"
        ox, oy = self._countdown_drag
        x, y = self.clamp_countdown(event.x_root - ox, event.y_root - oy, snap=True)
        self._cd_drag_moved = True
        self._cd_pending_pos = (x, y)
        if self._cd_move_after is None:               # не частіше, ніж Tk встигає малювати
            self._cd_move_after = self.root.after_idle(self.apply_countdown_move)
        return "break"

    def apply_countdown_move(self):
        self._cd_move_after = None
        pos = self._cd_pending_pos
        if pos is None or self.countdown_window is None:
            return
        self._cd_pending_pos = None
        if pos != self._countdown_position:
            self._countdown_position = pos
            self.countdown_window.geometry(f"+{pos[0]}+{pos[1]}")
            self.widget_fade(self.countdown_window, "countdown", self.widget_blocked(
                (pos[0], pos[1], pos[0] + self.cd_w, pos[1] + self.cd_h)))

    def end_countdown_drag(self, event):
        if self._cd_press_pin:
            self._cd_press_pin = False
            if self.countdown_in_button(event.x, event.y):
                self.toggle_countdown_pin()
            return "break"
        if not self._countdown_drag:
            return "break"
        if self._cd_move_after is not None:
            self.root.after_cancel(self._cd_move_after)
            self._cd_move_after = None
        self.apply_countdown_move()
        self._countdown_drag = None
        self.widget_fade(self.countdown_window, "countdown", False)
        if self._cd_drag_moved and self._countdown_position:
            x, y = self._countdown_position
            self.countdown_x.set(x)
            self.countdown_y.set(y)
            self.save_now()
        self._cd_drag_moved = False
        self.update_catcher()
        return "break"

    def toggle_countdown_pin(self):
        self.countdown_pinned.set(not self.countdown_pinned.get())
        self.save_now()                                # стан одразу у settings.json
        self.paint_countdown_palette()
        try:
            self.countdown_canvas.configure(
                cursor="hand2" if self._cd_btn_hover else
                ("arrow" if self.countdown_pinned.get() else "fleur"))
            self._cd_cursor = None
        except tk.TclError:
            pass

    def reset_countdown_position(self):
        self.countdown_x.set(-1)
        self.countdown_y.set(24)
        self._countdown_position = None
        self.countdown_bounds(refresh=True)
        self.sync_countdown()
        self.save_now()
        self.cd_say("Картку відліку повернуто в правий верхній кут.")

    def save_now(self):
        if self._save_after:
            self.root.after_cancel(self._save_after)
            self._save_after = None
        self.save_choices()

    # --- оновлення ---
    def countdown_tick(self):
        """Окремий таймер: рівно на початку кожної секунди, незалежно від анімації і паузи."""
        self._cd_tick_id = None
        if self.countdown_window is None or self._cd_stopped:
            return
        if self.defer_for_scroll("cd"):
            self._cd_tick_id = self.root.after(100, self.countdown_tick)
            return
        try:
            self.countdown_bounds(refresh=True)
            self.refresh_countdown()
        except tk.TclError:
            return
        except Exception:
            pass
        now = datetime.datetime.now()
        delay = 1000 - now.microsecond // 1000 + 15   # +15 мс — точно вже нова секунда
        self._cd_tick_id = self.root.after(max(20, delay), self.countdown_tick)

    def layout_countdown_date(self):
        cv, S, pad = self.countdown_canvas, self.cd_px, self._cd_pad
        rel = cv.itemcget(self._cd_rel, "text")
        width = self._cd_fonts["head"].measure(rel) + S(20) if rel else 0
        right = self.cd_w - pad
        cv.coords(self._cd_rel_pill, *self.round_rect_points(right - width, S(85), right, S(108), S(11)))
        cv.itemconfigure(self._cd_rel_pill, state="normal" if rel else "hidden")
        available = self.cd_w - 2 * pad - S(56) - (width + S(8) if width else 0)
        date = cv.itemcget(self._cd_date, "text")
        self.set_countdown_text(self._cd_date, self.fit_countdown_text(date, "date", max(S(20), available)))

    def paint_holiday_icon(self, name):
        if name == self._cd_icon_name:
            return
        self._cd_icon_name = name
        cv, S = self.countdown_canvas, self.cd_px
        cv.delete("cd_holiday_icon", "cd_holiday_outline")
        x, y, r = self._cd_pad + S(22), S(76), S(15)
        col = self.countdown_palette_colors()["accent"]
        kw = dict(fill=col, width=0, tags=("cd_holiday_icon",))
        lower = name.casefold()
        if "різдв" in lower or "новий рік" in lower:
            cv.create_polygon(x, y-r, x-r, y+r*.6, x+r, y+r*.6, **kw)
            cv.create_rectangle(x-r*.15, y+r*.5, x+r*.15, y+r, **kw)
        elif "закох" in lower:
            cv.create_oval(x-r, y-r*.6, x, y+r*.3, **kw)
            cv.create_oval(x, y-r*.6, x+r, y+r*.3, **kw)
            cv.create_polygon(x-r, y, x+r, y, x, y+r, **kw)
        elif "незалеж" in lower or "конституц" in lower:
            cv.create_line(x-r*.7, y-r, x-r*.7, y+r, fill=col, width=max(1,S(2)), tags=("cd_holiday_icon",))
            cv.create_rectangle(x-r*.7, y-r, x+r, y, **kw)
        else:
            cv.create_rectangle(x-r*.8, y-r*.3, x+r*.8, y+r*.8, **kw)
            cv.create_rectangle(x-r, y-r*.6, x+r, y-r*.25, **kw)
            cv.create_line(x, y-r*.6, x, y+r*.8, fill=self.countdown_palette_colors()["cell"], width=max(1,S(3)), tags=("cd_holiday_icon",))
            for dx in (-r*.35, r*.35):
                cv.create_oval(x+dx-r*.3, y-r, x+dx+r*.3, y-r*.45, fill="", outline=col, width=max(1,S(2)), tags=("cd_holiday_outline",))

    def refresh_countdown(self):
        """Порахувати стан і оновити тексти картки (тільки те, що змінилось)."""
        if self.countdown_window is None:
            return
        if not self.countdown_on.get():
            self.sync_countdown()                     # сховати
            return
        self.paint_countdown_palette()
        now = datetime.datetime.now()
        self.twinkle_countdown(now.second)
        st = countdown_state(now, self.custom_holiday_name.get(), self.custom_holiday_at.get())
        cv = self.countdown_canvas
        text = self.set_countdown_text
        target = st["target"]
        following = st["following"]
        self.paint_holiday_icon(st["name"])

        if st["status"] == "future":
            head = "ВЛАСНА ПОДІЯ" if st["custom"] else "НАСТУПНЕ СВЯТО"
            text(self._cd_head, head)
            self.layout_countdown_head(head)
            text(self._cd_rel, describe_until(st["remaining"]).upper())
            text(self._cd_date, self.fit_countdown_text(
                format_event_date(target, with_time=st["custom"] or None, now=now),
                "date", self._cd_text_w))
            days, rest = divmod(st["remaining"], 86400)
            hours, rest = divmod(rest, 3600)
            minutes, seconds = divmod(rest, 60)
            values = (str(days), f"{hours:02d}", f"{minutes:02d}", f"{seconds:02d}")
            units = (plural_ua(days, "день", "дні", "днів"),
                     plural_ua(hours, "година", "години", "годин"),
                     plural_ua(minutes, "хвилина", "хвилини", "хвилин"),
                     plural_ua(seconds, "секунда", "секунди", "секунд"))
            for item, v in zip(self._cd_values, values):
                text(item, v)
            small = len(values[0]) >= 4                 # «7300» не влазить великим шрифтом
            if small != self._cd_days_small:
                self._cd_days_small = small
                cv.itemconfigure(self._cd_values[0],
                                 font=self._cd_fonts["value_s" if small else "value"])
            if seconds % 2 != self._cd_colon_par:       # двокрапки «дихають»
                self._cd_colon_par = seconds % 2
                Pc = self.countdown_palette_colors()
                for colon in self._cd_colons:
                    cv.itemconfigure(colon, fill=Pc["muted"] if seconds % 2 == 0
                                     else Pc["cell_line"])
            for item, u in zip(self._cd_units, units):
                text(item, u)
            self.set_countdown_progress(seconds)
            mode = "timer"
        else:
            arrived = st["status"] == "arrived"
            head = "ПОДІЯ НАСТАЛА" if arrived else "СЬОГОДНІ СВЯТО"
            text(self._cd_head, head)
            self.layout_countdown_head(head)
            text(self._cd_rel, "")
            if following:
                fname, fdt = following
                left = describe_until((fdt - now).total_seconds())
                nxt = f"Далі: {fname} · {left}"
            else:
                nxt = format_event_date(target, now=now)
            text(self._cd_date, self.fit_countdown_text(nxt, "date", self._cd_text_w))
            text(self._cd_party_big, "Настало!" if arrived else "Сьогодні свято!")
            if arrived:
                sub = f"Почалося о {target:%H:%M}"
            else:
                sub = "Святкуємо весь день"
            text(self._cd_party_sub, self.fit_countdown_text(
                sub, "small", self.cd_w - 2 * self.cd_px(22) - self.cd_px(110)))
            mode = "party"
        self.layout_countdown_date()
        text(self._cd_name, self.fit_countdown_text(st["name"], "name", self._cd_text_w))
        cv.tag_raise(self._cd_name)
        cv.tag_raise(self._cd_date)
        cv.tag_raise(self._cd_rel_pill)
        cv.tag_raise(self._cd_rel)
        if mode != self._cd_mode:
            self._cd_mode = mode
            cv.itemconfigure("cd_timer", state="normal" if mode == "timer" else "hidden")
            cv.itemconfigure("cd_party", state="normal" if mode == "party" else "hidden")
        self.sync_countdown()

    def sync_countdown(self):
        """Показати/сховати картку й поставити на місце (дешево, можна часто)."""
        win = self.countdown_window
        if win is None:
            return
        if not self.countdown_visible():
            if self._cd_shown:
                self._cd_shown = False
                win.withdraw()
            return
        if not self._countdown_drag:
            x0, y0, _, _ = self.countdown_rect()
            if (x0, y0) != self._countdown_position:
                self._countdown_position = (x0, y0)
                win.geometry(f"{self.cd_w}x{self.cd_h}+{x0}+{y0}")
        if not self._cd_shown:
            self._cd_shown = True
            win.deiconify()
            self.widget_layer(win)

    def request_countdown_refresh(self, *_):
        """Перемалювати картку одразу після зміни налаштувань (один раз на кілька змін)."""
        if self._cd_refresh_after is None and self.countdown_window is not None:
            self._cd_refresh_after = self.root.after_idle(self._run_countdown_refresh)

    def _run_countdown_refresh(self):
        self._cd_refresh_after = None
        try:
            self.refresh_countdown()
        except tk.TclError:
            pass

    def show_banner(self, key):
        """Картинка сторінки на всю ширину колонки, із заокругленими кутами. Кеш — за (сцена, ширина, тема)."""
        scene = BANNER_SCENE.get(key, "noon")
        C = self.C
        w = self.banner.winfo_width()
        W = w if w > 40 else BANNER_W
        self._banner_w = w
        cache = self.__dict__.setdefault("_banners", {})
        ck = (scene, W, C["bg"], C["line"])
        if ck not in cache:
            if len(cache) > 5:
                cache.pop(next(iter(cache)))
            pic = paint_scene(W, BANNER_H, scene, seed=8)
            round_pic_corners(pic, self.ui_px(14), C["bg"], C["line"])
            cache[ck] = pic_to_photo(pic)
        self.banner.delete("pic")
        self.banner.create_image(W // 2, 0, image=cache[ck], anchor="n", tags="pic")

    def _banner_refit(self):
        self._banner_job = None
        try:
            if getattr(self, "page", None) in PAGES:
                self.show_banner(self.page)
        except tk.TclError:
            pass

    def draw_countdown(self):
        """Сумісність: колишня назва методу оновлення картки."""
        self.refresh_countdown()

    def loop(self):
        if not self.running:
            return
        started = time.perf_counter()
        delay = 33
        try:
            self.load_probe(started)
            delay = self.frame_step()
        except Exception:
            self.log_loop_error("frame_step")
            delay = 100
        finally:
            if self.running:
                # Враховано ВСІ сезонні ефекти, не лише базову анімацію.
                spent = (time.perf_counter() - started) * 1000
                wait = frame_wait_ms(delay, spent, self.eco_on.get())
                self.after_id = self.root.after(wait, self.loop)

    def load_probe(self, now):
        """Раз на LOAD_WINDOW секунд: скільки ЦП забрав Nimbo. Забагато тричі поспіль —
        кадри рідшають; довго мало — плавність повертається (щоразу обережніше)."""
        since = now - self._load_t
        if since < LOAD_WINDOW:
            return
        cpu = time.process_time()
        used, self._load_t, self._load_cpu = cpu - self._load_cpu, now, cpu
        if (since > 3 * LOAD_WINDOW or self._quiet
                or time.monotonic() < getattr(self, "_busy_until", 0)):
            self._load_votes = 0             # пауза, сон чи гортання панелі — замір нечесний
            return
        step = load_level_step(self._load_level, used / since)
        votes = self._load_votes
        votes = 0 if step == 0 else (votes + step if votes * step > 0 else step)
        if votes >= 3:
            self._load_level += 1
            votes = 0
        elif votes <= -15 * (1 + self._load_bounces):
            self._load_level -= 1
            self._load_bounces = min(7, self._load_bounces + 1)
            votes = 0
        self._load_votes = votes

    def log_loop_error(self, where):
        """Не більше 20 записів за запуск: помилка щокадру не забиває лог."""
        self._loop_errors = getattr(self, "_loop_errors", 0) + 1
        if self._loop_errors <= 20:
            self.log_error(where)

    def frame_step(self):
        """Один кадр. Повертає затримку до наступного, мс."""
        t0 = time.perf_counter()
        self.frame += 1
        frame = self.frame
        if self._quiet_tick():                 # повноекранна програма — ефекти сплять
            return 500
        if frame % 300 == 1:
            self._on_battery = self.eco_on.get() and on_battery()
        # Не чистимо робочий набір і корисні кеші під час анімації:
        # повернення сторінок у пам'ять та повторний рендер дають піки ЦП.
        eco = 1.5 if self._on_battery else 1.0   # від акумулятора: рідші кадри, ширші кроки
        delay = 45 if self._on_battery else 30
        busy = time.monotonic() < getattr(self, "_busy_until", 0)
        if busy:                      # трохи рідші кадри з ширшими кроками — швидкість та сама
            eco, delay = 1.5, 45
        # «Економія»: курсор давно не рухався — рідші кадри (швидкість та сама, як на акумуляторі)
        if self.eco_on.get():
            if frame % 10 == 0:
                p_ = self.pointer_xy()
                if p_ is not None:
                    q_ = (p_[0] // 4, p_[1] // 4)
                    if q_ != getattr(self, "_ptr_q", None):
                        self._ptr_q, self._ptr_t = q_, time.monotonic()
            if time.monotonic() - getattr(self, "_ptr_t", time.monotonic()) > IDLE_ECO_AFTER:
                eco, delay = 1.5, 45
        if self._load_level:          # слабкий пристрій: рідші кадри з ширшими кроками
            k_, d_ = LOAD_LEVELS[self._load_level]
            if k_ > eco:
                eco, delay = k_, d_
        slow = 2 if busy else 1       # гірлянди, сяйво й кучугури оновлюються рідше, але не стоять
        cv = self.canvas
        T = THEME[self.theme.get()]
        sp = self.speed.get() * eco
        self.rate = self.pile_rate.get()
        self.depth = self.pile_depth.get()
        rate = self.rate
        wind = self.wind.get() * eco
        slant = wind * 2.2
        W = self.W
        heap_on = self.heap_on()
        piles = self.piles()
        maxh = self.depth
        fl = self.floor
        heap, cap, ncols = self.heap, self.heap_cap, self.ncols

        # Список вікон Windows (EnumWindows + DWM на кожне вікно) — дорогий виклик.
        # Повністю опитуємо його раз на ~0.5 с, а дешевий «відбиток» активного
        # вікна — через кадр: відкрили/посунули вікно — оновлюємо одразу.
        force = False
        # поки вікно тягнуть чи гортають, дорогі опитування й перемальовування відкладаємо
        if not busy:                          # відбиток активного вікна — щокадру (2 дешеві виклики Win32)
            sig = foreground_sig()
            force = sig != self._fg_sig      # вікно відкрили чи посунули — одразу ховаємо сніг
            self._fg_sig = sig
        polled = not busy and (force or frame % 16 == 1)
        if polled:
            self.refresh_windows(fresh=force)      # плановий опит — із фонового знімка
            if not (self.rolling or self.dragging):
                self.update_catcher()
            if force:
                self.heap_dirty = True
                if self.ledges or self.on_windows.get():
                    self.draw_ledges()
        ledges = bool(self.ledges) and piles
        cover = self.cover
        hide_check = bool(cover) and not self.over_apps.get()
        twinkle_colors = T["colors"]
        place = self.place
        ledge_hit = self.ledge_hit
        reset = self.reset_flake
        sin = math.sin

        self._flake_geometry = []
        try:
            for f in self.flakes:
                prev_y = f.y
                f.phase += 0.03
                f.x += wind + sin(f.phase) * f.amp
                f.y += f.vy * sp
                if f.kind == "shape":
                    f.rot += f.spin

                if f.x < -30:
                    f.x += W + 60
                elif f.x > W + 30:
                    f.x -= W + 60

                # Не показуємо навіть край сніжинки поверх вікна.
                hid = False
                if hide_check:
                    if f.kind == "line":
                        pad_x = max(1.0, abs(slant) + 1.0)
                        pad_y = 1.0
                        x0, x1 = f.x - pad_x, f.x + pad_x
                        y0, y1 = f.y - f.size - pad_y, f.y + pad_y
                    else:
                        pad = f.size * (1.4 if f.kind == "shape" else 1.0)
                        x0, x1 = f.x - pad, f.x + pad
                        y0, y1 = f.y - pad, f.y + pad
                    hid = self.box_under_window(x0, y0, x1, y1)
                if hid != f.hid:
                    f.hid = hid
                    st = "hidden" if hid else "normal"
                    cv.itemconfigure(f.item, state=st)
                    for ex in f.extras:
                        cv.itemconfigure(ex, state=st)

                if ledges and ledge_hit(f, prev_y):
                    reset(f)
                elif f.shape == "ember":
                    if f.y < -60:
                        reset(f)
                elif heap_on:
                    b = int(f.x // BIN)
                    if 0 <= b < ncols:
                        hb, cb = heap[b], cap[b]
                        # під вікном програми (cb) сніг не накопичуємо: частинка просто зникає
                        if f.y >= fl - (hb if hb < cb else cb):
                            if hb < maxh and hb < cb:
                                heap[b] = min(cb, hb + f.size * (0.5 if f.kind == "dot" else 0.15) * rate)
                            reset(f)
                    elif f.y > fl + 10:
                        reset(f)
                elif f.y > fl + 10:
                    reset(f)

                if f.hid:
                    continue                    # схованій частинці координати не оновлюємо
                if f.shape == "ember" and random.random() < 0.04:
                    cv.itemconfig(f.item, fill=random.choice(twinkle_colors))
                place(f, slant)

        finally:
            self.flush_flake_geometry()

        if self.chunks:
            self.update_chunks()
        self.step_elf()
        self.step_plow()
        self.step_fox()
        self.step_throw()
        try:
            self.step_fx()
        except Exception:
            self._fx = []
            self._fx_new = []
            cv.delete("fx")
        # кучугуру малюємо ПІСЛЯ машини/лисиці/лопати: прибраний сніг зникає в тому ж кадрі
        if heap_on:
            moved = self.settle_heap() if frame % 2 == 0 else False
            tot = sum(heap)
            if moved or abs(tot - self._heap_sum) > 0.05:
                self._heap_pending = True
            # різка зміна (прибрали сніг, зсунулось вікно) — малюємо одразу; повільне
            # наростання/сповзання — не частіше раза на 2 кадри (різниця на око непомітна)
            if self.heap_dirty or (self._heap_pending and frame - self._heap_drawn >= 2 * slow):
                self._heap_sum = tot
                self.heap_dirty = False
                self._heap_pending = False
                self._heap_drawn = frame
                self.draw_heap()
        elif self.heap_dirty:
            self.heap_dirty = False
            self.draw_heap()
        if frame % (6 * slow) == 0 and (self.ledges or self.on_windows.get()):
            self.draw_ledges()
        if self.chunks:
            cv.tag_raise("chunk")
        if self.objects:
            self.update_objects()
        if not busy and frame % 6 == 0 and not polled and not (self.rolling or self.dragging):
            self.update_catcher()
        if frame % (8 * slow) == 0:
            self.draw_lights()
        if frame % (4 * slow) == 0:
            self.draw_name_lights()
        if frame % (4 * slow) == 0:
            self.draw_aurora()
        if frame % 3 == 0:
            self.sync_countdown()            # лише показати/сховати; цифри оновлює countdown_tick

        spent = (time.perf_counter() - t0) * 1000
        return delay - spent

    # ---------- кнопки ----------

    def toggle_pause(self):
        if self.running:
            self.running = False
            if self.after_id:
                self.root.after_cancel(self.after_id)
            self.overlay.withdraw()
            self.catcher.withdraw()
            self.refresh_pause_ui()
        else:
            self.running = True
            self._quiet = False
            self.overlay.deiconify()
            self.overlay.attributes("-topmost", True)
            self.overlay_hwnd = self.apply_exstyle(self.overlay, True)
            if self.game.get():
                self.catcher_geo = None
                self.catcher.deiconify()
                self.catcher_hwnd = self.apply_exstyle(self.catcher, False)
                self.catcher_sig = None
                self.update_catcher()
            self.refresh_pause_ui()
            self.loop()

    def quit(self):
        self.running = False
        self._cd_stopped = True
        if self._cd_tick_id:
            try:
                self.root.after_cancel(self._cd_tick_id)
            except tk.TclError:
                pass
            self._cd_tick_id = None
        if self._panel_job is not None:
            try:
                self.root.after_cancel(self._panel_job)
            except tk.TclError:
                pass
            self._panel_job = None
        watcher = self.__dict__.get("_win_watcher")
        if watcher is not None:
            watcher.stop()
        if getattr(self, "tray", None):
            self.tray.stop()
            self.tray = None
        self.ps_kill()
        if self._save_after:
            self.root.after_cancel(self._save_after)
        self.save_choices()
        try:
            os.remove(os.path.join(data_dir(), "running.txt"))
        except Exception:
            pass
        if self.old_wall is not None:
            self.queue_wallpaper(tuple(self.old_wall))[1].wait(2.0)
        elif getattr(self, "_wp_last", None) is not None:
            self._wp_last.wait(2.0)
        try:
            self.root.destroy()
        except Exception:
            pass
        self.ps_kill()
        os._exit(0)                                    # без «зависаючих» фонових процесів


# ---------- Сезонні доповнення: без сторонніх залежностей ----------
from decimal import Decimal, InvalidOperation

# ---------- Новорічна музика: «музичний годинник», що синтезується в пам'яті ----------
_PITCH = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_hz(name):
    """'Bb5' -> частота в Гц."""
    semi = _PITCH[name[0]]
    i = 1
    while name[i] in "#b":
        semi += 1 if name[i] == "#" else -1
        i += 1
    midi = 12 * (int(name[i:]) + 1) + semi
    return 440.0 * 2 ** ((midi - 69) / 12)


def parse_score(text):
    """'C5:1 R:.5 E5:2' -> ([(Гц, початок, тривалість)], довжина) у четвертних долях."""
    notes, pos = [], 0.0
    for token in text.split():
        name, _, length = token.partition(":")
        beats = float(length or 1)
        if name != "R":
            notes.append((note_hz(name), pos, beats))
        pos += beats
    return notes, pos


def _shchedryk_voices():
    """Щедрик: чотирьохнотний мотив (мі-бемоль, ре, мі-бемоль, соль), що росте сходинками."""
    motifs = {"a": ("Bb5", "A5", "Bb5", "G5"), "b": ("D6", "C6", "D6", "Bb5"),
              "c": ("C6", "Bb5", "C6", "A5"), "d": ("G5", "F5", "G5", "D5")}
    bass_note = {"a": "G3", "b": "G3", "c": "F3", "d": "G3"}
    order = "aaaabbaaccaaddaabbccaaaa"
    lead, bass = [], []
    for index, key in enumerate(order):
        notes = motifs[key]
        if index == len(order) - 1:
            lead.append(f"{notes[0]}:.5 {notes[1]}:.5 {notes[2]}:.5 {notes[3]}:3")
            bass.append(f"{bass_note[key]}:4.5")
        else:
            lead.append(" ".join(f"{n}:.5" for n in notes))
            bass.append(f"{bass_note[key]}:2")
    return " ".join(lead), " ".join(bass)


_JINGLE = ("E5:1 E5:1 E5:2 E5:1 E5:1 E5:2 E5:1 G5:1 C5:1.5 D5:.5 E5:4 "
           "F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 E5:1 D5:1 D5:1 E5:1 D5:2 G5:2 "
           "E5:1 E5:1 E5:2 E5:1 E5:1 E5:2 E5:1 G5:1 C5:1.5 D5:.5 E5:4 "
           "F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 G5:1 G5:1 F5:1 D5:1 C5:4")
_SILENT = ("G4:1.5 A4:.5 G4:1 E4:3 G4:1.5 A4:.5 G4:1 E4:3 D5:2 D5:1 B4:3 C5:2 C5:1 G4:3 "
           "A4:2 A4:1 C5:1.5 B4:.5 A4:1 G4:1.5 A4:.5 G4:1 E4:3 "
           "A4:2 A4:1 C5:1.5 B4:.5 A4:1 G4:1.5 A4:.5 G4:1 E4:3 "
           "D5:2 D5:1 F5:1.5 D5:.5 B4:1 C5:3 E5:3 C5:1 G4:1 E4:1 G4:1.5 F4:.5 D4:1 C4:3")
_WISH = ("G4:1 C5:1 C5:.5 D5:.5 C5:.5 B4:.5 A4:1 A4:1 A4:1 D5:1 D5:.5 E5:.5 D5:.5 C5:.5 "
         "B4:1 G4:1 G4:1 E5:1 E5:.5 F5:.5 E5:.5 D5:.5 C5:1 A4:1 G4:.5 G4:.5 A4:1 D5:1 B4:1 C5:3")
_DECK_PHRASE = ("G5:1.5 F5:.5 E5:1 D5:1 C5:1 D5:1 E5:1 C5:1 D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 "
                "C5:1 B4:1 C5:2 ")
_DECK = _DECK_PHRASE * 2
_LANG = ("G4:1 C5:1.5 B4:.5 C5:1 E5:1 D5:1.5 C5:.5 D5:1 E5:1 C5:1.5 C5:.5 E5:1 G5:1 A5:3 A5:1 "
         "G5:1.5 E5:.5 E5:1 C5:1 D5:1.5 C5:.5 D5:1 E5:1 C5:1.5 A4:.5 A4:1 G4:1 C5:3 "
         "R:1 A5:1 G5:1.5 E5:.5 E5:1 C5:1 D5:1.5 C5:.5 D5:1 A5:1 G5:1.5 E5:.5 E5:1 G5:1 A5:3 A5:1 "
         "G5:1.5 E5:.5 E5:1 C5:1 D5:1.5 C5:.5 D5:1 E5:.5 D5:.5 C5:1.5 A4:.5 A4:1 G4:1 C5:4")
_SH_LEAD, _SH_BASS = _shchedryk_voices()

# (id, назва, підпис, темп, повторів, мелодія, бас)
CAROLS = (
    ("shchedryk", "Щедрик", "Мотив Леонтовича (відомий як Carol of the Bells)", 150, 1, _SH_LEAD, _SH_BASS),
    ("lang", "Auld Lang Syne", "Шотландська пісня, якою зустрічають Новий рік", 84, 1, _LANG, ""),
    ("jingle", "Jingle Bells", "Класична зимова пісня", 150, 1, _JINGLE, ""),
    ("silent", "Тиха ніч", "Silent Night", 84, 1, _SILENT, ""),
    ("wish", "We Wish You a Merry Christmas", "Англійська колядка", 132, 2, _WISH, ""),
    ("deck", "Deck the Halls", "Валлійська мелодія", 128, 2, _DECK, ""),
)


def carol_audio(carol_id, volume):
    """PCM WAV у пам'яті: «музичний годинник». Рахується короткими порціями з паузами,
    щоб фоновий потік не відбирав процесор в анімації."""
    import io
    import wave
    from array import array
    carol = next(c for c in CAROLS if c[0] == carol_id)
    bpm, repeat = carol[3], carol[4]
    rate = 11025
    beat = 60.0 / bpm
    parts = []
    for text, gain in ((carol[5], 1.0), (carol[6], 0.8)):
        if text:
            parts.append((parse_score(" ".join([text] * repeat))[0], gain))
    bells = {}
    mark = [time.perf_counter()]

    def breathe():
        if time.perf_counter() - mark[0] > 0.002:
            time.sleep(0.012)                       # віддаємо процесор анімації
            mark[0] = time.perf_counter()

    def bell(hz):
        unit = bells.get(hz)
        if unit is None:
            w = math.tau * hz / rate
            slow = 3.0 if hz < 330 else 4.4
            unit = []
            for start in range(0, int(rate * 1.5), 1000):
                unit += [(math.sin(w * i) + 0.4 * math.sin(2 * w * i) + 0.12 * math.sin(3.01 * w * i))
                         * math.exp(-i / rate * slow) * min(1.0, i / 48)
                         for i in range(start, min(start + 1000, int(rate * 1.5)))]
                breathe()
            bells[hz] = unit
        return unit

    total = max(start + dur for notes, _ in parts for _, start, dur in notes) * beat
    buf = [0.0] * int((total + 1.6) * rate)
    for notes, gain in parts:
        for hz, start, beats in notes:
            a = int(start * beat * rate)
            unit = bell(hz)
            n = min(len(unit), int((beats * beat + 0.5) * rate))
            piece = unit[:n]
            if n < len(unit):                       # обрізана нота: коротке згасання без клацання
                fade = min(int(0.06 * rate), n)
                for k in range(fade):
                    piece[n - 1 - k] *= k / fade
            for k in range(0, n, 1500):
                buf[a + k:a + min(k + 1500, n)] = [x + y * gain for x, y in
                                                    zip(buf[a + k:a + min(k + 1500, n)], piece[k:k + 1500])]
                breathe()
    peak = max(max(buf), -min(buf)) or 1.0
    scale = max(0, min(100, volume)) / 100 * 0.7 / peak * 32767
    samples = array("h")
    for k in range(0, len(buf), 4000):
        samples.extend([int(v * scale) for v in buf[k:k + 4000]])
        breathe()
    if sys.byteorder == "big":
        samples.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.tobytes())
    return output.getvalue()


_CAROL_CACHE = {}
_CAROL_LOCK = threading.Lock()


def carol_audio_cached(carol_id, volume):
    """Мелодія детермінована: синтезуємо раз на мелодію й рівень гучності (кроки по 5 %)."""
    key = (carol_id, int(round(volume / 5.0)) * 5)
    with _CAROL_LOCK:                               # один синтез за раз, без дублів
        data = _CAROL_CACHE.get(key)
        if data is None:
            if len(_CAROL_CACHE) >= 8:
                _CAROL_CACHE.pop(next(iter(_CAROL_CACHE)))
            data = _CAROL_CACHE[key] = carol_audio(carol_id, key[1])
    return data


AURORA_PALETTES = {
    "mixed": ("#2dd4a0", "#38bdf8", "#a78bfa"),
    "green": ("#21dc93", "#67f7bc", "#1f9a86"),
    "purple": ("#9965ee", "#c8a4ff", "#713bc2"),
    "pink": ("#f269bb", "#ffa5da", "#bf4b97"),
}
SEASONAL_DEFAULTS = {
    "auto_update": True, "auto_update_install": False, "update_checked": "",
    "frost_on": False, "idle_frost": True, "cursor_snow": True, "crystal_on": True,
    "aurora_color": "mixed", "snowman_growth": False,
    "penguin_on": False, "squirrel_on": False, "reindeer_on": False,
    "santa_waves": True, "desktop_tree": False, "chimney_on": False,
    "tree_music": True, "ambient_kind": "off", "ambient_volume": 15,
    "carols_on": True, "carol_volume": 20,
    "melody_time": "", "auto_profiles": False, "all_monitors": False,
    "masnytsia_date": "", "work_minutes": 25, "break_minutes": 5,
}
SEASONAL_DEFAULTS.update({"carol_" + _c[0]: True for _c in CAROLS})
ADVENT_CARDS = (
    "З першим днем зими! Нехай у домі буде тепло.",
    "Сніжинка має шість променів завдяки будові кристалів льоду.",
    "Заваріть какао й подаруйте собі десять хвилин затишку.",
    "Чому сніговик усміхається? Бо всі його проблеми розтануть!",
    "Напишіть людині, з якою давно не спілкувалися.",
    "Зі святом Миколая! Нехай трапиться маленьке диво.",
    "Кожна добра справа — ще один вогник у зимовій темряві.",
    "Пінгвіни не живуть поруч із білими ведмедями в природі.",
    "Складіть список трьох приємних моментів цього року.",
    "Сніговик замовив морозиво. Сказав: це його тепла вечеря.",
    "Нехай сьогодні знайдеться час на улюблену мелодію.",
    "Свіжий сніг поглинає звук, тому після снігопаду тихіше.",
    "Подарунок не обов’язково купувати — можна зробити власноруч.",
    "Зробіть фото зимового неба й поділіться з другом.",
    "Що ельф пише у резюме? Великий досвід пакування!",
    "Подаруйте собі прогулянку та чашку гарячого чаю.",
    "Північне сяйво виникає, коли заряджені частинки взаємодіють з атмосферою.",
    "Подякуйте тому, хто зробив ваш рік кращим.",
    "Нехай сьогодні буде більше спокою, ніж поспіху.",
    "Чому ялинка не шиє? Всі її голки зайняті.",
    "Приготуйте щось смачне разом із близькими.",
    "Сніг відбиває багато сонячного світла — не забувайте про очі.",
    "Залиште теплу записку поруч із подарунком.",
    "Зі Святвечором! Затишку й світла вашій родині.",
    "З Різдвом! Миру, здоров’я й добрих зустрічей.",
)


def seasonal_profile(day, masnytsia_date=""):
    """Григоріанський календар; рухоме свято задається користувачем."""
    if day.month == 12 and 24 <= day.day <= 26:
        return "christmas"
    if (day.month == 12 and day.day >= 27) or (day.month == 1 and day.day <= 7):
        return "newyear"
    if day.strftime("%Y-%m-%d") == masnytsia_date:
        return "masnytsia"
    if day.month == 10 and day.day == 31:
        return "halloween"
    if 3 <= day.month <= 5:
        return "spring"
    return "winter" if day.month in (12, 1, 2) else "neutral"


def advent_unlocked(number, day):
    return 1 <= number <= 25 and day.month == 12 and number <= day.day


def event_due(event, day):
    try:
        date = datetime.date.fromisoformat(event["date"])
        return ((date.month, date.day) == (day.month, day.day)
                if event.get("annual", False) else date == day)
    except (ValueError, TypeError, KeyError):
        return False


def gift_price(text):
    """Ціна у копійках: без округлень двійкової арифметики."""
    try:
        amount = Decimal(str(text).strip().replace(",", "."))
        if not amount.is_finite() or amount < 0 or amount > Decimal("100000000"):
            raise ValueError("Ціна має бути від 0 до 100 000 000 грн.")
        cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError("Вкажіть не більше двох знаків після коми.")
        return int(cents)
    except (InvalidOperation, TypeError):
        raise ValueError("Вкажіть ціну числом, наприклад 250,50.") from None


def valid_clock(text):
    try:
        parts = text.split(":")
        return (len(parts) == 2 and all(len(p) == 2 and p.isdigit() for p in parts)
                and 0 <= int(parts[0]) < 24 and 0 <= int(parts[1]) < 60)
    except AttributeError:
        return False


class FestiveTimer:
    """Monotonic час: годинник Windows і пауза ефектів не впливають на таймер."""
    def __init__(self, work=25, rest=5):
        if not 1 <= work <= 180 or not 1 <= rest <= 60:
            raise ValueError("Робота: 1–180 хв; відпочинок: 1–60 хв.")
        self.work, self.rest = work * 60, rest * 60
        self.phase, self.remaining, self.deadline = "work", self.work, None

    def start(self, now):
        if self.deadline is None:
            self.deadline = now + self.remaining

    def pause(self, now):
        self.tick(now)
        if self.deadline is not None:
            self.remaining = max(0, self.deadline - now)
            self.deadline = None

    def reset(self):
        self.phase, self.remaining, self.deadline = "work", self.work, None

    def tick(self, now):
        if self.deadline is None:
            return False
        if now < self.deadline:
            self.remaining = self.deadline - now
            return False
        self.phase = "rest" if self.phase == "work" else "work"
        self.remaining = self.rest if self.phase == "rest" else self.work
        # Наступний етап запускає людина; не приховуємо завершення під час сну ПК.
        self.deadline = None
        return True


def monitor_rectangles():
    """Фізичні координати кожного монітора, включно з від’ємними."""
    if sys.platform != "win32":
        return []
    from ctypes import wintypes
    rectangles = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE,
                                       wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                       wintypes.LPARAM)
    def collect(handle, dc, rect, data):
        q = rect.contents
        rectangles.append((q.left, q.top, q.right, q.bottom))
        return True
    callback = callback_type(collect)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback, 0)
    return rectangles


def winter_audio(kind, volume, seconds=5):
    """Тихі синтезовані звуки, PCM WAV у пам’яті; жодних зовнішніх файлів."""
    import io
    import wave
    rate = 16000
    level = max(0, min(100, volume)) / 100 * 0.24
    buffer = bytearray()
    rnd = random.Random(17)
    smooth = 0.0
    notes = (659.25, 659.25, 659.25, 659.25, 659.25, 659.25,
             659.25, 783.99, 523.25, 587.33, 659.25)
    for i in range(int(rate * seconds)):
        t = i / rate
        noise = rnd.uniform(-1, 1)
        smooth = smooth * 0.985 + noise * 0.015
        if kind == "wind":
            v = smooth * 4 * (0.55 + 0.25 * math.sin(t * 1.7))
        elif kind == "snow":
            ph = t % 1.25
            v = noise * max(0, 1 - ph / 0.28) ** 2 * 0.5
        elif kind == "bells":
            ph = t % 1.8
            v = (math.sin(math.tau * 1319 * t) + 0.35 * math.sin(math.tau * 2638 * t)) * math.exp(-ph * 5) * 0.45
        else:
            index = min(len(notes) - 1, int(t / 0.38))
            ph = t % 0.38
            v = math.sin(math.tau * notes[index] * t) * min(1, ph * 80) * max(0, 1 - ph / 0.38) * 0.55
        fade = min(1, t / 0.04, max(0, seconds - t) / 0.08)
        buffer.extend(struct.pack("<h", int(max(-1, min(1, v * level * fade)) * 32767)))
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(buffer)
    return output.getvalue()


_AUDIO_CACHE = {}


def winter_audio_cached(kind, volume, seconds=5):
    """Звук детермінований, тому синтезуємо кожен варіант лише раз."""
    key = (kind, int(volume), seconds)
    data = _AUDIO_CACHE.get(key)
    if data is None:
        if len(_AUDIO_CACHE) > 8:
            _AUDIO_CACHE.clear()
        data = _AUDIO_CACHE[key] = winter_audio(kind, volume, seconds)
    return data


class SeasonalSnowApp(SnowApp):
    """Доповнення не замінюють існуючу гру, прогнози чи медіаплеєр."""
    def __init__(self):
        super().__init__()
        self.root.after(250, self.seasonal_tick)
        self.root.after(600, self.audio_tick)
        self.trace_once(self.carols_on, "self_carols_changed", lambda *a: self.carols_changed())

    def init_seasonal(self):
        self.seasonal_vars = {}
        for name, default in SEASONAL_DEFAULTS.items():
            cls = tk.BooleanVar if isinstance(default, bool) else tk.IntVar if isinstance(default, int) else tk.StringVar
            var = cls(master=self.root, value=default)
            setattr(self, name, var)
            self.seasonal_vars[name] = var
        self.festive_data = {"events": [], "gifts": [], "opened": {}}
        try:
            with open(os.path.join(data_dir(), "festive.json"), encoding="utf-8") as file:
                saved = json.load(file)
            if isinstance(saved, dict):
                for key, cls in (("events", list), ("gifts", list), ("opened", dict)):
                    if isinstance(saved.get(key), cls):
                        self.festive_data[key] = saved[key]
        except (OSError, ValueError):
            pass
        self.timer = FestiveTimer()
        self.pomo_window = None
        self.pomo_canvas = None
        self.pomo_text = tk.StringVar(master=self.root, value="25:00")
        self.pomo_phase = tk.StringVar(master=self.root, value="Робота")
        self.pomo_dots = []
        self.advent_window = None
        self.advent_message = tk.StringVar(master=self.root)
        self.advent_tiles = {}
        self._advent_day = None
        self._gifts_tree = None
        self._events_tree = None
        self._gift_total = tk.StringVar(master=self.root)
        self._impulses = {}
        self._crystals = {}
        self._mouse_down = False
        self._frost_age = {}
        self._frost_sig = None
        self._audio_meter = AudioMeter()
        self._ifrost = dict(p=0.0, stage=0, t=time.monotonic(), chk=0.0, idle=0.0, media=False,
                            mt=0.0, mv=False, geo=None, polys=None, haze=None)
        self._snowman_key = None
        self._tree_key = None
        self._house_key = None
        self._tree_lamps = []
        self._seasonal_sm = 0.0
        self._seasonal_day = None
        self._active_profile = None
        self._manual_profile = None
        self._event_seen = set()
        self._greeting_previous = None
        self._celebration_until = 0
        self._walkers = {}
        self._walker_sprites = {}
        self._walker_cur = {}
        self._cpos = {}
        self._reindeer_key = None
        self._smoke = []
        self._extra_monitors = {}
        self._monitor_poll = 0
        self._last_snow_frame = time.monotonic()
        self._audio_kind = None
        self._audio_bytes = None
        self._audio_queue = queue.Queue()
        self._audio_stop = threading.Event()       # «зупини звук» — будить відтворення миттєво
        self._audio_n = 0
        self._audio_thread = None
        self._melody_playing_until = 0
        self._melody_last = None
        self._carol_busy = False          # мелодію запитано або вона грає
        self._carol_gap = 0.0             # коли можна стартувати наступну
        self._carol_current = None
        self._carol_skip = False
        self.carol_now = tk.StringVar(master=self.root, value="")
        self._reindeer_until = 0
        self._reindeer_next = time.monotonic() + 15
        self._reindeer_place = None

    def saved_vars(self):
        data = super().saved_vars()
        data.update(getattr(self, "seasonal_vars", {}))
        return data

    def load_choices(self):
        if not hasattr(self, "seasonal_vars"):
            self.init_seasonal()
        super().load_choices()
        for key, choices in (("aurora_color", AURORA_PALETTES),
                             ("ambient_kind", ("off", "wind", "snow", "bells"))):
            if getattr(self, key).get() not in choices:
                getattr(self, key).set(SEASONAL_DEFAULTS[key])
        for key, lo, hi in (("ambient_volume", 0, 100), ("carol_volume", 0, 100), ("work_minutes", 1, 180),
                            ("break_minutes", 1, 60)):
            var = getattr(self, key)
            var.set(max(lo, min(hi, var.get())))

    def festive_save(self):
        path = os.path.join(data_dir(), "festive.json")
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as file:
                json.dump(self.festive_data, file, ensure_ascii=False, indent=2)
            os.replace(path + ".tmp", path)
            return True
        except OSError:
            from tkinter import messagebox
            messagebox.showerror("Збереження", "Не вдалося зберегти зміни. Перевірте доступ до папки Nimbo.", parent=self.root)
            return False

    def page_seasonal(self, parent):
        group = self.ui_group(parent, "Зимові ефекти")
        for title, detail, var in (
            ("Іній на вікнах", "Візерунок повільно росте вздовж видимих країв", self.frost_on),
            ("Іній на моніторі в простої",
             "Без руху мишки й клавіатури ~3 хв екран вкривається інієм; з відео чи музикою — ні",
             self.idle_frost),
            ("Сніг реагує на курсор", "Розлітається від миші; клік здіймає хмару без перехоплення кліків", self.cursor_snow),
            ("Кристалічні сніжинки", "Шість променів, різні відгалуження й повільне обертання", self.crystal_on),
            ("Сніговик із кучугури", "Ліпиться зі справді накопиченого снігу; навесні тане", self.snowman_growth),
            ("Ялинка на робочому столі", "Постійна ялинка з вогниками", self.desktop_tree),
            ("Вогники в ритм мелодії", "Синхронізація з вбудованою мелодією; для зовнішньої музики — пульсація", self.tree_music),
            ("Будиночок із комином", "Дим повільно здіймається поруч із ялинкою", self.chimney_on),
        ):
            self.ui_switch(self.ui_row(group, title, detail), var).pack()
        row = self.ui_row(group, "Зліпити сніговика", "Потрібен накопичений сніг на панелі завдань")
        self.ui_button(row, "Зліпити", self.sculpt_snowman).pack()
        row = self.ui_row(group, "Колір північного сяйва")
        self.ui_chips(row, [("mixed", "Різнокольорове"), ("green", "Зелене"),
                            ("purple", "Фіолетове"), ("pink", "Рожеве")],
                      self.aurora_color.get, self.aurora_color.set,
                      watch=(self.aurora_color,), cols=2).pack()
        self.ui_switch(self.ui_row(group, "Північне сяйво"), self.aurora, self.toggle_aurora).pack()
        group = self.ui_group(parent, "Живі істоти")
        for title, detail, var in (
            ("Пінгвін", "Гуляє над панеллю завдань", self.penguin_on),
            ("Білка", "Гуляє поруч із лисицею", self.squirrel_on),
            ("Північний олень", "Іноді стоїть на видимому краї вікна", self.reindeer_on),
            ("Вітання Санті", "Лисиця й елфи махають під час його польоту", self.santa_waves),
        ):
            self.ui_switch(self.ui_row(group, title, detail), var).pack()
        group = self.ui_group(parent, "Звуки")
        row = self.ui_row(group, "Зимове тло")
        self.ui_chips(row, [("off", "Тиша"), ("wind", "Вітер"), ("snow", "Сніг"), ("bells", "Дзвіночки")],
                      self.ambient_kind.get, self.ambient_kind.set, watch=(self.ambient_kind,), cols=2).pack()
        self.ui_slider_row(group, "Гучність", self.ambient_volume, 0, 100, lambda n: f"{int(n)} %")
        row = self.ui_row(group, "Різдвяна мелодія")
        self.ui_button(row, "Зупинити", self.stop_melody).pack(side="right", padx=(8, 0))
        self.ui_button(row, "Грати", self.play_melody).pack(side="right")
        row = self.ui_row(group, "Щоденний розклад", "ГГ:ХХ; порожнє поле — без розкладу")
        self.ui_entry(row, self.melody_time, width=8).pack(side="left")
        self.ui_button(row, "Зберегти", self.validate_schedule).pack(side="left", padx=(8, 0))
        group = self.ui_group(parent, "Новорічна музика")
        self.ui_switch(self.ui_row(group, "Грати новорічну музику",
                                  "Мелодії йдуть по колу; зимове тло на цей час мовчить. "
                                  "На весь екран, на паузі чи коли грає ваш плеєр — тиша"),
                       self.carols_on).pack()
        self.ui_slider_row(group, "Гучність музики", self.carol_volume, 0, 100, lambda n: f"{int(n)} %")
        row = self.ui_row(group, "Перемкнути мелодію")
        self.ui_button(row, "Далі", self.carol_next).pack(side="right")
        self.ui_note(group, var=self.carol_now).pack(anchor="w", padx=16, pady=(0, 6))
        for carol in CAROLS:
            self.ui_switch(self.ui_row(group, carol[1], carol[2]),
                           getattr(self, "carol_" + carol[0])).pack()
        group = self.ui_group(parent, "Сезони та монітори")
        self.ui_switch(self.ui_row(group, "Автоматичні профілі", "За локальною датою Windows"), self.auto_profiles).pack()
        row = self.ui_row(group, "Профіль зараз")
        self.ui_chips(row, [("christmas", "Різдво"), ("newyear", "Новий рік"),
                            ("masnytsia", "Масниця"), ("halloween", "Гелловін"), ("spring", "Весна")],
                      lambda: self._manual_profile or self._active_profile,
                      self.select_profile, cols=2).pack()
        row = self.ui_row(group, "Дата Масниці", "РРРР-ММ-ДД — задайте дату для свого календаря")
        self.ui_entry(row, self.masnytsia_date, width=12).pack(side="left")
        self.ui_button(row, "Зберегти", self.validate_masnytsia).pack(side="left", padx=(8, 0))
        self.ui_switch(self.ui_row(group, "Сніг і сяйво на всіх моніторах",
                                  "Додаткові екрани: сніг і сяйво; гра та віджети — на основному"), self.all_monitors).pack()
        self.ui_button(self.ui_row(group, "Автооновлення", "Нові збірки з GitHub: перевірка, встановлення, відкат"),
                       "Відкрити", lambda: self.show_page("update")).pack()

    def page_festive(self, parent):
        group = self.ui_group(parent, "Зимові віджети")
        self.ui_button(self.ui_row(group, "Адвент-календар", "1–25 грудня; майбутні дні закриті"),
                       "Відкрити", self.open_advent).pack()
        self.ui_button(self.ui_row(group, "Pomodoro", "Робота й відпочинок; час не залежить від паузи снігу"),
                       "Відкрити", self.open_pomodoro).pack()
        self.ui_slider_row(group, "Робота, хвилин", self.work_minutes, 1, 180, lambda n: str(int(n)))
        self.ui_slider_row(group, "Відпочинок, хвилин", self.break_minutes, 1, 60, lambda n: str(int(n)))
        self.ui_row(group, "Тривалість", "Нові значення застосовуються кнопкою «Скинути» у таймері.")
        group = self.ui_group(parent, "Події та дні народження")
        row = self.ui_block(group)
        from tkinter import ttk
        self._events_tree = ttk.Treeview(row, columns=("name", "date", "repeat"), show="headings", height=5)
        for key, title, width in (("name", "Ім’я / подія", 240), ("date", "Дата", 120), ("repeat", "Щороку", 75)):
            self._events_tree.heading(key, text=title)
            self._events_tree.column(key, width=width, stretch=key == "name")
        self._events_tree.pack(fill="x")
        buttons = self.ui_block(group)
        for text, fn in (("Додати", lambda: self.edit_event()), ("Змінити", lambda: self.edit_event(True)),
                         ("Видалити", self.delete_event)):
            self.ui_button(buttons, text, fn).pack(side="left", padx=(0, 8))
        group = self.ui_group(parent, "Список подарунків")
        row = self.ui_block(group)
        self._gifts_tree = ttk.Treeview(row, columns=("person", "gift", "cost", "bought"), show="headings", height=6)
        for key, title, width in (("person", "Кому", 140), ("gift", "Подарунок", 200),
                                  ("cost", "грн", 85), ("bought", "Куплено", 75)):
            self._gifts_tree.heading(key, text=title)
            self._gifts_tree.column(key, width=width, stretch=key in ("person", "gift"))
        self._gifts_tree.pack(fill="x")
        buttons = self.ui_block(group)
        for text, fn in (("Додати", lambda: self.edit_gift()), ("Змінити", lambda: self.edit_gift(True)),
                         ("Куплено / ні", self.toggle_bought), ("Видалити", self.delete_gift)):
            self.ui_button(buttons, text, fn).pack(side="left", padx=(0, 6))
        tk.Label(self.ui_block(group), textvariable=self._gift_total, bg=self.C["card"], fg=self.C["fg"],
                 font=self.ui_font(10)).pack(anchor="w")
        self.refresh_festive_lists()

    def refresh_festive_lists(self):
        for tree, key in ((self._events_tree, "events"), (self._gifts_tree, "gifts")):
            if tree is None or not tree.winfo_exists():
                continue
            tree.delete(*tree.get_children())
            for index, item in enumerate(self.festive_data[key]):
                if not isinstance(item, dict):
                    continue
                if key == "events":
                    values = (item.get("name", ""), item.get("date", ""), "Так" if item.get("annual") else "Ні")
                else:
                    cents = item.get("cents", 0)
                    if not isinstance(cents, int) or cents < 0:
                        cents = 0
                    values = (item.get("person", ""), item.get("gift", ""), f"{cents / 100:.2f}", "✓" if item.get("bought") else "—")
                tree.insert("", "end", iid=str(index), values=values)
        valid = [g for g in self.festive_data["gifts"] if isinstance(g, dict) and isinstance(g.get("cents"), int) and g["cents"] >= 0]
        total = sum(g["cents"] for g in valid)
        bought = sum(g["cents"] for g in valid if g.get("bought"))
        self._gift_total.set(f"Разом: {total / 100:.2f} грн · Куплено: {bought / 100:.2f} грн · Залишилось: {(total - bought) / 100:.2f} грн")

    def selected_festive(self, key):
        tree = self._events_tree if key == "events" else self._gifts_tree
        selected = tree.selection() if tree is not None else ()
        if not selected:
            from tkinter import messagebox
            messagebox.showinfo("Оберіть запис", "Спочатку оберіть рядок у списку.", parent=self.root)
            return None
        return int(selected[0])

    def festive_dialog(self, title):
        window = tk.Toplevel(self.root)
        window.title(title)
        window.configure(bg=self.C["card"])
        window.transient(self.root)
        window.grab_set()
        window.resizable(False, False)
        body = tk.Frame(window, bg=self.C["card"], padx=20, pady=20)
        body.pack()
        return window, body

    def dialog_field(self, body, label, value):
        var = tk.StringVar(master=self.root, value=value)
        tk.Label(body, text=label, bg=self.C["card"], fg=self.C["fg"], font=self.ui_font(10)).pack(anchor="w", pady=(8, 3))
        self.ui_entry(body, var, width=36).pack(fill="x")
        return var

    def edit_event(self, edit=False):
        index = self.selected_festive("events") if edit else None
        if edit and index is None:
            return
        item = self.festive_data["events"][index] if index is not None else {}
        window, body = self.festive_dialog("Подія / день народження")
        name = self.dialog_field(body, "Ім’я або назва події", item.get("name", ""))
        date = self.dialog_field(body, "Дата — РРРР-ММ-ДД", item.get("date", ""))
        annual = tk.BooleanVar(master=self.root, value=item.get("annual", False))
        tk.Checkbutton(body, text="Повторювати щороку", variable=annual, bg=self.C["card"], fg=self.C["fg"],
                       selectcolor=self.C["card"]).pack(anchor="w", pady=10)
        def save():
            from tkinter import messagebox
            try:
                day = datetime.date.fromisoformat(date.get().strip())
                if not name.get().strip():
                    raise ValueError()
            except ValueError:
                messagebox.showerror("Подія", "Вкажіть ім’я та дійсну дату РРРР-ММ-ДД.", parent=window)
                return
            record = {"name": name.get().strip()[:80], "date": day.isoformat(), "annual": annual.get()}
            old = list(self.festive_data["events"])
            if index is None:
                self.festive_data["events"].append(record)
            else:
                self.festive_data["events"][index] = record
            if not self.festive_save():
                self.festive_data["events"] = old
                return
            self.refresh_festive_lists()
            window.destroy()
        self.ui_button(body, "Зберегти", save, accent=True).pack(pady=(8, 0))

    def edit_gift(self, edit=False):
        index = self.selected_festive("gifts") if edit else None
        if edit and index is None:
            return
        item = self.festive_data["gifts"][index] if index is not None else {}
        window, body = self.festive_dialog("Подарунок")
        person = self.dialog_field(body, "Кому", item.get("person", ""))
        gift = self.dialog_field(body, "Що", item.get("gift", ""))
        cost = self.dialog_field(body, "Ціна, грн", f"{item.get('cents', 0) / 100:.2f}")
        bought = tk.BooleanVar(master=self.root, value=item.get("bought", False))
        tk.Checkbutton(body, text="Вже куплено", variable=bought, bg=self.C["card"], fg=self.C["fg"],
                       selectcolor=self.C["card"]).pack(anchor="w", pady=10)
        def save():
            from tkinter import messagebox
            try:
                cents = gift_price(cost.get())
                if not person.get().strip() or not gift.get().strip():
                    raise ValueError("Вкажіть, кому й що подарувати.")
            except ValueError as error:
                messagebox.showerror("Подарунок", str(error), parent=window)
                return
            record = {"person": person.get().strip()[:80], "gift": gift.get().strip()[:160],
                      "cents": cents, "bought": bought.get()}
            old = list(self.festive_data["gifts"])
            if index is None:
                self.festive_data["gifts"].append(record)
            else:
                self.festive_data["gifts"][index] = record
            if not self.festive_save():
                self.festive_data["gifts"] = old
                return
            self.refresh_festive_lists()
            window.destroy()
        self.ui_button(body, "Зберегти", save, accent=True).pack(pady=(8, 0))

    def delete_record(self, key):
        from tkinter import messagebox
        index = self.selected_festive(key)
        if index is None or not messagebox.askyesno("Видалити", "Видалити обраний запис?", parent=self.root):
            return
        old = list(self.festive_data[key])
        self.festive_data[key].pop(index)
        if not self.festive_save():
            self.festive_data[key] = old
        self.refresh_festive_lists()

    def delete_event(self):
        self.delete_record("events")

    def delete_gift(self):
        self.delete_record("gifts")

    def toggle_bought(self):
        index = self.selected_festive("gifts")
        if index is None:
            return
        record = self.festive_data["gifts"][index]
        old = record.get("bought", False)
        record["bought"] = not old
        if not self.festive_save():
            record["bought"] = old
        self.refresh_festive_lists()

    def open_advent(self):
        if self.advent_window is not None and self.advent_window.winfo_exists():
            self.advent_window.lift()
            return
        self.advent_window = tk.Toplevel(self.root)
        window = self.advent_window
        window.title("Зимовий адвент · 1–25 грудня")
        window.configure(bg=self.C["bg"])
        grid = tk.Frame(window, bg=self.C["bg"], padx=16, pady=16)
        grid.pack()
        self.advent_tiles = {}
        for number in range(1, 26):
            button = self.ui_button(grid, str(number), lambda n=number: self.open_advent_day(n))
            button.grid(row=(number - 1) // 5, column=(number - 1) % 5, padx=5, pady=5, ipadx=8, ipady=6)
            self.advent_tiles[number] = button
        tk.Label(window, textvariable=self.advent_message, bg=self.C["bg"], fg=self.C["fg"],
                 font=self.ui_font(12), wraplength=400, justify="center", padx=16, pady=16).pack()
        self.refresh_advent()

    def refresh_advent(self):
        day = datetime.date.today()
        self._advent_day = day
        for number, button in self.advent_tiles.items():
            if button.winfo_exists():
                opened = str(number) in self.festive_data["opened"].get(str(day.year), [])
                button.config(state="normal" if advent_unlocked(number, day) else "disabled",
                              text=f"{number} ✓" if opened else str(number))
        self.advent_message.set("Оберіть сьогоднішню або попередню картку." if day.month == 12 else "Календар відкриється 1 грудня.")

    def open_advent_day(self, number):
        day = datetime.date.today()
        if not advent_unlocked(number, day):
            return
        self.advent_message.set(ADVENT_CARDS[number - 1])
        key = str(day.year)
        opened = self.festive_data["opened"].setdefault(key, [])
        if str(number) not in opened:
            opened.append(str(number))
            if not self.festive_save():
                opened.remove(str(number))
        self.advent_tiles[number].config(text=f"{number} ✓" if str(number) in opened else str(number))

    def open_pomodoro(self):
        if self.pomo_window is not None and self.pomo_window.winfo_exists():
            self.pomo_window.lift()
            return
        window = tk.Toplevel(self.root)
        self.pomo_window = window
        window.title("Зимовий Pomodoro")
        window.configure(bg=self.C["card"])
        window.attributes("-topmost", True)
        window.geometry("330x280+60+100")
        tk.Label(window, textvariable=self.pomo_phase, bg=self.C["card"], fg=self.C["fg"], font=self.ui_font(12, True)).pack(pady=(14, 0))
        self.pomo_canvas = tk.Canvas(window, width=310, height=140, bg=self.C["card"], highlightthickness=0)
        self.pomo_canvas.pack()
        self.pomo_canvas.create_text(155, 65, text=self.pomo_text.get(), font=self.ui_font(38, True), fill=self.C["fg"], tags="timer")
        self.pomo_dots = [[random.uniform(5, 300), random.uniform(0, 140), random.uniform(0.5, 1.5)] for _ in range(20)]
        controls = tk.Frame(window, bg=self.C["card"])
        controls.pack(pady=10)
        for title, fn in (("▶", self.start_pomodoro), ("Ⅱ", self.pause_pomodoro), ("↺", self.reset_pomodoro)):
            self.ui_button(controls, title, fn).pack(side="left", padx=5)
        self.ui_button(window, "Закрити", window.destroy).pack()

    def start_pomodoro(self):
        self.timer.start(time.monotonic())

    def pause_pomodoro(self):
        self.timer.pause(time.monotonic())

    def reset_pomodoro(self):
        self.timer = FestiveTimer(self.work_minutes.get(), self.break_minutes.get())

    def validate_schedule(self):
        from tkinter import messagebox
        text = self.melody_time.get().strip()
        if text and not valid_clock(text):
            messagebox.showerror("Розклад", "Вкажіть час ГГ:ХХ, наприклад 18:30.", parent=self.root)
            return
        self.melody_time.set(text)
        self.save_now()
        self.say("Розклад збережено." if text else "Розклад вимкнено.")

    def validate_masnytsia(self):
        from tkinter import messagebox
        text = self.masnytsia_date.get().strip()
        try:
            if text:
                datetime.date.fromisoformat(text)
        except ValueError:
            messagebox.showerror("Дата", "Вкажіть дійсну дату РРРР-ММ-ДД.", parent=self.root)
            return
        self.masnytsia_date.set(text)
        self._active_profile = None
        self.save_now()
        self.say("Дату збережено.")

    def select_profile(self, key):
        self.auto_profiles.set(False)
        self._manual_profile = key
        self.apply_profile(key)

    def apply_profile(self, key):
        theme = {"christmas": "snow", "newyear": "snow", "masnytsia": "embers",
                 "halloween": "autumn", "spring": "sakura", "winter": "snow", "neutral": "none"}[key]
        self.no_weather = theme == "none"
        self.theme.set("snow" if theme == "none" else theme)
        self.root.after(300, lambda: self.ensure_play_snow(fill=True))
        self.aurora.set(key in ("christmas", "newyear", "winter"))
        self.desktop_tree.set(key in ("christmas", "newyear"))
        self.fx_santa.set(key == "christmas")
        self.fx_fire.set("ny" if key == "newyear" else "off")
        self.lights.set(key in ("christmas", "newyear", "winter"))
        self.on_theme()
        self.toggle_lights()
        self.toggle_aurora()
        self._active_profile = key
        self.update_state_text()

    def seasonal_tick(self):
        now = datetime.datetime.now()
        day = now.date()
        if self.auto_profiles.get():
            key = seasonal_profile(day, self.masnytsia_date.get())
            if key != self._active_profile or day != self._seasonal_day:
                self.apply_profile(key)
        self._seasonal_day = day
        if self.advent_window is not None and self.advent_window.winfo_exists() and self._advent_day != day:
            self.refresh_advent()
        if self.timer.tick(time.monotonic()):
            self.play_melody()
            from tkinter import messagebox
            title = "Час відпочинку!" if self.timer.phase == "rest" else "Можна повернутися до роботи!"
            self.root.after_idle(lambda text=title: messagebox.showinfo("Pomodoro", text, parent=self.pomo_window if self.pomo_window is not None and self.pomo_window.winfo_exists() else self.root))
        remaining = max(0, math.ceil(self.timer.remaining))
        self.pomo_text.set(f"{remaining // 60:02d}:{remaining % 60:02d}")
        self.pomo_phase.set(("❄ Робота" if self.timer.phase == "work" else "☕ Відпочинок") + (" · пауза" if self.timer.deadline is None else ""))
        if self.pomo_canvas is not None and self.pomo_canvas.winfo_exists():
            cv = self.pomo_canvas
            cv.itemconfig("timer", text=self.pomo_text.get())
            cv.delete("pomo_snow")
            if self.timer.deadline is not None and self.timer.phase == "work":
                for dot in self.pomo_dots:
                    dot[1] = (dot[1] + dot[2] * 3) % 140
                    cv.create_text(dot[0], dot[1], text="❄", fill=self.C["muted"], font=self.ui_font(9), tags="pomo_snow")
                cv.tag_raise("timer")
        due = [event for event in self.festive_data["events"] if isinstance(event, dict) and event_due(event, day)]
        unseen = [event for event in due if (day.isoformat(), event.get("name"), event.get("date")) not in self._event_seen]
        if unseen:
            for event in unseen:
                self._event_seen.add((day.isoformat(), event.get("name"), event.get("date")))
            if self._greeting_previous is None:
                self._greeting_previous = (self.name_text.get(), self.name_on.get(), self.name_auto.get())
            self.name_text.set(" · ".join(str(event.get("name", "")) for event in due)[:80])
            self.name_on.set(True)
            self.name_auto.set(False)
            self.on_name_change()
            self._celebration_until = time.monotonic() + 60
            if self.running and not self._quiet:
                self.fx_salute()
            self.say("Сьогодні: " + ", ".join(str(e.get("name", "")) for e in unseen))
            self.root.after_idle(lambda: self.show_event_notice(unseen))
        if self._greeting_previous is not None and time.monotonic() >= self._celebration_until:
            text, on, auto = self._greeting_previous
            self.name_text.set(text)
            self.name_on.set(on)
            self.name_auto.set(auto)
            self._greeting_previous = None
            self.on_name_change()
        clock = now.strftime("%H:%M")
        stamp = now.strftime("%Y-%m-%d %H:%M")
        if valid_clock(self.melody_time.get()) and clock == self.melody_time.get() and stamp != self._melody_last:
            self._melody_last = stamp
            self.play_melody()
        self.sync_monitors()
        # Прихований таймер і календар не потребують чотирьох перевірок за секунду.
        active_timer = (self.timer.deadline is not None and self.pomo_canvas is not None
                        and self.pomo_canvas.winfo_exists())
        self.root.after(250 if active_timer else 1000, self.seasonal_tick)

    def show_event_notice(self, events):
        from tkinter import messagebox
        messagebox.showinfo("Святкові події сьогодні", "\n".join("🎉 " + str(event.get("name", "")) for event in events), parent=self.root)

    def new_flake(self, initial=False):
        flake = super().new_flake(initial)
        if self.theme.get() == "snow" and flake.kind == "dot" and self.crystal_on.get():
            color = random.choice(THEME["snow"]["colors"])
            self.canvas.delete(flake.item)
            # одна ламана лінія замість 30 окремих: пікселі ті самі, а викликів Tk — у 30 разів менше
            flake.item = self.canvas.create_line(0, 0, 1, 1, fill=color, width=1, tags="flake")
            flake.extras = []
            self._crystals[flake.item] = random.choice((0.45, 0.6, 0.75))
            self.place(flake)
        return flake

    def rebuild(self):
        self._crystals.clear()
        self._cpos.clear()
        self._impulses.clear()
        super().rebuild()

    def place(self, flake, slant=0.0):
        branch = self._crystals.get(flake.item)
        if branch is None:
            super().place(flake, slant)
            return
        flake.rot += flake.spin * 0.16
        x, y = flake.x, flake.y
        cv = self.canvas
        last = self._cpos.get(flake.item)
        radius = flake.size * 1.8
        # У кристала 6 однакових променів. Перерахунок форми потрібен лише
        # коли край змістився від обертання хоча б на 0,15 пікселя.
        # Переміщення лишається щокадровим; розмір і гілочки не спрощуємо.
        if (last is not None and last[3] == flake.size and last[4] == branch
                and (last[5] > 0 or radius * abs(math.remainder(flake.rot - last[2], math.tau / 6)) < 0.15)):
            dx, dy = x - last[0], y - last[1]
            if dx or dy:
                self.canvas_geometry("move", flake.item, dx, dy)
            last[0], last[1] = x, y
            last[5] = max(0, last[5] - 1)
            return
        self._cpos[flake.item] = [x, y, flake.rot, flake.size, branch, 5]
        # Гілочки лежать під ±60° до променя — це напрямки сусідніх променів: потрібно лише
        # 6 пар sin/cos. Шлях: центр → промінь з двома парами гілочок → назад до центру.
        sixth = math.tau / 6
        c, s = math.cos(flake.rot), math.sin(flake.rot)
        h = 0.8660254037844386 * s
        i = 0.8660254037844386 * c
        dirs = ((c, s), (c / 2 - h, s / 2 + i), (-c / 2 - h, -s / 2 + i),
                (-c, -s), (-c / 2 + h, -s / 2 - i), (c / 2 + h, s / 2 - i))
        r26 = radius * 0.26
        pts = []
        for k in range(6):
            dx, dy = dirs[k]
            mx, my = dirs[(k - 1) % 6]
            px, py = dirs[(k + 1) % 6]
            pts += (x, y)
            for fraction in (branch, 0.85):
                bx, by = x + dx * radius * fraction, y + dy * radius * fraction
                pts += (bx, by, bx - mx * r26, by - my * r26, bx, by,
                        bx - px * r26, by - py * r26, bx, by)
            pts += (x + dx * radius, y + dy * radius)
        pts += (x, y)
        self.canvas_geometry("coords", flake.item, *pts)

    def draw_aurora(self):
        super().draw_aurora()
        colors = AURORA_PALETTES.get(self.aurora_color.get(), AURORA_PALETTES["mixed"])
        key = (tuple(self._aurora_items), tuple(colors))
        if key != getattr(self, "_aurora_palette_key", None):
            self._aurora_palette_key = key
            for index, item in enumerate(self._aurora_items):
                self.canvas.itemconfig(item, fill=colors[(index // 2) % 3])

    def sculpt_snowman(self):
        if not self.snow_mode() or not self.heap_on():
            self.say("Оберіть сніг і ввімкніть накопичення.")
            return
        available = sum(self.heap)
        if available < 15:
            self.say("Ще замало снігу — дочекайтеся кучугури.")
            return
        self.snowman_growth.set(True)
        self.collect_snowman(min(available, 120))
        self.draw_seasonal_snowman()

    def collect_snowman(self, amount):
        target = min(amount, max(0, 700 - self._seasonal_sm), sum(self.heap))
        remaining = target
        for index in sorted(range(len(self.heap)), key=lambda n: self.heap[n], reverse=True):
            take = min(self.heap[index], remaining)
            self.heap[index] -= take
            remaining -= take
            if remaining <= 0:
                break
        self._seasonal_sm += target - remaining
        if target > 10:
            self.heap_dirty = True

    def draw_seasonal_snowman(self):
        cv = self.canvas
        if self._seasonal_sm < 2:
            if self._snowman_key is not None:
                cv.delete("seasonal_snowman")
                self._snowman_key = None
            return
        scale = (self._seasonal_sm / 700) ** (1 / 3)
        x = self.W * 0.78
        y = self.surface(x)
        hidden = not self.over_apps.get() and self.box_under_window(x - 50, y - 130, x + 50, y)
        style = self.new_style()
        key = (round(scale * 60), round(x), round(y), hidden, self.theme.get(),
               tuple(style.values()))
        if key == self._snowman_key and (hidden or cv.find_withtag("seasonal_snowman")):
            return
        self._snowman_key = key
        cv.delete("seasonal_snowman")
        if not hidden:
            self.draw_snowman(x, y, (27 * scale, 19 * scale, 13 * scale), "seasonal_snowman", style)

    def cursor_effect(self):
        if not self.cursor_snow.get() or self.theme.get() != "snow" or self.no_weather:
            self._impulses.clear()
            return
        pointer = self.pointer_xy()
        if pointer is None:
            return
        px, py = pointer
        if sys.platform == "win32":
            down = bool(ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000)
        else:
            down = False
        eligible = 0 <= px < self.W and 0 <= py < self.floor and (self.over_apps.get() or not self.covered(px, py))
        if eligible and down and not self._mouse_down:
            for _ in range(28):
                angle = random.uniform(0, math.tau)
                self.spawn_chunk(px, py, math.cos(angle) * random.uniform(2, 8),
                                 math.sin(angle) * random.uniform(2, 8) - 2, 0, random.uniform(1, 3), soft=True)
        self._mouse_down = down
        imp = self._impulses
        if not eligible and not imp:
            return                               # курсор не над снігом і ніщо не розлітається
        for flake in self.flakes:
            v = imp.get(flake.item) if imp else None
            dx = flake.x - px
            if v is None:                        # дешевий відсів: більшість сніжинок далеко
                if not eligible or dx > 85 or dx < -85:
                    continue
                dy = flake.y - py
                if dy > 85 or dy < -85 or flake.hid:
                    continue
                vx = vy = 0.0
            else:
                vx, vy = v
                dy = flake.y - py
            if eligible and not flake.hid and -85 < dx < 85 and -85 < dy < 85:
                distance = math.hypot(dx, dy)
                if 0 < distance < 85:
                    force = (1 - distance / 85) * 1.8
                    vx += dx / distance * force
                    vy += dy / distance * force
            vx, vy = max(-12, min(12, vx)) * 0.88, max(-12, min(12, vy)) * 0.88
            flake.x += vx
            flake.y += vy
            if abs(vx) + abs(vy) > 0.03:
                imp[flake.item] = (vx, vy)
            elif v is not None:
                imp.pop(flake.item, None)

    def media_active(self):
        """Щось відтворюється: відео на весь екран, будь-який звук на виході чи плеєр у віджеті."""
        st = self._ifrost
        now = time.monotonic()
        if now - st["mt"] < 1.0:
            return st["mv"]
        st["mt"] = now
        v = False
        try:
            skip = {h for h in (self.overlay_hwnd, self.catcher_hwnd, self.countdown_hwnd,
                                self.clock_hwnd, self.forecast_hwnd, self.music_hwnd) if h}
            own = (self.ambient_kind.get() != "off" or self._carol_busy
                   or now < self._melody_playing_until)       # власні звуки Nimbo не рахуємо
            if foreground_fullscreen(skip):
                v = True
            elif self._music and len(self._music) > 2 and self._music[2]:
                v = True
            elif not own:
                pk = self._audio_meter.peak()
                v = pk is not None and pk > 0.003
        except Exception:
            v = False
        st["mv"] = v
        return v

    def step_idle_frost(self):
        """Довго без вводу — екран поволі вкривається інієм; рух, звук чи відео — іній тане."""
        st = self._ifrost
        now = time.monotonic()
        dt = min(0.5, now - st["t"])
        st["t"] = now
        eligible = (self.idle_frost.get() and self.theme.get() == "snow"
                    and not self.no_weather and not self._quiet)
        if eligible and now - st["chk"] >= 0.5:
            st["chk"] = now
            idle = input_idle_seconds()
            if idle is None:                              # запасний шлях — лише курсор
                p_ = self.pointer_xy()
                if p_ is not None:
                    q_ = (p_[0] // 4, p_[1] // 4)
                    if q_ != getattr(self, "_ptr_q", None):
                        self._ptr_q, self._ptr_t = q_, now
                idle = now - getattr(self, "_ptr_t", now)
            st["idle"] = idle
            # звук питаємо лише коли іній от-от почнеться або вже росте
            st["media"] = self.media_active() if (idle >= IDLE_FROST_AFTER - 5 or st["p"] > 0) else False
        want = eligible and st["idle"] >= IDLE_FROST_AFTER and not st["media"]
        p = st["p"]
        if want:
            p = min(1.0, p + dt / IDLE_FROST_GROW)
        elif p > 0:
            p = max(0.0, p - dt / IDLE_FROST_MELT)
        st["p"] = p
        stage = int(math.ceil(p * 32)) if p > 0 else 0
        if stage != st["stage"]:
            st["stage"] = stage
            self.draw_idle_frost(stage / 32.0)

    def prepare_idle_frost(self):
        """Нова «картинка» інію: випадкові краї й кристали-папороті (щоразу інші)."""
        rnd = random.Random()
        W, H = self.W, self.H
        n = 40
        noise = [rnd.random() for _ in range(n + 1)]

        def fern(x, y, ang, L, depth):
            x2, y2 = x + math.cos(ang) * L, y + math.sin(ang) * L
            segs = [(x, y, x2, y2)]
            if depth > 0:
                for k in (0.35, 0.6, 0.85):
                    bx, by = x + (x2 - x) * k, y + (y2 - y) * k
                    for sg in (-1, 1):
                        segs += fern(bx, by, ang + sg * 1.0, L * 0.38 * (1.1 - k * 0.5), depth - 1)
            return segs

        crystals = []
        m = min(W, H)
        count = 44
        order = list(range(count))
        rnd.shuffle(order)
        for i in range(count):
            side, u = rnd.randrange(4), rnd.random()
            x, y = ((W * u, 0), (W, H * u), (W * u, H), (0, H * u))[side]
            base = (math.pi / 2, math.pi, -math.pi / 2, 0.0)[side]      # всередину екрана
            ang = base + rnd.uniform(-0.8, 0.8)
            segs = fern(x, y, ang, rnd.uniform(0.05, 0.12) * m, 2)
            crystals.append(dict(th=0.04 + 0.86 * order[i] / count, segs=segs, ids=None))
        self._ifrost["geo"] = dict(noise=noise, crystals=crystals)

    def idle_band(self, side, d, noise):
        """Багатокутник смуги інію вздовж краю екрана (глибина d, рваний внутрішній край)."""
        W, H = self.W, self.H
        n = len(noise) - 1
        edge = ((lambda u: (W * u, 0.0)), (lambda u: (float(W), H * u)),
                (lambda u: (W * u, float(H))), (lambda u: (0.0, H * u)))[side]
        nx, ny = ((0, 1), (-1, 0), (0, -1), (1, 0))[side]
        a, b = edge(0.0), edge(1.0)
        pts = [a[0], a[1], b[0], b[1]]
        for i in range(n, -1, -1):
            u = i / n
            f = d * (0.4 + 0.9 * noise[i]) * (1 + 1.1 * (1 - 2 * min(u, 1 - u)) ** 2)
            x, y = edge(u)
            pts += [x + nx * f, y + ny * f]
        return pts

    def draw_idle_frost(self, p):
        cv = self.canvas
        st = self._ifrost
        if p <= 0:
            cv.delete("idle_frost")
            st["geo"], st["polys"], st["haze"] = None, None, None
            return
        if st["geo"] is None:
            self.prepare_idle_frost()
        geo = st["geo"]
        maxd = 0.2 * min(self.W, self.H)
        if st["polys"] is None:
            st["polys"] = [cv.create_polygon(0, 0, 0, 0, 0, 0, fill=col, stipple=stip, outline="",
                                             tags="idle_frost")
                           for col, stip in (("#cfe8f5", "gray25"), ("#eaf7ff", "gray50"))
                           for _ in range(4)]
        for layer in (0, 1):
            d = p * maxd * (1.0 if layer == 0 else 0.55)
            for side in range(4):
                cv.coords(st["polys"][layer * 4 + side], *self.idle_band(side, d, geo["noise"]))
        for c in geo["crystals"]:                       # кристали з'являються по одному й зникають при таненні
            if p >= c["th"] and c["ids"] is None:
                c["ids"] = [cv.create_line(*sg, fill="#eaf8ff", width=1, tags="idle_frost")
                            for sg in c["segs"]]
            elif p < c["th"] and c["ids"] is not None:
                for it in c["ids"]:
                    cv.delete(it)
                c["ids"] = None
        if p >= 0.55 and st["haze"] is None:             # легка паволока на всьому екрані
            st["haze"] = cv.create_rectangle(0, 0, self.W, self.H, fill="#dff1fb", stipple="gray12",
                                             outline="", tags="idle_frost")
        elif p < 0.55 and st["haze"] is not None:
            cv.delete(st["haze"])
            st["haze"] = None
        cv.tag_raise("idle_frost")

    def draw_frost(self):
        cv = self.canvas
        if not self.frost_on.get() or self.theme.get() != "snow" or self.no_weather:
            if self._frost_sig is not None:
                cv.delete("seasonal_frost")
                self._frost_sig = None
            self._frost_age.clear()
            return
        shown = [(z, w) for z, w in enumerate(self.wins)
                 if not (w[3] <= 0 or w[1] >= self.W or w[4] <= 0 or w[2] >= self.H)]
        for _, w in shown:
            self._frost_age[w[0]] = min(1.0, self._frost_age.get(w[0], 0.0) + 0.003)
        active = {w[0] for _, w in shown}
        self._frost_age = {k: v for k, v in self._frost_age.items() if k in active}
        # перемальовуємо лише коли вікна змінились або іній помітно підріс
        sig = tuple((z, w, int(self._frost_age[w[0]] * 40)) for z, w in shown)
        if sig == self._frost_sig:
            return
        self._frost_sig = sig
        cv.delete("seasonal_frost")
        for z, (hwnd, left, top, right, bottom) in shown:
            age = self._frost_age[hwnd]
            rng = random.Random(hwnd)
            for corner_x, corner_y, sx, sy in ((left + 2, top + 2, 1, 1), (right - 2, top + 2, -1, 1),
                                               (left + 2, bottom - 2, 1, -1), (right - 2, bottom - 2, -1, -1)):
                for stem in range(7):
                    angle = rng.uniform(0.12, 1.44)
                    length = rng.uniform(16, 58) * age
                    dx, dy = sx * math.cos(angle), sy * math.sin(angle)
                    x, y = corner_x + dx * length, corner_y + dy * length
                    bounds = (min(corner_x, x) - 2, min(corner_y, y) - 2, max(corner_x, x) + 2, max(corner_y, y) + 2)
                    if not self.blocked_above_box(*bounds, z):
                        cv.create_line(corner_x, corner_y, x, y, fill="#dbf5ff", width=1, stipple="gray50", tags="seasonal_frost")
                        for ratio in (0.35, 0.6, 0.82):
                            bx, by = corner_x + dx * length * ratio, corner_y + dy * length * ratio
                            for sign in (-1, 1):
                                a = angle + sign * 0.7
                                ex, ey = bx - sx * math.cos(a) * length * 0.2, by - sy * math.sin(a) * length * 0.2
                                if not self.blocked_above_box(min(bx, ex), min(by, ey), max(bx, ex), max(by, ey), z):
                                    cv.create_line(bx, by, ex, ey, fill="#b6dfee", width=1, tags="seasonal_frost")


    def draw_walker(self, kind, x, y, direction, phase):
        """Кожна поза малюється один раз; далі потрібну лише показуємо й пересуваємо."""
        cv = self.canvas
        base = "seasonal_" + kind
        cache = self._walker_sprites.setdefault(kind, {})
        cur = self._walker_cur.get(kind)
        if not self.over_apps.get() and self.box_under_window(x - 40, y - 62, x + 40, y):
            if cur:
                cv.itemconfigure(cur, state="hidden")
                self._walker_cur[kind] = None
            return
        step = int(phase / math.tau * 8) % 8
        pose = (direction, step)
        spr = cache.get(pose)
        if spr is None:
            ptag = "%s_%d_%d" % (base, direction + 1, step)
            self.paint_walker(kind, x, y, direction, step * math.tau / 8, (base, ptag))
            spr = cache[pose] = [ptag, x, y]
        elif x != spr[1] or y != spr[2]:
            cv.move(spr[0], x - spr[1], y - spr[2])
            spr[1], spr[2] = x, y
        if cur != spr[0]:
            if cur:
                cv.itemconfigure(cur, state="hidden")
            cv.itemconfigure(spr[0], state="normal")
            self._walker_cur[kind] = spr[0]

    def paint_walker(self, kind, x, y, direction, phase, tag):
        cv = self.canvas
        hm = self.hxmix
        d = direction
        sw = math.sin(phase)

        def X(o):
            return x + d * o

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(X(cx) - rx, y + cy - ry, X(cx) + rx, y + cy + ry, fill=fill,
                           outline=outline, tags=tag)

        def poly(pts, fill, outline="", smooth=False):
            cv.create_polygon(*[v for px, py in pts for v in (X(px), y + py)], fill=fill,
                              outline=outline, smooth=smooth, tags=tag)

        if kind == "penguin":
            tilt = sw * 2.2                                  # перевальцем
            ink, ink_l, belly, beak = "#1d2b3a", "#35506a", "#f7fbff", "#ffb02e"
            oval(1, 0, 17, 2.6, "#8ea2c9")
            for sg in (-1, 1):                               # лапки по черзі
                lift = max(0.0, sg * sw) * 2.5
                poly([(sg * 6 - 5, -1 - lift), (sg * 6 + 4, -3.4 - lift), (sg * 6 + 8, -0.4 - lift),
                      (sg * 6 + 1, 1 - lift)], beak, "#c77a12", smooth=True)
            poly([(-13 + tilt * .3, -8), (-15 + tilt, -30), (-9 + tilt, -46), (9 + tilt, -47),
                  (15 + tilt, -30), (13 + tilt * .3, -7), (0, -1.5)], ink, "#0f1822", smooth=True)
            poly([(8 + tilt, -45), (14 + tilt, -30), (12 + tilt * .3, -8), (5, -4), (9, -24)],
                 ink_l, smooth=True)
            poly([(-7 + tilt * .4, -6), (-9 + tilt, -27), (-3 + tilt, -37), (6 + tilt, -37),
                  (11 + tilt, -26), (9 + tilt * .4, -6), (1, -3)], belly, smooth=True)
            poly([(5 + tilt, -34), (10 + tilt, -26), (8.5 + tilt * .4, -8), (5, -6), (7, -22)],
                 "#dbe7f5", smooth=True)
            flap = sw * 5
            poly([(-13 + tilt, -32), (-23 + tilt, -17 + flap), (-19 + tilt, -13 + flap),
                  (-12 + tilt * .5, -22)], ink, "#0f1822", smooth=True)      # крило позаду
            poly([(13 + tilt, -32), (22 + tilt, -17 - flap), (18 + tilt, -13 - flap),
                  (12 + tilt * .5, -22)], ink_l, "#0f1822", smooth=True)
            hx_, hy_ = 2 + tilt * 1.2, -46
            oval(hx_, hy_, 12.5, 11.5, ink, "#0f1822")
            oval(hx_ + 4.5, hy_ + 1.5, 7.2, 7.4, belly)                       # біла щічка
            oval(hx_ - 3.5, hy_ + 2.5, 4.4, 5.2, belly)
            for ex in (-3.2, 5.6):
                oval(hx_ + ex, hy_ - 0.6, 2.1, 2.5, "#16202b")
                oval(hx_ + ex + 0.6, hy_ - 1.4, 0.8, 0.9, "#ffffff")
            oval(hx_ + 8.6, hy_ + 3.6, 2.4, 1.5, "#ffb9c4")
            poly([(hx_ - 0.5, hy_ + 2.2), (hx_ + 9, hy_ + 4.4), (hx_ - 0.5, hy_ + 6.4)], beak,
                 "#c77a12")
            poly([(hx_ - 0.5, hy_ + 4.4), (hx_ + 9, hy_ + 4.4), (hx_ - 0.5, hy_ + 6.4)], "#e58a12")
            # шарф і шапочка
            poly([(-11 + tilt, -37.5), (0 + tilt, -34.5), (12 + tilt, -37.5), (12 + tilt, -33.5),
                  (0 + tilt, -30.5), (-11 + tilt, -33.5)], "#e63946", "#a81d2a", smooth=True)
            poly([(-8 + tilt, -34), (-3.5 + tilt, -33), (-5.5 + tilt + sw, -22), (-10.5 + tilt + sw, -23)],
                 "#e63946", "#a81d2a")
            cv.create_line(X(-9.6 + tilt + sw * .6), y - 27.5, X(-4.8 + tilt + sw * .6), y - 26.5,
                           fill="#ffd9dc", width=2, tags=tag)
            poly([(hx_ - 10.5, hy_ - 5.5), (hx_ - 7, hy_ - 13.5), (hx_ + 1, hy_ - 16),
                  (hx_ + 8, hy_ - 12.5), (hx_ + 10.5, hy_ - 5.5)], "#3a86ff", "#2a62c4", smooth=True)
            cv.create_rectangle(X(hx_ - 11), y + hy_ - 8, X(hx_ + 11), y + hy_ - 4.5,
                                fill="#f4f7ff", outline="#c9d6e6", tags=tag)
            oval(hx_ + 0.5, hy_ - 17, 3.4, 3.4, "#ffffff", "#c9d6e6")
        else:
            fur, fur_d, fur_l, cream = "#c96a2c", "#8e4518", "#e99350", "#fff0dc"
            bob = abs(sw) * 3
            y -= bob
            oval(-2, bob, 22, 2.6, "#8ea2c9")
            wag = math.cos(phase) * 3
            # пишний хвіст знаком питання
            poly([(-9, -10), (-26, -8), (-36 + wag, -26), (-33 + wag, -47), (-20 + wag, -58),
                  (-8 + wag, -52), (-8 + wag, -42), (-17 + wag, -44), (-21, -32), (-12, -22)],
                 fur_d, "#6b3110", smooth=True)
            poly([(-12, -12), (-24, -12), (-31 + wag, -27), (-29 + wag, -44), (-20 + wag, -53),
                  (-12 + wag, -49), (-14 + wag, -46), (-21 + wag, -46), (-25, -32), (-16, -20)],
                 fur, smooth=True)
            poly([(-20, -16), (-27 + wag, -29), (-25 + wag, -43), (-20 + wag, -49),
                  (-23 + wag, -38), (-22, -28)], fur_l, smooth=True)
            for sg, col in ((-1, fur_d), (1, fur)):          # задні лапи
                st = sg * sw * 4
                poly([(-6 + sg * 2, -12), (2 + sg * 2, -12), (4 + st, -1), (9 + st, -1),
                      (9 + st, 1), (-3 + st, 1)], col, "#6b3110", smooth=False)
            poly([(-13, -8), (-14, -22), (-6, -31), (7, -30), (13, -20), (10, -7), (-2, -4)],
                 fur, "#8e4518", smooth=True)
            poly([(1, -7), (0, -19), (6, -26), (11, -20), (9, -8)], cream, smooth=True)
            hx_, hy_ = 13, -33
            poly([(hx_ - 5, hy_ - 7), (hx_ - 7, hy_ - 19), (hx_ - 4, hy_ - 22), (hx_ + 1, hy_ - 9)],
                 fur_d, "#6b3110")                           # вушко з китицею
            poly([(hx_ - 4.2, hy_ - 9), (hx_ - 5.4, hy_ - 16), (hx_ - 1.2, hy_ - 10)], "#f3b79a")
            oval(hx_, hy_, 10.5, 9.5, fur, "#8e4518")
            oval(hx_ + 4.5, hy_ + 3.2, 6.5, 5.2, cream)
            oval(hx_ + 3.4, hy_ - 2.2, 2.3, 2.6, "#1b1410")
            oval(hx_ + 4.1, hy_ - 3.1, 0.9, 0.9, "#ffffff")
            oval(hx_ + 10.2, hy_ + 0.6, 1.7, 1.4, "#2a1a14")
            oval(hx_ + 4.8, hy_ + 3.6, 2.2, 1.4, "#ffb9a8")
            # лапки тримають жолудь
            cv.create_line(X(5), y - 21, X(14), y - 18, fill=fur_d, width=4, capstyle="round",
                           tags=tag)
            oval(16, -17.5, 3.6, 4.2, "#c98a3a", "#8a5a1e")
            poly([(12, -19), (16, -23.5), (20, -19)], "#7a4a1e", "#4d2c0e", smooth=True)
            cv.create_line(X(16), y - 23, X(16.6), y - 25.5, fill="#4d2c0e", width=2, tags=tag)

    def step_wildlife(self):
        for kind, var, speed in (("penguin", self.penguin_on, 1.0), ("squirrel", self.squirrel_on, 2.2)):
            if not var.get():
                if self._walker_sprites.get(kind):
                    self.canvas.delete("seasonal_" + kind)
                    self._walker_sprites[kind] = {}
                    self._walker_cur[kind] = None
                self._walkers.pop(kind, None)
                continue
            state = self._walkers.setdefault(kind, {"x": self.W * 0.25, "d": 1, "phase": 0.0})
            state["x"] += state["d"] * speed
            state["phase"] += 0.15
            if state["x"] < 38 or state["x"] > self.W - 38:
                state["d"] *= -1
                state["x"] = max(38, min(self.W - 38, state["x"]))
            self.draw_walker(kind, state["x"], self.surface(state["x"]), state["d"], state["phase"])
        self.draw_reindeer()
        self.canvas.delete("seasonal_wave")
        santa = self.santa_waves.get() and any(o.get("kind") == "santa" for o in self._fx)
        if santa:
            if self.fox is not None:
                x, y = self.fox["x"], self.fox["y"]
                self.wave_arm(x + 12, y - 25, "seasonal_wave")
            for el in (self.elf or {}).get("elves", []):
                self.wave_arm(el["x"], self.floor - 20, "seasonal_wave")

    def wave_arm(self, x, y, tag):
        if not self.over_apps.get() and self.box_under_window(x - 4, y - 24, x + 24, y + 4):
            return
        swing = math.sin(self.frame * 0.32) * 10
        self.canvas.create_line(x, y, x + 12, y - 10, x + 12 + swing, y - 24,
                                fill="#e9c596", width=4, capstyle="round", tags=tag)

    def draw_reindeer(self):
        cv = self.canvas
        tag = "seasonal_reindeer"
        now = time.monotonic()
        key = None
        if self.reindeer_on.get():
            if now >= self._reindeer_next:
                ledges = [ledge for ledge in self.ledges.values() if ledge.right - ledge.left > 100]
                if ledges:
                    ledge = random.choice(ledges)
                    self._reindeer_place = ledge.hwnd
                    self._reindeer_until = now + 12
                self._reindeer_next = now + random.uniform(35, 70)
            ledge = self.ledges.get(self._reindeer_place)
            if ledge is not None and now < self._reindeer_until:
                x, y = ledge.right - 45, ledge.top
                if not self.blocked_above_box(x - 38, y - 75, x + 35, y, ledge.z):
                    key = (round(x), round(y))
        if key == self._reindeer_key:
            return                               # стоїть на місці — нічого не перемальовуємо
        self._reindeer_key = key
        cv.delete(tag)
        if key is not None:
            self.draw_reindeer_model(key[0], key[1], tag)

    def draw_reindeer_model(self, x, y, tag):
        """Олень Рудольф: гіллясті роги, червоний ніс, упряж із дзвіночком."""
        cv = self.canvas
        fur, fur_d, fur_l, cream = "#a06a3c", "#6b4424", "#c08a56", "#f3e3c8"
        horn, hoof = "#e3c995", "#2b2019"
        breath = 0.0

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(x + cx - rx, y + cy - ry, x + cx + rx, y + cy + ry, fill=fill,
                           outline=outline, tags=tag)

        def poly(pts, fill, outline="", smooth=False):
            cv.create_polygon(*[v for px, py in pts for v in (x + px, y + py)], fill=fill,
                              outline=outline, smooth=smooth, tags=tag)

        def line(pts, fill, width):
            cv.create_line(*[v for px, py in pts for v in (x + px, y + py)], fill=fill,
                           width=width, capstyle="round", joinstyle="round", tags=tag)

        for lx, col in ((-17, fur_d), (4, fur_d), (-23, fur), (10, fur)):      # ноги з копитцями
            line([(lx, -22), (lx + 1, -10), (lx, -3)], col, 5)
            poly([(lx - 3, -4), (lx + 3, -4), (lx + 3.6, 0), (lx - 3.6, 0)], hoof)
        poly([(-28, -37), (-31, -44), (-26, -41)], cream, fur_d)                # хвостик
        poly([(-28, -26), (-28, -38), (-14, -42 - breath * .5), (6, -41), (16, -34), (14, -22),
              (-2, -17 + breath * .4), (-18, -19)], fur, fur_d, smooth=True)
        poly([(-22, -22), (-10, -19), (4, -19), (11, -23), (2, -17), (-14, -18)], cream,
             smooth=True)
        for sx, sy in ((-17, -35), (-10, -37), (-4, -34), (-13, -30)):          # плямки
            oval(sx, sy, 1.5, 1.2, fur_l)
        poly([(6, -38), (10, -52), (22, -56), (24, -44), (16, -28), (8, -26)], fur, fur_d,
             smooth=True)                                                       # шия
        line([(9, -41), (14, -36), (20, -39)], "#c0392b", 4)                    # упряж
        oval(14.5, -33.5, 2.6, 2.6, "#ffd166", "#b8862b")
        oval(14.5, -32.6, 0.8, 0.8, "#7a5a12")
        for ax, back in ((15, True), (23, False)):                              # роги
            col = "#c9ad78" if back else horn
            line([(ax, -62), (ax - 3, -72), (ax - 2, -80)], col, 3)
            line([(ax - 2, -69), (ax - 9, -75)], col, 2)
            line([(ax - 2.6, -74), (ax + 4, -80)], col, 2)
            line([(ax - 1, -66), (ax + 5, -71)], col, 2)
        poly([(12, -60), (5, -66), (11, -55)], fur_d, "#4d2f17")                # вухо
        poly([(10.5, -59.5), (7, -63.5), (10.5, -56.5)], "#f0b9a0")
        poly([(10, -52), (13, -63), (24, -65), (36, -57), (38, -50), (33, -44), (20, -44)],
             fur, fur_d, smooth=True)                                           # голова
        poly([(26, -52), (36, -55), (37.5, -50), (33, -45.5), (25, -46)], cream, smooth=True)
        oval(21.5, -56.5, 2.3, 2.6, "#1c1612")
        oval(22.2, -57.4, 0.9, 0.9, "#ffffff")
        oval(24, -51, 2.6, 1.7, "#e9a58e")
        line([(28, -47.5), (32, -46.8)], "#6b4424", 1)
        oval(37, -53.5, 4.2, 4.2, "#ff9a9a")                                    # сяйво носа
        oval(37, -53.5, 3.1, 3.1, "#e5383b", "#a81d2a")
        oval(36, -54.6, 1.0, 1.0, "#ffd6d6")

    def draw_house_model(self, hx, y, tag):
        """Зруб під сніговою шапкою: цегляний комин, бурульки, тепле вікно, двері з вінком."""
        cv = self.canvas

        def rect(x0, y0, x1, y1, fill, outline=""):
            cv.create_rectangle(hx + x0, y + y0, hx + x1, y + y1, fill=fill, outline=outline,
                                tags=tag)

        def poly(pts, fill, outline="", smooth=False):
            cv.create_polygon(*[v for px, py in pts for v in (hx + px, y + py)], fill=fill,
                              outline=outline, smooth=smooth, tags=tag)

        def oval(cx, cy, rx, ry, fill, outline=""):
            cv.create_oval(hx + cx - rx, y + cy - ry, hx + cx + rx, y + cy + ry, fill=fill,
                           outline=outline, tags=tag)

        snow, snow_d = "#f6fbff", "#c7d9ee"
        oval(4, 0, 46, 4, "#8ea2c9")
        # комин (дим виходить із його верхівки)
        rect(11, -80, 24, -44, "#a4513a", "#6e2f20")
        for ry in (-74, -68, -62, -56, -50):
            cv.create_line(hx + 11, y + ry, hx + 24, y + ry, fill="#6e2f20", tags=tag)
            off = 15 if (ry // 6) % 2 else 20
            cv.create_line(hx + off, y + ry, hx + off, y + ry + 6, fill="#6e2f20", tags=tag)
        rect(20, -80, 24, -44, "#86402c")
        poly([(8, -80), (10, -85), (17, -87), (25, -85), (27, -80)], snow, snow_d, smooth=True)
        # стіни зі зрубу
        rect(-33, -46, 33, 0, "#8a5a33", "#4e2f17")
        for ly in range(-46, 0, 8):
            rect(-33, ly, 33, ly + 8, "#93623a" if (ly // 8) % 2 else "#855530", "#5e3a1d")
            cv.create_line(hx - 32, y + ly + 2, hx + 32, y + ly + 2, fill="#a97848", tags=tag)
        rect(22, -46, 33, 0, "#6b4424")
        for ly in range(-46, 0, 8):                                   # торці колод по кутах
            for ex in (-35, 35):
                oval(ex, ly + 4, 3.6, 3.8, "#b9895a", "#5e3a1d")
                oval(ex, ly + 4, 1.4, 1.5, "#8a5a33")
        # фронтон і дах зі снігом
        poly([(-33, -46), (0, -74), (33, -46)], "#7a4d2a", "#4e2f17")
        oval(0, -56, 4.2, 4.2, "#ffd78a", "#5e3a1d")
        cv.create_line(hx - 4, y - 56, hx + 4, y - 56, fill="#5e3a1d", tags=tag)
        cv.create_line(hx, y - 60, hx, y - 52, fill="#5e3a1d", tags=tag)
        poly([(-45, -43), (0, -82), (45, -43), (40, -39), (0, -73), (-40, -39)], "#5b3a22",
             "#3b2412")
        poly([(-47, -44), (-30, -60), (-12, -76), (0, -86), (12, -76), (30, -60), (47, -44),
              (43, -41), (30, -52), (14, -66), (0, -77), (-14, -66), (-30, -52), (-43, -41)],
             snow, snow_d, smooth=True)
        poly([(2, -84), (14, -74), (32, -58), (46, -44), (43, -41.5), (30, -53), (14, -67),
              (2, -77)], "#dfeaf7", smooth=True)
        for ix, ln in ((-38, 7), (-31, 5), (-24, 9), (27, 6), (34, 9), (40, 5)):   # бурульки
            top = -43 - (47 - abs(ix)) * 0.42
            poly([(ix - 1.6, top), (ix + 1.6, top), (ix, top + ln)], "#d9efff", "#a9cdea")
        # вікно, що світиться
        rect(-26, -34, -6, -14, "#ffd78a", "#4e2f17")
        rect(-25, -33, -7, -26, "#ffe9b3")
        cv.create_line(hx - 16, y - 34, hx - 16, y - 14, fill="#4e2f17", width=2, tags=tag)
        cv.create_line(hx - 26, y - 24, hx - 6, y - 24, fill="#4e2f17", width=2, tags=tag)
        poly([(-28, -14), (-4, -14), (-5, -10), (-27, -10)], snow, snow_d, smooth=True)
        poly([(-27, -35), (-16, -39), (-5, -35), (-6, -33), (-26, -33)], snow, snow_d,
             smooth=True)
        # двері з вінком
        rect(8, -30, 24, 0, "#9c3b2e", "#5c1f17")
        rect(10, -28, 22, -16, "#b34a3a")
        rect(10, -13, 22, -2, "#b34a3a")
        oval(21, -14, 1.3, 1.3, "#ffd166")
        oval(16, -22, 5.2, 5.2, "#2b8a4b", "#17532b")
        oval(16, -22, 2.4, 2.4, "#b34a3a")
        for bx, by in ((12.5, -24), (19.5, -20.5), (16, -26.5)):
            oval(bx, by, 1.1, 1.1, "#e63946")
        poly([(13.5, -17.5), (16, -18.6), (18.5, -17.5), (17.5, -15), (16, -17), (14.5, -15)],
             "#e63946")
        poly([(5, -1), (27, -1), (30, 2), (2, 2)], snow, snow_d, smooth=True)
        poly([(-40, 0), (-36, -5), (-28, -3), (-22, 0)], snow, snow_d, smooth=True)   # замети
        poly([(28, 0), (33, -6), (41, -3), (45, 0)], snow, snow_d, smooth=True)

    def draw_desktop_decor(self):
        cv = self.canvas
        cv.delete("seasonal_smoke")
        x, y = self.W * 0.15, self.surface(self.W * 0.15)
        visible = self.over_apps.get() or not self.box_under_window(x - 65, y - 130, x + 150, y)
        if self.desktop_tree.get() and visible:
            colors = LIGHT_STYLES[self.light_style.get()][1]
            key = (round(x), round(y), self.light_style.get())
            if key != self._tree_key or not cv.find_withtag("seasonal_tree"):
                self._tree_key = key
                cv.delete("seasonal_tree")
                self.draw_tree(x, y, 1.5, "seasonal_tree")
                self._tree_lamps = []
                for index in range(12):
                    level = index // 4
                    bx = x + (index % 4 - 1.5) * (14 - level * 3)
                    by = y - 28 - level * 28
                    item = cv.create_oval(bx - 3, by - 3, bx + 3, by + 3, outline="",
                                          tags=("seasonal_tree", "obj"))
                    self._tree_lamps.append([item, None])
            carol_playing = self._carol_busy and self._audio_bytes is not None
            music = self.tree_music.get() and (time.monotonic() < self._melody_playing_until or carol_playing or (self._music is not None and self._music[2]))
            beat = time.monotonic() * math.tau / 0.38 if music else self.frame * 0.035
            for index, lamp in enumerate(self._tree_lamps):
                color = colors[index % len(colors)]
                if math.sin(beat + index * 0.6) < 0:
                    color = self.dim(color, 0.3)
                if color != lamp[1]:
                    lamp[1] = color
                    cv.itemconfigure(lamp[0], fill=color)
        elif self._tree_key is not None:
            cv.delete("seasonal_tree")
            self._tree_key = None
        house = self.chimney_on.get() and visible
        hx = x + 95
        key = (round(x), round(y)) if house else None
        if key != self._house_key or (house and not self.canvas.find_withtag("seasonal_house")):
            self._house_key = key
            cv.delete("seasonal_house")
            if house:
                self.draw_house_model(hx, y, "seasonal_house")
        if house:
            if self.frame % 12 == 0:
                self._smoke.append([hx + 17, y - 82, 3, 70])
            for puff in self._smoke:
                puff[0] += 0.3 + self.wind.get() * 0.1
                puff[1] -= 0.7
                puff[2] += 0.07
                puff[3] -= 1
                px, py, radius, life = puff
                cv.create_oval(px - radius, py - radius, px + radius, py + radius, fill="#c5d7e0", outline="", stipple="gray25", tags="seasonal_smoke")
            self._smoke = [puff for puff in self._smoke if puff[3] > 0][-12:]
        else:
            self._smoke.clear()

    def frame_step(self):
        # Усі доповнення виконуються ДО планування наступного кадру.
        started = time.perf_counter()
        busy = time.monotonic() < getattr(self, "_busy_until", 0)
        if self.running and not self._quiet:
            try:
                self.cursor_effect()
            except Exception:
                self.log_loop_error("cursor_effect")
        cursor_spent = (time.perf_counter() - started) * 1000
        delay = super().frame_step()
        started = time.perf_counter()
        if not self.running or self._quiet:
            return delay - cursor_spent
        try:
            if self.frame % 3 == 0:
                self.step_idle_frost()
                self.step_wildlife()
                self.draw_desktop_decor()
            if self.frame % (16 if busy else 8) == 0:
                self.draw_frost()
                spring = seasonal_profile(datetime.date.today(), self.masnytsia_date.get()) == "spring" or self._active_profile == "spring"
                if spring:
                    self._seasonal_sm = max(0, self._seasonal_sm - 1.2)
                elif self.snowman_growth.get() and self.snow_mode() and self.heap_on():
                    self.collect_snowman(2)
                self.draw_seasonal_snowman()
            for monitor in self._extra_monitors.values():
                self.step_monitor(monitor)
        except Exception:
            self.log_loop_error("seasonal loop")
        return delay - cursor_spent - (time.perf_counter() - started) * 1000

    def apply_display_change(self, sig):
        if (sig[0], sig[1]) != (self.W, self.H):
            for rect in list(self._extra_monitors):
                try:
                    self._extra_monitors.pop(rect)["win"].destroy()
                except tk.TclError:
                    pass
        super().apply_display_change(sig)
        self._monitor_poll = 0.0

    def audio_request(self, kind, seconds=5, volume=None):
        if sys.platform != "win32":
            self.say("Звук доступний у Windows.")
            return
        self._audio_kind = kind
        if self._audio_thread is None or not self._audio_thread.is_alive():
            self._audio_thread = threading.Thread(target=self.audio_worker, daemon=True)
            self._audio_thread.start()
        self._audio_queue.put((kind, self.ambient_volume.get() if volume is None else volume, seconds))

    def audio_purge(self, after=None):
        """Зупинити звук у фоні: PlaySound(None) чекає на потік, що грає синхронно, і вішав би Tk.
        after() виконується вже після зупинки — так новий запит не влучить під власний purge."""
        self._audio_stop.set()

        def work():
            try:
                if sys.platform == "win32":
                    import winsound
                    winsound.PlaySound(None, 0)
            except Exception:
                pass
            if after is not None:
                try:
                    after()
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def audio_play(self, winsound, payload):
        """SND_MEMORY синхронний і не переривається — тому SND_ASYNC з файлу.
        Чекаємо кінця або прапорця стоп, який зупиняє звук одразу."""
        import io
        import wave
        import tempfile
        try:
            with wave.open(io.BytesIO(payload)) as w:
                seconds = w.getnframes() / float(w.getframerate())
        except Exception:
            seconds = 6.0
        self._audio_n += 1
        path = os.path.join(tempfile.gettempdir(), "nimbo_snd_%d_%d.wav" % (os.getpid(), self._audio_n % 2))
        with open(path, "wb") as f:
            f.write(payload)
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self._audio_stop.wait(seconds + 0.4)
        if self._audio_stop.is_set():
            winsound.PlaySound(None, 0)

    def audio_worker(self):
        import winsound
        while True:
            request = self._audio_queue.get()
            if request is None:
                return
            kind, volume, seconds = request
            while not self._audio_queue.empty():
                newer = self._audio_queue.get()
                if newer is None:
                    return
                if kind.startswith("carol:"):
                    self._carol_busy = False         # запит замінено — не лишаємо «зайнято»
                kind, volume, seconds = newer
            self._audio_stop.clear()
            if kind == "off":
                winsound.PlaySound(None, 0)
                self._audio_bytes = None
                continue
            is_carol = kind.startswith("carol:")
            try:
                if is_carol:
                    payload = carol_audio_cached(kind[6:], volume)
                else:
                    payload = winter_audio_cached(kind, volume, seconds)
            except Exception:
                if is_carol:
                    self._carol_busy = False
                    self._carol_gap = time.monotonic() + 60
                continue
            if kind != self._audio_kind:
                if is_carol:
                    self._carol_busy = False
                continue
            upcoming = getattr(self, "_carol_next", None)     # Tk-змінні тут не чіпаємо
            if is_carol and upcoming:
                threading.Thread(target=carol_audio_cached, args=(upcoming, volume), daemon=True).start()
            if not self._audio_stop.is_set():        # під час синтезу могли натиснути «стоп»
                self._audio_bytes = payload
                try:
                    self.audio_play(winsound, payload)
                except Exception:
                    pass
            self._audio_bytes = None
            if is_carol:
                self._carol_busy = False
                self._carol_gap = 0.0 if self._carol_skip else time.monotonic() + 4.0
                self._carol_skip = False

    def play_melody(self):
        if sys.platform != "win32":
            self.say("Мелодія доступна у Windows.")
            return
        self._melody_playing_until = time.monotonic() + 4.18
        vol = self.ambient_volume.get()
        self.audio_purge(lambda: self.audio_request("melody", 4.18, vol))   # перебиває музику чи тло

    def stop_melody(self):
        self._melody_playing_until = 0
        self._audio_kind = "off"
        vol = self.ambient_volume.get()
        self.audio_purge(lambda: self.audio_request("off", 5, vol))

    def carol_ids(self):
        return [c[0] for c in CAROLS if getattr(self, "carol_" + c[0]).get()]

    def carol_start(self):
        ids = self.carol_ids()
        if not ids:
            return
        if self._carol_current in ids:
            chosen = ids[(ids.index(self._carol_current) + 1) % len(ids)]
        else:
            chosen = random.choice(ids)
        self._carol_current = chosen
        self._carol_next = ids[(ids.index(chosen) + 1) % len(ids)] if len(ids) > 1 else None
        self._carol_busy = True
        volume = self.carol_volume.get()             # Tk-змінні читаємо тут, у головному потоці
        self.audio_purge(lambda: self.audio_request("carol:" + chosen, 0, volume))

    def carol_next(self):
        if not self.carols_on.get():
            self.say("Спочатку увімкніть новорічну музику.")
            return
        if self._carol_busy:
            self._carol_skip = True
            self.audio_purge()
        else:
            self._carol_gap = 0.0

    def carols_changed(self):
        self._carol_gap = 0.0
        if not self.carols_on.get():
            self.carol_now.set("")
            if self._carol_busy:
                self.audio_purge()

    def audio_tick(self):
        now = time.monotonic()
        if now >= self._melody_playing_until:
            active = self.running and not self._quiet
            external = self._music is not None and self._music[2]     # грає плеєр користувача
            carols = (sys.platform == "win32" and active and not external
                      and self.carols_on.get() and self.carol_volume.get() > 0
                      and bool(self.carol_ids()))
            if self._carol_busy and (not carols or self._carol_current not in self.carol_ids()):
                self.audio_purge()
            if carols:
                if not self._carol_busy and now >= self._carol_gap:
                    self.carol_start()
            else:
                kind = self.ambient_kind.get() if active else "off"
                if kind != self._audio_kind or (kind != "off" and self._audio_bytes is None and self._audio_queue.empty()):
                    if kind == "off" and sys.platform == "win32":
                        self.audio_purge()
                    self.audio_request(kind)
            title = ""
            if carols and self._carol_busy:
                title = "Зараз грає: " + next((c[1] for c in CAROLS if c[0] == self._carol_current), "")
            if title != self.carol_now.get():
                self.carol_now.set(title)
        self.root.after(500, self.audio_tick)

    def sync_monitors(self):
        now = time.monotonic()
        shown = self.all_monitors.get() and self.running and not self._quiet
        for data in self._extra_monitors.values():
            if data.get("shown") != shown:
                data["shown"] = shown
                if shown:
                    data["win"].deiconify()
                else:
                    data["win"].withdraw()
        if now < self._monitor_poll:
            return
        self._monitor_poll = now + 3
        rectangles = monitor_rectangles() if self.all_monitors.get() else []
        extras = {rect for rect in rectangles if rect != (0, 0, self.W, self.H)}
        for rect in list(self._extra_monitors):
            if rect not in extras:
                self._extra_monitors.pop(rect)["win"].destroy()
        for left, top, right, bottom in extras:
            rect = (left, top, right, bottom)
            if rect in self._extra_monitors:
                continue
            width, height = right - left, bottom - top
            window = tk.Toplevel(self.root)
            window.overrideredirect(True)
            # +−координати задають абсолютне від’ємне положення, а не відступ від правого краю.
            window.geometry(f"{width}x{height}+{left}+{top}")
            window.configure(bg=KEY)
            try:
                window.attributes("-transparentcolor", KEY)
            except tk.TclError:
                window.destroy()
                continue
            window.attributes("-topmost", True)
            cv = tk.Canvas(window, width=width, height=height, bg=KEY, highlightthickness=0)
            cv.pack()
            window.update_idletasks()
            hwnd = self.apply_exstyle(window, True)
            if not shown:
                window.withdraw()
            flakes = []
            for _ in range(min(240, max(30, self.count.get()))):
                x, y, radius = random.uniform(0, width), random.uniform(0, height), random.uniform(1, 3)
                item = cv.create_text(x, y, text="❄", fill="#effaff", font=("Segoe UI Symbol", int(radius * 4 + 5)), tags="snow")
                flakes.append([x, y, radius, item, True])
            self._extra_monitors[rect] = {"win": window, "cv": cv, "width": width, "height": height,
                                          "left": left, "top": top, "flakes": flakes, "hwnd": hwnd,
                                          "aurora": []}

    def step_monitor(self, data):
        cv, width, height = data["cv"], data["width"], data["height"]
        left, top = data["left"], data["top"]
        wind, speed = self.wind.get(), self.speed.get()
        snow = self.theme.get() == "snow" and not self.no_weather
        boxes = [] if self.over_apps.get() else [(l - 8, t - 8, r + 8, b + 8)
                                                 for _, l, t, r, b in self.wins]
        phase = self.frame * 0.03
        sin = math.sin
        call, wid = cv.tk.call, cv._w
        for flake in data["flakes"]:
            x = (flake[0] + wind + sin(phase + flake[2])) % width
            y = (flake[1] + (0.7 + flake[2] * 0.35) * speed) % height
            flake[0], flake[1] = x, y
            show = snow
            if show and boxes:
                sx, sy = x + left, y + top
                for l, t, r, b in boxes:
                    if l < sx < r and t < sy < b:
                        show = False
                        break
            if show:
                call(wid, "coords", flake[3], x, y)
            if flake[4] != show:
                flake[4] = show
                cv.itemconfigure(flake[3], state="normal" if show else "hidden")
        if self.frame % 4 == 0:
            self.draw_monitor_aurora(data)

    def draw_monitor_aurora(self, data):
        cv, width = data["cv"], data["width"]
        if not self.aurora.get() or self.no_weather:
            if data["aurora"]:
                cv.delete("aurora")
                data["aurora"] = []
            return
        colors = AURORA_PALETTES[self.aurora_color.get()]
        created = False
        for index, color in enumerate(colors):
            points = []
            for step in range(37):
                x = step * width / 36
                y = 25 + index * 30 + math.sin(x / 240 + self.frame * 0.02 + index) * 30
                points.extend((x, y))
            for step in range(len(points) - 2, -1, -2):
                points.extend((points[step], points[step + 1] + 70))
            if index < len(data["aurora"]):
                item = data["aurora"][index]
                cv.coords(item, *points)
                cv.itemconfigure(item, fill=color)
            else:
                data["aurora"].append(cv.create_polygon(*points, fill=color, outline="",
                                                        stipple="gray25", tags="aurora"))
                created = True
        if created:
            cv.tag_lower("aurora")

    def toggle_pause(self):
        super().toggle_pause()
        self.sync_monitors()
        if not self.running:
            self.stop_melody()

    def quit(self):
        if self._greeting_previous is not None:
            text, on, auto = self._greeting_previous
            self.name_text.set(text)
            self.name_on.set(on)
            self.name_auto.set(auto)
        self.stop_melody()
        self._audio_queue.put(None)
        super().quit()


PAGES["seasonal"] = ("Жива зима", "Ефекти, звуки, істоти й сезонні профілі.", "#2dd4bf", "☃")
PAGES["festive"] = ("Святкові справи", "Адвент, Pomodoro, події та подарунки.", "#fb7185", "♥")
PAGES["update"] = ("Оновлення", "Автооновлення з GitHub: перевірка, завантаження й безпечне встановлення.",
                   "#22d3ee", "⟳")
# Залишаємо довідку та новини наприкінці меню.
for _page in ("update", "features", "whatsnew"):
    PAGES[_page] = PAGES.pop(_page)
WHATS_NEW.insert(0, ("Жива зима та святкові справи", [
    ("Зимові ефекти", "Іній, кристали, реакція снігу на мишу, сніговик, пінгвін, білка й олень."),
    ("Святкові справи", "Адвент 1–25 грудня, Pomodoro, події й список подарунків зі збереженням."),
    ("Звуки та профілі", "Тихе зимове тло, мелодія за кнопкою чи розкладом, календарні профілі."),
    ("Новорічна музика", "Щедрик, Auld Lang Syne, Jingle Bells та інші: вимикач, гучність, кнопка «Далі» й окремі перемикачі мелодій."),
    ("Кілька моніторів", "Сніг та сяйво на додаткових екранах; гра й віджети на основному."),
    ("Оновлення", "Окремий розділ: автоперевірка GitHub, встановлення з перевіркою й відкат."),
]))


WHATS_NEW.insert(0, ("Гра без погоди та нові модельки", [
    ("Без погоди — гра працює", "Вимикається вся погода: сніжинки, сяйво, іній і сніг від курсора. "
                                "Сніг для куль, лопати й сніговика лишається внизу."),
    ("Швидше", "Кристалічні сніжинки, сніг від курсора, пінгвін, білка й олень тепер "
               "навантажують комп'ютер у кілька разів менше."),
    ("Швидкі дії", "«Пауза», «Без погоди» та «Насипати снігу» — зверху на кожній сторінці."),
    ("Нові модельки", "Сніговик із рукавичками, пухнаста ялинка з намистом, подарунки з бантом, "
                      "зруб із бурульками, олень, пінгвін, білка, ельфи та лісові звірята."),
    ("Панель", "Кольорові значки розділів, чіткіші заголовки груп і глибша темна тема."),
]))
WHATS_NEW.insert(0, ("Автооновлення, новий Санта й гарніша панель", [
    ("Автооновлення з GitHub", "Розділ «Оновлення»: перевірка раз на добу, завантаження з контрольною сумою, "
                               "копія старої збірки й кнопка «Повернути»."),
    ("Санта на санях", "Сани з ліхтарем і візерунками, мішок із подарунками, Санта з бородою, вусами й "
                       "махаючою рукою, олені з упряжжю, дзвіночками та сяючим носом Рудольфа."),
    ("Напис «Хо-хо-хо!»", "Яскраво-червоний напис над санями, без фону."),
    ("Панель", "Багатший колір тем, лінії-заголовки, що згасають, і значок оновлення в боковому меню."),
]))


# ==================== Тварини та ельфи ====================
def _forest_factory():
    KEY, FPS, LIMIT = "#010203", 30, 80
    rnd, pick = random.uniform, random.choice
    ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    # робочий стіл і панель завдань — не вікна програм (Progman займає весь екран)
    SHELL = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
             "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow"}


    _u = ctypes.WinDLL("user32")
    _d = ctypes.WinDLL("dwmapi")
    _H, _P, _I = wintypes.HWND, ctypes.c_void_p, ctypes.c_int
    for _n, _a in (("EnumWindows", [_P, wintypes.LPARAM]), ("GetWindowThreadProcessId", [_H, _P]),
                   ("IsWindowVisible", [_H]), ("IsIconic", [_H]), ("GetWindowTextLengthW", [_H]),
                   ("GetWindowRect", [_H, _P]), ("GetClassNameW", [_H, _P, _I]), ("GetCursorPos", [_P]), ("GetAsyncKeyState", [_I]),
                   ("SystemParametersInfoW", [wintypes.UINT, wintypes.UINT, _P, wintypes.UINT])):
        getattr(_u, _n).argtypes = _a
    _d.DwmGetWindowAttribute.argtypes = [_H, wintypes.DWORD, _P, wintypes.DWORD]
    U = _u


    def work_area():
        r = wintypes.RECT()
        U.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)
        return r.left, r.top, r.right, r.bottom


    def list_windows():
        """Видимі чужі вікна зверху вниз."""
        out, me = [], os.getpid()

        def cb(h, _):
            pid, r, cloak = wintypes.DWORD(), wintypes.RECT(), ctypes.c_int()
            U.GetWindowThreadProcessId(h, ctypes.byref(pid))
            name = ctypes.create_unicode_buffer(64)
            U.GetClassNameW(h, name, 64)
            if name.value in SHELL:
                return True
            if pid.value == me or not U.IsWindowVisible(h) or U.IsIconic(h) or not U.GetWindowTextLengthW(h):
                return True
            dwm = _d
            dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloak), 4)
            if not cloak.value:
                if dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
                    U.GetWindowRect(h, ctypes.byref(r))
                if r.right - r.left > 150 and r.bottom - r.top > 60:
                    out.append((r.left, r.top, r.right, r.bottom))
            return True

        U.EnumWindows(ENUM(cb), 0)
        return out


    # ---------- нічна вечірка ----------
    PARTY_COLORS = ("#ff4d4d", "#ffd23f", "#4dd2ff", "#7dff7d", "#ff7ad9", "#b48cff", "#ffffff", "#ff9f43")
    NEON = ("#ff2bd6", "#00e5ff", "#39ff14", "#ffe600", "#ff5a1f")
    SANTA, SANTA_SIZE, ELF_SIZE = "Санта", 2.8, 1.5
    ELF_COATS = {"зелений": "#2f9e44", "червоний": "#d6333f", "синій": "#3b6fd8", "фіолетовий": "#8e44ad"}
    SANTA_LINES = ("Хо-хо-хо!", "♪ Щедрик, щедрик… ♪", "З Новим роком!", "♪ Дзінь-дзінь! ♪", "Ха-ха-ха!", "Оце салют!")
    GLOW = {"Санта": "#ffd23f", "Лисиця": "#ffb347", "Лісовий дух": "#7dffe0", "Снігова пухнастка": "#bfe8ff", "Сова": "#ffe27a"}


    # ---------- фігури: (тип, точки, колір, частина). Ноги на y=0, дивляться вправо ----------
    def O(x0, y0, x1, y1, c, t=""):
        return ("oval", (x0, y0, x1, y1), c, t)


    def P(c, *pts, t=""):
        return ("polygon", pts, c, t)


    def shade(c, k):
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))


    def legs(c, xs=(-13, -7, 7, 13), h=14, w=4):
        return [P(c if i % 2 else shade(c, 0.78), x, -h, x + w, -h, x + w, 0, x, 0, t="leg%d" % (i % 2)) for i, x in enumerate(xs)]


    def eye(x, y):
        return O(x, y, x + 3, y + 3, "#111111", "head")


    def tint(c, k):
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        return "#%02x%02x%02x" % tuple(int(v + (255 - v) * k) for v in (r, g, b))


    def eyes(x, y, r=2.2):
        """Око з білим відблиском."""
        return [O(x - r, y - r, x + r, y + r, "#16161c", "head"),
                O(x - r * 0.1, y - r * 0.9, x + r * 0.75, y - r * 0.05, "#ffffff", "head")]


    def blush(x, y):
        return [O(x - 2.6, y - 1.5, x + 2.6, y + 1.5, "#ff9fa8", "head")]


    def beast(body, light, ear, tail):
        """Лисиця / вовк: пишний хвіст із кінчиком, грудка, панчішки, гострі вуха."""
        dark = shade(body, 0.8)
        return [
            # хвіст
            P(body, -15, -22, -27, -34, -41, -33, -44, -22, -34, -13, -19, -13),
            P(tail, -35, -34, -42, -32, -44, -23, -38, -18, -33, -26),
            ] + legs(ear, (-14, -8, 7, 13), 15, 4) + [
            O(-15.5, -3, -9, 0.5, light, "leg0"), O(-9.5, -3, -3, 0.5, light, "leg1"),
            O(5.5, -3, 12, 0.5, light, "leg0"), O(11.5, -3, 18, 0.5, light, "leg1"),
            # тулуб, грудка
            O(-21, -31, 17, -10, body),
            O(2, -24, 18, -9, light), O(-12, -17, 8, -10, light),
            # голова
            P(ear, 9, -40, 9, -56, 18, -43, t="head"), P(ear, 21, -43, 29, -56, 30, -39, t="head"),
            P("#f6b8a8", 11, -42, 11, -51, 16, -43, t="head"),
            O(7, -45, 31, -23, body, "head"),
            P(light, 9, -31, 14, -25, 26, -23, 30, -29, 22, -33, t="head"),
            P(body, 22, -37, 41, -31, 24, -25, t="head"), P(light, 24, -30, 41, -31, 24, -25, t="head"),
            O(37, -34, 43, -28, "#22222a", "head"), O(38.4, -33.2, 40.2, -31.4, "#8d93a6", "head"),
            ] + eyes(21, -37, 2.3) + blush(15, -30)


    def deer():
        a, d, l = "#a9794d", "#6b4a32", "#f5efe6"
        horn = "#e6d2ab"
        horns = []
        for x in (13, 24):
            horns += [P(horn, x, -52, x - 6, -66, x - 9, -76, x - 6, -76, x - 3, -67, x + 2, -78,
                        x + 5, -77, x + 1, -65, x + 8, -70, x + 9, -67, x + 4, -60, x + 4, -52,
                        t="head")]
        return legs(d, (-15, -9, 6, 12), 23, 4) + [
            O(-16.5, -3, -9.5, 0.5, "#2b2019", "leg0"), O(-10.5, -3, -3.5, 0.5, "#2b2019", "leg1"),
            O(4.5, -3, 11.5, 0.5, "#2b2019", "leg0"), O(10.5, -3, 17.5, 0.5, "#2b2019", "leg1"),
            P(l, -20, -36, -26, -42, -21, -29),
            O(-22, -41, 17, -19, a), O(-14, -26, 12, -18, l),
            O(-15, -37, -11, -33, l), O(-8, -39, -4, -35, l), O(-2, -36, 2, -32, l),
            O(-10, -32, -6, -28, l), O(4, -38, 8, -34, l),
            P(a, 5, -30, 11, -50, 24, -46, 18, -25, t="head")] + horns + [
            P(d, 10, -52, 2, -58, 10, -47, t="head"), P("#f0b9a0", 9, -51.5, 5, -55, 9, -48.5, t="head"),
            O(9, -57, 31, -39, a, "head"), O(22, -50, 37, -39, tint(a, 0.3), "head"),
            O(32, -48, 39, -41, "#d63a3a", "head"), O(33.4, -47, 35.4, -45, "#ffc9c9", "head"),
            ] + eyes(21, -50, 2.3) + blush(18, -44)


    def owl():
        a, d, l = "#8a6548", "#5d4433", "#e6d3b4"
        return [P("#e9a23b", -8, -3, -4, 4, 0, -3), P("#e9a23b", 2, -3, 6, 4, 10, -3),
            P(d, -13, -26, -30, -6, -11, -6, t="wing"), P(d, 13, -26, 30, -6, 11, -6, t="wing"),
            O(-16, -38, 16, 0, a), O(-10, -25, 10, -2, l),
            P(a, -7, -19, -4, -15, -1, -19), P(a, 1, -19, 4, -15, 7, -19),
            P(a, -5, -12, -2, -8, 1, -12), P(a, 0, -12, 3, -8, 6, -12),
            P(a, -15, -30, -17, -50, -4, -37, t="head"), P(a, 15, -30, 17, -50, 4, -37, t="head"),
            O(-15, -43, 15, -19, a, "head"),
            O(-13, -38, 0.5, -24, l, "head"), O(-0.5, -38, 13, -24, l, "head"),
            O(-10, -35, -2, -27, "#ffd23f", "head"), O(2, -35, 10, -27, "#ffd23f", "head"),
            ] + eyes(-6, -31, 2.4) + eyes(6, -31, 2.4) + [
            P("#e9a23b", -3, -27, 3, -27, 0, -20, t="head")]


    def penguin():
        k, w, o = "#1f2a38", "#f7fbff", "#ffac2e"
        return [O(-12, -5, 1, 2, o, "leg0"), O(0, -5, 13, 2, o, "leg1"),
            P(k, -12, -30, -24, -12, -13, -12, t="wing"),
            O(-15, -42, 15, -2, k), O(-9, -32, 12, -4, w),
            P(tint(k, 0.14), 12, -30, 22, -14, 13, -11, t="wing"),
            P("#e63946", -13, -35, 0, -31, 14, -35, 14, -30, 0, -26, -13, -30),
            P("#e63946", -10, -31, -5, -30, -7, -19, -12, -20),
            O(-12, -55, 14, -31, k, "head"), O(-3, -47, 13, -33, w, "head"),
            P("#3a86ff", -11, -47, -7, -58, 3, -61, 11, -57, 13, -47, t="head"),
            P(w, -12, -49, 14, -49, 14, -45, -12, -45, t="head"), O(-1, -66, 6, -59, w, "head"),
            ] + eyes(6, -42, 2.2) + blush(10, -37) + [
            P(o, 9, -41, 21, -38, 9, -35, t="head")]


    def bunny(c="#ece8e2"):
        d, pink = shade(c, 0.86), "#f6b6c2"
        return [O(-14, -6, 2, 1, c, "leg0"), O(3, -6, 16, 1, c, "leg1"),
            O(-24, -19, -13, -8, "#ffffff"),
            O(-18, -25, 12, -2, c), O(-6, -17, 11, -3, "#ffffff"),
            P(c, 1, -30, -2, -52, 3, -58, 8, -52, 8, -30, t="head"),
            P(pink, 3, -33, 1.5, -50, 4, -54, 6, -50, 6, -33, t="head"),
            P(d, 9, -30, 10, -54, 15, -58, 18, -52, 16, -30, t="head"),
            P(pink, 11.5, -33, 12, -51, 14.5, -54, 16, -50, 14.5, -33, t="head"),
            O(-1, -36, 22, -14, c, "head"), O(11, -26, 23, -16, "#ffffff", "head"),
            ] + eyes(13, -28, 2.3) + blush(8, -21) + [
            P("#e88a9a", 19.5, -25, 23.5, -25, 21.5, -22, t="head")]


    def squirrel():
        a, d, l, cream = "#c96a2c", "#8e4518", "#e99350", "#fff0dc"
        return [P(d, -8, -8, -24, -6, -35, -24, -32, -46, -19, -57, -8, -51, -9, -42, -18, -44,
                  -21, -30, -12, -20),
                P(a, -11, -10, -22, -10, -30, -26, -28, -43, -19, -52, -12, -48, -14, -45, -21, -45,
                  -25, -31, -16, -19),
                P(l, -19, -15, -26, -28, -24, -42, -19, -48, -22, -37, -21, -27)] + \
            legs(a, (-8, 5), 7) + [
            O(-9.5, -3, -2, 0.5, d, "leg0"), O(3.5, -3, 11, 0.5, d, "leg1"),
            O(-13, -25, 10, -4, a), O(-2, -20, 10, -5, cream),
            P(d, 2, -34, 0, -47, 4, -50, 9, -36, t="head"), P("#f3b79a", 3.4, -36, 3, -44, 7, -37, t="head"),
            O(0, -38, 21, -19, a, "head"), O(9, -30, 22, -19, cream, "head"),
            ] + eyes(12, -31, 2.3) + blush(10, -24) + [
            O(19, -29, 23, -25, "#2a1a14", "head"),
            O(8, -19, 17, -9, "#c98a3a"), P("#7a4a1e", 7, -17, 12.5, -22, 18, -17)]


    def bear():
        a, d, l = "#7b4c2f", "#5a3722", "#d0a27c"
        return legs(d, (-18, -9, 6, 15), 16, 8) + [
            O(-27, -19, -20, -11, d),
            O(-26, -43, 18, -8, a), O(-12, -20, 12, -9, l),
            O(6, -61, 17, -49, d, "head"), O(8.5, -58.5, 14.5, -52, "#e5a48f", "head"),
            O(23, -61, 34, -49, d, "head"), O(25.5, -58.5, 31.5, -52, "#e5a48f", "head"),
            O(4, -56, 36, -26, a, "head"), O(22, -43, 41, -29, l, "head"),
            O(34, -42, 41, -36, "#22222a", "head"), O(35.4, -41, 37.4, -39, "#8d93a6", "head"),
            P("#e63946", 5, -30, 20, -24, 32, -28, 31, -23, 19, -19, 5, -25, t="head"),
            ] + eyes(24, -46, 2.4) + blush(17, -38)


    def elf(coat, item):
        skin, hair = "#ffd9b3", "#8a5a2b"
        cd, cl = shade(coat, 0.78), tint(coat, 0.3)
        held = {"gift": [O(12, -24, 27, -9, "#ffd166"), P("#e63946", 18.3, -24, 20.7, -24, 20.7, -9, 18.3, -9),
                         P("#e63946", 12, -17.7, 27, -17.7, 27, -15.3, 12, -15.3),
                         O(15, -28, 19.5, -23, "#e63946"), O(19.5, -28, 24, -23, "#e63946")],
                "lamp": [P("#6d6d76", 13.5, -29, 15.5, -29, 19.5, -21, 17.5, -21),
                         P("#4a4a52", 13, -21, 24, -21, 22, -18, 15, -18),
                         O(12, -20, 25, -6, "#fff3a0"), O(15.5, -16, 21.5, -9, "#ffb347"),
                         P("#4a4a52", 14, -7, 23, -7, 22, -4.5, 15, -4.5)],
                "none": []}[item]
        return [
            # черевички з загнутими носаками та смугасті панчохи
            P("#f4f4f4", -7, -12, -3, -12, -3, -3, -7, -3, t="leg0"),
            P("#e63946", -7, -9, -3, -9, -3, -6, -7, -6, t="leg0"),
            P("#5a3418", -8, -4, -2, -4, 3, -6, 2, 0, -8, 0, t="leg0"),
            P("#f4f4f4", 3, -12, 7, -12, 7, -3, 3, -3, t="leg1"),
            P("#e63946", 3, -9, 7, -9, 7, -6, 3, -6, t="leg1"),
            P("#5a3418", 2, -4, 8, -4, 13, -6, 12, 0, 2, 0, t="leg1"),
            # каптан
            P(coat, -11, -10, -8, -31, 8, -31, 11, -10, 6, -8, 0, -11, -6, -8),
            P(cd, 3, -31, 8, -31, 11, -10, 6, -8, 4, -10),
            P("#2b2118", -10, -21, 10, -21, 10, -17, -10, -17), O(-2.5, -22, 3, -16, "#ffd166"),
            P("#ffffff", -8, -31, -5, -26, -2, -31, 1, -26, 4, -31, 6, -27, 8, -31),
            O(-1.5, -15, 1.5, -12, "#ffd166"),
            # голова
            P(skin, -7, -41, -18, -48, -8, -35, t="head"),
            O(-10, -49, 10, -29, skin, "head"),
            P(hair, -9, -42, -6, -47, 2, -46, -4, -42, t="head"),
            ] + eyes(3, -40, 2.1) + blush(6, -35) + [
            O(8, -39, 12, -35, "#f0a57a", "head"),
            P(coat, -11, -43, -6, -55, -4, -66, 6, -62, 17, -64, 10, -55, 11, -43, t="head"),
            P(cl, -7, -45, -4, -56, -1, -62, 1, -55, -1, -45, t="head"),
            P("#ffffff", -12, -46, 12, -46, 12, -42, -12, -42, t="head"),
            O(14, -68, 22, -60, "#ffd166", "head"),
            P(coat, 3, -28, 16, -18, 13, -14, 1, -22, t="wing"),
            O(11.5, -19, 17.5, -13, skin, "wing")] + held


    def scaled(shapes, k):
        return [(typ, tuple(v * k for v in pts), col, part) for typ, pts, col, part in shapes]


    def elf_back(coat):
        """Ельф спиною до глядача: присів, руки на колінах, сідниці — на передньому плані (для тверку)."""
        skin, hair, boot = "#ffd9b3", "#8a5a2b", "#5a3418"
        cd, cl = shade(coat, 0.78), tint(coat, 0.3)
        shapes = []
        for m in (-1, 1):                                   # ноги широко, панчохи в смужку
            shapes += [P("#f4f4f4", m * 12, -13, m * 6, -13, m * 6, -3, m * 12, -3),
                       P("#e63946", m * 12, -10, m * 6, -10, m * 6, -7, m * 12, -7),
                       P(boot, m * 15, -5, m * 5, -5, m * 5, 0, m * 15, 0)]
        shapes += [
            # голова ззаду: вуха, потилиця, ковпак із дзвіночком
            P(skin, -9, -41, -20, -47, -9, -35, t="head"), P(skin, 9, -41, 20, -47, 9, -35, t="head"),
            O(-10, -49, 10, -29, hair, "head"),
            P(coat, -11, -43, -6, -56, 0, -67, 9, -61, 11, -43, t="head"),
            P(cl, -4, -45, -2, -56, 1, -62, 3, -55, 2, -45, t="head"),
            P("#ffffff", -12, -46, 12, -46, 12, -42, -12, -42, t="head"),
            O(6, -68, 14, -60, "#ffd166", "head"),
            # спина нахилена вперед, руки вперті в коліна
            P(coat, -10, -33, 10, -33, 13, -19, -13, -19, t="top"),
            P("#ffffff", -7, -33, -4, -29, 0, -33, 4, -29, 7, -33, t="top")]
        for m in (-1, 1):
            shapes += [P(cd, m * 9, -32, m * 15, -30, m * 17, -15, m * 13, -14, t="top"),
                       O(m * 18 if m < 0 else 12, -16, m * 12 if m < 0 else 18, -10, skin, "top")]
        shapes += [
            P("#2b2118", -13, -22, 13, -22, 13, -18, -13, -18, t="top"),
            # сідниці: дві півкулі, що підстрибують по черзі
            O(-15, -22, 1, -5, coat, "cheek0"), O(-1, -22, 15, -5, coat, "cheek1"),
            O(-12, -19, -6, -13, cl, "cheek0"), O(4, -19, 10, -13, cl, "cheek1")]
        return scaled(shapes, ELF_SIZE)


    def santa():
        """Санта: великий, сміється (трясеться живіт) і махає рукою. Стоїть на передньому плані вечірки."""
        k = SANTA_SIZE
        red, dark, skin, fur, boot, mit = "#d6333f", "#a82631", "#ffd9b3", "#ffffff", "#1c1c22", "#2f9e44"
        shapes = [
            # чоботи й штани
            P(dark, -9, -15, -2, -15, -2, -5, -9, -5, t="leg0"),
            P(boot, -10, -7, -2, -7, 4, -5, 4, 0, -10, 0, t="leg0"),
            P(dark, 1, -15, 8, -15, 8, -5, 1, -5, t="leg1"),
            P(boot, 0, -7, 8, -7, 14, -5, 14, 0, 0, 0, t="leg1"),
            # задня рука з рукавицею
            P(dark, -11, -37, -18, -23, -14, -20, -7, -33),
            O(-20, -24, -13, -17, mit),
            # кожух, хутро, пасок із пряжкою
            O(-16, -42, 16, -10, red, "belly"),
            P(fur, -14, -16, 14, -16, 12, -10, -12, -10, t="belly"),
            P(fur, 4, -40, 8, -40, 9, -15, 5, -15, t="belly"),
            P(boot, -16, -28, 16, -28, 16, -23, -16, -23, t="belly"),
            O(4, -29.5, 11, -21.5, "#ffd166", "belly"), O(6, -27.5, 9, -23.5, boot, "belly"),
            # голова, борода, відкритий від сміху рот, вуса
            O(-9, -57, 11, -37, skin, "head"),
            P(fur, -9, -47, 12, -47, 14, -39, 9, -30, 2, -26, -5, -30, -9, -39, t="head"),
            O(1, -43, 7, -38, "#7a2b2b", "head"),
            O(-3, -47, 4.5, -42.5, fur, "head"), O(3.5, -47, 11, -42.5, fur, "head"),
            O(2.5, -50, 7, -45.5, "#f0a57a", "head"),
            ] + eyes(0.5, -51, 1.8) + eyes(8, -51, 1.8) + blush(-4, -47) + blush(11, -47) + [
            # ковпак із помпоном
            P(red, -10, -56, -7, -66, 2, -70, 11, -56, t="head"),
            P(red, -7, -66, -14, -68, -19, -60, -14, -59, -9, -62, t="head"),
            P(fur, -11, -59, 12, -59, 12, -54, -11, -54, t="head"),
            O(-21, -62, -13, -54, fur, "head"),
            # передня рука піднята — махає в такт
            P(red, 8, -38, 21, -48, 24, -44, 11, -32, t="wing"),
            O(20, -53, 28, -45, mit, "wing")]
        return scaled(shapes, k)


    def spirit(c):
        """Лісовий дух: світла кулька з листяними вушками й паростком на маківці."""
        d, l = shade(c, 0.82), tint(c, 0.45)
        return [O(-10, -7, -2, 0, d, "leg0"), O(2, -7, 10, 0, d, "leg1"),
                O(-17, -38, 17, -4, d), O(-13, -34, 13, -8, c),
                P("#63c26b", -10, -35, -19, -53, -2, -40, t="head"), P("#63c26b", 10, -35, 20, -51, 3, -40, t="head"),
                P("#3f9a4d", -1, -38, 0, -50, 1.5, -50, 1, -38, t="head"),
                O(-2, -57, 8, -48, "#8be08f", "head"),
                ] + eyes(-4, -24, 2.3) + eyes(7, -24, 2.3) + blush(-9, -18) + blush(12, -18) + [
                P("#7a4a4a", 0, -18.5, 3, -18.5, 1.5, -16.5, t="head")]


    def snowbeast():
        """Снігова пухнастка: пухнаста грудка з гілочками-ріжками, шарфиком і морквяним носом."""
        w, k, twig = "#f7fbff", "#cfe3f5", "#8a5a2b"
        return [O(-13, -7, -2, 0, k, "leg0"), O(3, -7, 14, 0, k, "leg1"),
                O(-26, -27, -11, -10, w), O(11, -27, 26, -10, w),
                O(-20, -34, 20, -3, w), O(-14, -14, 14, -4, k),
                O(-16, -31, -6, -22, w), O(6, -31, 16, -22, w),
                P("#3a86ff", -12, -30, 1, -26, 14, -30, 14, -25, 1, -21, -12, -25),
                P("#3a86ff", -9, -26, -4, -25, -6, -14, -11, -15),
                O(-11, -50, 15, -25, w, "head"),
                P(twig, -5, -47, -9, -62, -6, -62, -4, -56, -1, -63, 1, -62, -1, -47, t="head"),
                P(twig, 6, -47, 8, -62, 11, -62, 10, -56, 14, -61, 16, -59, 11, -46, t="head"),
                ] + eyes(1, -41, 2.2) + eyes(9, -41, 2.2) + blush(-4, -35) + [
                P("#ff8a2a", 11, -37, 24, -34, 11, -31, t="head")]


    # назва: (фігури, рух, швидкість, полохливий, хижак)
    KINDS = {
        "Лисиця": (lambda: beast("#e8722c", "#ffffff", "#7a3b17", "#ffffff"), "walk", 3.2, False, True),
        "Вовк": (lambda: beast("#8b939e", "#dfe3e8", "#59606b", "#dfe3e8"), "walk", 2.8, False, True),
        "Ведмідь": (bear, "walk", 1.3, False, False),
        "Олень": (deer, "walk", 2.2, False, False),
        "Сова": (owl, "fly", 2.6, False, False),
        "Білка": (squirrel, "hop", 3.4, True, False),
        "Заєць": (bunny, "hop", 3.0, True, False),
        "Пінгвін": (penguin, "walk", 1.1, False, False),
    }
    for _name, _col in ELF_COATS.items():      # ельфи великі; у танці повертаються спиною (elf_back)
        KINDS["Ельф " + _name] = (lambda c=_col: scaled(elf(c, pick(("gift", "lamp", "none"))), ELF_SIZE),
                                  "walk", 2.0, False, False)
    KINDS[SANTA] = (santa, "walk", 1.2, False, False)
    KINDS["Лісовий дух"] = (lambda: spirit(pick(("#8ff5dc", "#ffe27a", "#d6a8ff"))), "hop", 2.4, False, False)
    KINDS["Снігова пухнастка"] = (snowbeast, "hop", 2.0, False, False)


    class Creature:
        def __init__(self, app, kind, x, y):
            shapes, self.move, self.speed, self.shy, self.hunter = KINDS[kind]
            self.app, self.kind, self.x, self.y = app, kind, x, y
            self.vx = self.vy = 0.0
            self.dir, self.phase, self.wait = pick((-1, 1)), random.randrange(99), 0
            self.ground, self.held, self.cool = False, False, 90
            self.tag = "c%d" % id(self)
            self.elf, self.santa = kind.startswith("Ельф"), kind == SANTA
            self.size = SANTA_SIZE if self.santa else ELF_SIZE if self.elf else 1.0
            self.parts = self.build(shapes(), "f")
            # другий набір фігур — вид ззаду; показуємо його замість звичайного, коли ельф тверкає
            self.back = self.build(elf_back(ELF_COATS[kind.split(" ", 1)[1]]), "b", "hidden") if self.elf else []
            self.pose, self.vis, self.dancing, self.view = None, True, False, "f"
            self.draw()

        def build(self, shapes, view, state="normal"):
            parts = []
            for typ, pts, color, part in shapes:
                make = getattr(self.app.cv, "create_" + typ)
                item = make(*([0] * len(pts)), fill=color, state=state, tags=("creature", self.tag, self.tag + view),
                            outline="#ffffff" if color == "#111111" else
                            "" if color in ("#ffffff", "#16161c", "#ff9fa8") else shade(color, 0.6))
                parts.append((item, pts, part))
            return parts

        def apply_vis(self):
            """Видно лише поточний набір фігур (спереду/ззаду) або нічого, якщо персонаж схований."""
            cv = self.app.cv
            cv.itemconfigure(self.tag, state="hidden")
            if self.vis:
                cv.itemconfigure(self.tag + self.view, state="normal")

        def draw(self):
            app = self.app
            dancing = getattr(self, "dancing", False)
            party = dancing and app.party.get() and app.animate.get()
            moving = abs(self.vx) > 0.2 or self.move == "fly" or self.held or dancing
            sway, twerk, jig = 0, None, 0
            groove = dancing and self.elf and app.animate.get()   # ельф чує музику або йде вечірка
            if party or groove:
                # спільний біт для всіх: ~112 ударів/хв; ельфи ще й трусять стегнами вдвічі частіше
                beat, frame = app.tick_no // 8 % 2, app.tick_no // 4 % 4
                look, bob = (3, -4)[beat], (0, -10)[beat]
                if self.elf:                           # ельфи тверкають увесь час, поки грає музика
                    twerk, bob, look = (0, 1, 2, 1)[app.tick_no // 2 % 4], 0, 2
                elif self.santa:                       # Санта не стрибає: регоче й дивиться на салют
                    bob = (0, -4)[beat]
                    look = -5 if app.sparks else (2, -2)[beat]
                    jig = (0, -3)[app.tick_no // 3 % 2] if app.tick_no % 150 < 60 else 0
            else:
                frame = (self.phase // (3 if dancing else 4)) % 4 if moving and app.animate.get() else 0
                look = 2 if self.wait and (self.phase // 30) % 2 else 0
                bob = (0, -7, 0, -7)[frame] if dancing else 0
            pose = (self.dir, frame, look, bob, sway, twerk, jig)
            view = "f" if twerk is None else "b"
            if view != self.view:
                self.view, self.pose = view, None
                self.apply_vis()
            if pose == self.pose:
                dx, dy = self.x - self.drawn[0], self.y - self.drawn[1]
                if dx or dy:
                    app.cv.move(self.tag, dx, dy)
            else:
                k = self.size
                swing = (0, 4, 0, -4)[frame] * k
                for item, pts, part in (self.parts if view == "f" else self.back):
                    dx = dy = 0
                    if part == "leg0": dx, dy = swing, -max(swing, 0) / 2
                    elif part == "leg1": dx, dy = -swing, -max(-swing, 0) / 2
                    elif part == "wing": dy = swing * (4 if dancing else 2.5) / k
                    elif part == "head": dy = look
                    elif part == "belly": dy = jig
                    elif part == "top": dy = (twerk - 1) * 0.8 * k                       # спина ледь гойдається
                    elif part == "cheek0": dx, dy = -twerk * 0.7 * k, -twerk * 3.2 * k   # сідниці — по черзі
                    elif part == "cheek1": dx, dy = (2 - twerk) * 0.7 * k, -(2 - twerk) * 3.2 * k
                    coords = []
                    for i, v in enumerate(pts):
                        if i % 2:
                            coords.append(self.y + v + dy + bob)
                        else:
                            ox = dx
                            if sway:        # голова йде в один бік, стегна — в протилежний, ступні стоять
                                h = -pts[i + 1]
                                ox += sway * max(-1.0, min(1.0, (h - 30) / 25)) * min(1.0, h / 12)
                            coords.append(self.x + (v + ox) * self.dir)
                    app.cv.coords(item, *coords)
                self.pose = pose
            self.drawn = (self.x, self.y)

        def floor(self):
            """Найвища опора під ногами: панель завдань або верх незакритого вікна."""
            best = self.app.area[3]
            wins = self.app.windows
            for i, (l, t, r, b) in enumerate(wins):
                if l < self.x < r and t > 70 and self.y - 2 <= t < best:
                    if not any(a < self.x < c and e < t < f for a, e, c, f in wins[:i]):
                        best = t
            return best

        def covered(self):
            """Тіло персонажа лежить усередині вікна якоїсь програми."""
            px, py = self.x, self.y - 22
            return any(l < px < r and t < py < b for l, t, r, b in self.app.windows)

        def show(self, visible):
            if visible != self.vis:
                self.vis = visible
                self.apply_vis()

        def jump(self, power=11):
            self.vy, self.ground = -power, False

        def think(self, mouse):
            app = self.app
            self.phase += 1
            self.cool = max(0, self.cool - 1)
            self.dancing = self.app.party.get() or (
                self.elf and self.ground and self.app.music_playing())
            if self.held:
                return
            left, top, right, _ = app.area
            near = math.hypot(mouse[0] - self.x, mouse[1] - self.y + 20)
            food = min(app.food, key=lambda f: abs(f[1] - self.x) + abs(f[2] - self.y), default=None)
            if food and abs(food[1] - self.x) < 350 and abs(food[2] - self.y) < 120:
                self.wait = 0
                self.dir = 1 if food[1] > self.x else -1
                self.vx = self.dir * self.speed
                if abs(food[1] - self.x) < 20:
                    app.eat(food)
                    app.say(self, "♥")
            elif self.shy and near < 80:
                self.wait = 0
                self.dir = 1 if self.x > mouse[0] else -1
                self.vx = self.dir * self.speed * 1.8
            elif self.dancing:
                self.wait = 0
                self.vx = 0
                if self.elf:
                    self.dir = 1 if app.tick_no // 128 % 2 else -1   # тверк синхронний: усі ельфи в один бік
                elif self.phase % (70 if self.santa else 14) == 0:
                    self.dir *= -1
            elif self.wait:
                self.wait -= 1
                self.vx = 0
                if near < 250:
                    self.dir = 1 if mouse[0] > self.x else -1
            else:
                if random.random() < 0.008:
                    self.wait = random.randint(40, 140)
                if random.random() < 0.006:
                    self.dir *= -1
                self.vx = self.dir * self.speed
            if self.move == "fly":
                if self.wait:  # сова сідає на опору
                    self.vy = min(self.vy + 0.3, 3)
                else:
                    goal = top + 120 + (id(self) % 280)
                    self.vy = max(-3, min(3, (goal - self.y) * 0.03)) + math.sin(self.phase * 0.12)
            else:
                self.vy = min(self.vy + 0.8, 18)
                if self.ground:
                    if self.move == "hop" and self.vx:
                        self.jump(6)
                    elif random.random() < 0.003:
                        self.jump(17)  # стрибок на вікно
            floor = self.floor()
            self.x += self.vx
            self.y += self.vy
            self.ground = self.vy >= 0 and self.y >= floor
            if self.ground:
                self.y, self.vy = floor, 0
            if not left + 30 < self.x < right - 30:
                self.x = max(left + 30, min(right - 30, self.x))
                self.dir = 1 if self.x < (left + right) / 2 else -1
            self.y = max(top + 60, self.y)


    class Forest:
        """Шар із тваринами та ельфами поверх вікон."""
        def __init__(self, app):
            self.app, self.root = app, app.root
            self.area = work_area()
            self.W, self.H = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.windows, self.items, self.food, self.balls, self.texts = [], [], [], [], []
            self.drag, self.tick_no, self.keys, self.shown = None, 0, {}, True
            self.animate = tk.BooleanVar(value=True)
            self.hide_behind = tk.BooleanVar(value=True)
            self.kind = tk.StringVar(value="Лисиця")
            self.party = tk.BooleanVar(value=False)
            self.bulbs, self.lanterns, self.halos, self.rockets, self.sparks = [], [], {}, [], []
            self.next_rocket = 0
            self.neon, self.party_music = [], False
            self.front = tk.Toplevel(self.root)
            self.front.overrideredirect(True)
            self.front.geometry(f"{self.W}x{self.H}+0+0")
            self.front.config(bg=KEY)
            self.front.attributes("-transparentcolor", KEY)
            self.front.attributes("-topmost", True)
            self.cv = tk.Canvas(self.front, bg=KEY, highlightthickness=0)
            self.cv.pack(fill="both", expand=True)
            self.front.update_idletasks()
            app.apply_exstyle(self.front, False)
            for event, fn in (("<ButtonPress-1>", self.press), ("<B1-Motion>", self.motion),
                              ("<ButtonRelease-1>", self.release), ("<Button-3>", self.right_click)):
                self.cv.tag_bind("creature", event, fn)
            self.loop()

        def show_layer(self, show):
            if not show:
                self.front.withdraw()
                return
            self.front.deiconify()
            self.front.attributes("-topmost", True)
            self.app.apply_exstyle(self.front, False)

        def music_playing(self):
            a = self.app
            try:
                return bool(a._carol_busy and a._audio_bytes is not None) or bool(a._music and a._music[2])
            except Exception:
                return False

        def crowd(self, n):
            for _ in range(n):
                self.spawn(pick(list(KINDS)))

        def loop(self):
            start = time.perf_counter()
            show = self.app.running and not self.app._quiet and bool(self.items or self.rockets or self.sparks)
            if show != self.shown:
                self.shown = show
                self.show_layer(show)
            if show:
                self.tick_no += 1
                p = wintypes.POINT()
                U.GetCursorPos(ctypes.byref(p))
                if self.tick_no % 20 == 1:
                    self.windows, self.area = list_windows(), work_area()
                    self.front.lift()
                if self.pressed(0x77) and self.items:
                    self.snowball(min(self.items, key=lambda c: math.hypot(c.x - p.x, c.y - p.y)))
                if self.pressed(0x78):
                    self.feed(p.x, p.y)
                hide = self.hide_behind.get()
                for c in self.items:
                    c.think((p.x, p.y))
                    visible = c.held or not (hide and c.covered())
                    if visible:
                        c.draw()
                    c.show(visible)
                self.interact()
                self.effects()
                self.party_fx()
            spent = (time.perf_counter() - start) * 1000
            delay = 1000 / FPS - spent if show else 500
            self.root.after(frame_wait_ms(delay, spent, self.app.eco_on.get()), self.loop)

        # ---------- нічна вечірка ----------
        def set_party(self, on=None):
            on = self.party.get() if on is None else bool(on)
            self.party.set(on)
            self.party_song(on)
            if on:
                self.party_crowd()
                self.party_decor()
                self.next_rocket = self.tick_no + 15
            else:
                self.party_off()

        def party_song(self, on):
            """На час вечірки вмикаємо святкову музику Nimbo, якщо вона була вимкнена; потім повертаємо як було."""
            try:
                music = self.app.carols_on
                if on and not music.get():
                    self.party_music = True
                    music.set(True)
                elif not on and self.party_music:
                    self.party_music = False
                    music.set(False)
            except Exception:
                self.party_music = False

        def party_crowd(self):
            """Докидаємо ельфів, духів і звірят, щоб було кому танцювати (до 18 персонажів)."""
            left, top, right, bottom = self.area
            width = right - left
            if not any(c.santa for c in self.items):     # Санта — посередині, на передньому плані
                self.items.append(Creature(self, SANTA, (left + right) / 2, bottom - 200))
            cast = [k for k in KINDS if k.startswith("Ельф")] * 2 + [
                "Лисиця", "Лісовий дух", "Лісовий дух", "Снігова пухнастка", "Снігова пухнастка",
                "Сова", "Олень", "Заєць", "Білка", "Пінгвін"]
            for kind in cast:
                if len(self.items) >= 19:
                    break
                self.items.append(Creature(self, kind, rnd(left + width * 0.1, right - width * 0.1),
                                           rnd(top + 80, bottom - 300)))

        def party_decor(self):
            """Гірлянда вгорі екрана та ліхтарі над панеллю завдань."""
            cv = self.cv
            cv.delete("deco")
            left, top, right, bottom = self.area
            end = max(left + 300, right - 180)          # кут із кнопками вікон лишаємо вільним
            n = 30
            pts = [(left + (end - left) * i / (n - 1), top + 4 + 144 * (i / (n - 1)) * (1 - i / (n - 1)))
                   for i in range(n)]
            cv.create_line(*[v for pt in pts for v in pt], fill="#3b4150", width=2, smooth=True, tags=("deco",))
            self.bulbs = [cv.create_oval(x - 5, y + 1, x + 5, y + 14, fill=PARTY_COLORS[i % len(PARTY_COLORS)],
                                         outline="#222831", tags=("deco",)) for i, (x, y) in enumerate(pts)]
            self.lanterns = []
            for i in range(6):
                x, y = left + (right - left) * (i + 0.5) / 6, bottom - 70
                cv.create_line(x, bottom, x, y, fill="#4a3a2a", width=3, tags=("deco",))
                cv.create_polygon(x - 9, y - 22, x + 9, y - 22, x, y - 32, fill="#5a3b1e", outline="", tags=("deco",))
                cv.create_oval(x - 10, y - 22, x + 10, y, fill="#ffcf6b", outline="#b8791f", width=2, tags=("deco",))
                self.lanterns.append(cv.create_oval(x - 24, y - 36, x + 24, y + 14, outline="#ffd98a", width=2,
                                                    tags=("deco",)))
            # неонова вивіска під гірляндою
            mid, y = (left + end) / 2, top + 96
            size = max(20, min(40, int((right - left) / 44)))
            half = size * 6.2
            self.neon = [
                cv.create_line(mid - half, y - size * 1.1, mid + half, y - size * 1.1, fill=NEON[1], width=3, tags=("deco",)),
                cv.create_line(mid - half, y + size * 1.1, mid + half, y + size * 1.1, fill=NEON[1], width=3, tags=("deco",)),
                cv.create_text(mid, y, text="З НОВИМ РОКОМ!", fill=NEON[0], font=("Segoe UI", size, "bold"),
                               tags=("deco",))]
            cv.tag_lower("deco")

        def party_off(self):
            self.cv.delete("deco")
            self.cv.delete("halo")
            self.bulbs, self.lanterns, self.halos, self.neon = [], [], {}, []

        def party_fx(self):
            cv, t = self.cv, self.tick_no
            if self.party.get():
                if t % 6 == 0:                              # гірлянда мерехтить
                    step = t // 6
                    for i, bulb in enumerate(self.bulbs):
                        col = PARTY_COLORS[(i + step) % len(PARTY_COLORS)]
                        cv.itemconfigure(bulb, fill=col if (i + step // 2) % 3 else mix_hex(col, KEY, 0.7))
                beat = t // 8 % 2
                if t % 8 == 0:                              # 8 кадрів — одна доля
                    for glow in self.lanterns:
                        cv.itemconfigure(glow, width=4 if beat else 1, outline="#ffe6a8" if beat else "#c9923f")
                    for gone in [c for c in self.halos if c not in self.items]:
                        cv.delete(self.halos.pop(gone)[0])
                    step = t // 8                           # неон блимає в такт
                    for i, item in enumerate(self.neon):
                        cv.itemconfigure(item, fill=NEON[(step // 2 + (i < 2)) % len(NEON)])
                if t % 150 == 20:                           # Санта сміється й підспівує
                    for c in self.items:
                        if c.santa and c.ground and not c.held:
                            self.say(c, pick(SANTA_LINES))
                for c in self.items:                        # сяйво навколо кожного персонажа
                    halo = self.halos.get(c)
                    if halo is None:
                        col = GLOW.get(c.kind) or PARTY_COLORS[id(c) // 16 % len(PARTY_COLORS)]
                        item = cv.create_oval(0, 0, 0, 0, outline=col, width=3, tags=("halo",))
                        cv.tag_lower(item, c.parts[0][0])
                        halo = self.halos[c] = [item, col]
                    r, mid = (36 if beat else 31) * c.size, 34 * c.size
                    cv.coords(halo[0], c.x - r, c.y - mid - r, c.x + r, c.y - mid + r)
                    if t % 8 == 0:
                        cv.itemconfigure(halo[0], state="normal" if c.vis else "hidden",
                                         outline=halo[1] if beat else mix_hex(halo[1], KEY, 0.5))
                if t >= self.next_rocket and len(self.rockets) < 5:
                    self.launch()
                    self.next_rocket = t + random.randint(12, 45)
            self.update_fireworks()

        def salute(self):
            for _ in range(3):
                self.launch()

        def launch(self):
            left, top, right, bottom = self.area
            x = rnd(left + 120, right - 120)
            goal = rnd(top + 90, top + (bottom - top) * 0.45)
            item = self.cv.create_line(x, bottom - 10, x, bottom + 6, fill="#fff1c9", width=3, tags=("rocket",))
            self.rockets.append([item, x, bottom - 10, goal, pick(PARTY_COLORS)])

        def burst(self, x, y, col):
            style, second = pick(("ball", "ring", "willow")), pick(PARTY_COLORS)
            big = self.party.get() and random.random() < 0.35     # на вечірці трапляються великі залпи
            count, power = (60, 1.5) if big else (36, 1.0)
            for i in range(max(0, min(count, 420 - len(self.sparks)))):
                if style == "ring":
                    angle, speed = 2 * math.pi * i / count, 7.0 * power
                else:
                    angle = rnd(0, 2 * math.pi)
                    speed = (rnd(2, 6) if style == "willow" else rnd(3, 10)) * power
                life = random.randint(55, 70) if style == "willow" else random.randint(28, 40)
                c = col if i % 2 else second
                item = self.cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill=c, outline="", tags=("spark",))
                self.sparks.append([item, x, y, math.cos(angle) * speed, math.sin(angle) * speed, life, life, c])

        def update_fireworks(self):
            cv = self.cv
            for r in self.rockets[:]:
                item, x, y, goal, col = r
                y -= 15
                if y <= goal:
                    cv.delete(item)
                    self.rockets.remove(r)
                    self.burst(x, y, col)
                else:
                    r[2] = y
                    cv.coords(item, x, y, x, y + 20)
            fade = self.tick_no % 3 == 0
            for s in self.sparks[:]:
                item, x, y, vx, vy, life, span, col = s
                life -= 1
                if life <= 0:
                    cv.delete(item)
                    self.sparks.remove(s)
                    continue
                vx, vy = vx * 0.95, vy * 0.95 + 0.2
                x, y = x + vx, y + vy
                s[1:6] = [x, y, vx, vy, life]
                k = life / span
                size = 1.5 + 2.2 * k
                cv.coords(item, x - size, y - size, x + size, y + size)
                if fade:
                    cv.itemconfigure(item, fill=mix_hex(col, KEY, (1 - k) ** 2))

        # ---------- дії ----------
        def spawn(self, kind, count=1):
            left, top, right, bottom = self.area
            for _ in range(min(count, LIMIT - len(self.items))):
                self.items.append(Creature(self, kind, rnd(left + 50, right - 50), rnd(top + 80, bottom - 300)))

        def clear(self):
            self.cv.delete("all")
            self.items, self.food, self.balls, self.texts, self.drag = [], [], [], [], None
            self.party.set(False)
            self.party_song(False)
            self.bulbs, self.lanterns, self.halos, self.rockets, self.sparks = [], [], {}, [], []
            self.neon = []

        def say(self, c, text):
            if len(self.texts) > 10 or not c.vis:
                return
            item = self.cv.create_text(c.x, c.y - 70 * c.size - (8 if c.santa else 0), text=text,
                                       fill="#e8101f" if c.santa else "#ff5c8a",
                                       font=("Segoe UI", 20 if c.santa else 16, "bold"))
            self.texts.append([item, 30])

        def feed(self, x, y):
            if len(self.food) < 20:
                item = self.cv.create_text(x, y, text="●", fill="#d98c3f", font=("Segoe UI", 16))
                self.food.append([item, x, y, 0, 0])

        def eat(self, food):
            self.cv.delete(food[0])
            self.food.remove(food)

        def snowball(self, target):
            x = self.area[0] if target.x > self.W / 2 else self.area[2]
            item = self.cv.create_oval(0, 0, 0, 0, fill="#ffffff", outline="#b9cbe0")
            self.balls.append([item, x, target.y - 200, target])

        def under(self):
            tags = self.cv.gettags("current")
            return next((c for c in self.items if c.tag in tags), None)

        def press(self, e):
            c = self.under()
            if c:
                c.held = True
                self.drag = [c, e.x, e.y, 0, 0, 0]

        def motion(self, e):
            if self.drag:
                c, x, y, _, _, dist = self.drag
                c.x, c.y = c.x + e.x - x, c.y + e.y - y
                self.drag = [c, e.x, e.y, e.x - x, e.y - y, dist + abs(e.x - x) + abs(e.y - y)]
                c.draw()

        def release(self, e):
            if not self.drag:
                return
            c, _, _, vx, vy, dist = self.drag
            self.drag, c.held, c.wait = None, False, 0
            if dist < 6:  # звичайний клік
                c.jump()
                c.dir *= -1
                self.say(c, pick(("Привіт!", "♪", "★", "♥", "Хо-хо!")))
            else:
                c.vy = max(-18, min(18, vy))
                c.dir = 1 if vx >= 0 else -1

        def right_click(self, e):
            c = self.under()
            if not c:
                return
            if e.state & 0x4:  # Ctrl
                self.cv.delete(c.tag)
                self.items.remove(c)
            elif e.state & 0x1:  # Shift
                self.snowball(c)
            else:
                self.feed(c.x + 40 * c.dir, c.y - 80)

        def pressed(self, vk):
            down = bool(U.GetAsyncKeyState(vk) & 0x8000)
            was, self.keys[vk] = self.keys.get(vk, False), down
            return down and not was

        def interact(self):
            if self.tick_no % 8:
                return
            order = sorted(self.items, key=lambda c: c.x)  # порівнюємо лише сусідів
            for a, b in zip(order, order[1:]):
                if abs(a.x - b.x) > 60 or abs(a.y - b.y) > 40 or a.held or b.held:
                    continue
                if a.hunter != b.hunter and (a.shy or b.shy) and not self.party.get():
                    prey = a if a.shy else b
                    other = b if prey is a else a
                    prey.dir = 1 if prey.x >= other.x else -1
                    prey.wait = 0
                    if prey.ground:
                        prey.jump(12)
                elif not a.cool and not b.cool:
                    elves = a.kind.startswith("Ельф") and b.kind.startswith("Ельф")
                    self.say(a, "Подарунок!" if elves else "♥")
                    a.cool = b.cool = 900
                    a.wait = b.wait = 45
                    a.dir, b.dir = 1, -1

        def effects(self):
            for f in self.food[:]:
                f[4] += 1
                if f[4] > 1200:
                    self.eat(f)
                    continue
                floor = self.area[3] - 8
                if f[2] < floor:
                    f[3] += 0.6
                    f[2] = min(floor, f[2] + f[3])
                    self.cv.coords(f[0], f[1], f[2])
            for ball in self.balls[:]:
                item, x, y, target = ball
                if target not in self.items:
                    self.cv.delete(item); self.balls.remove(ball)
                    continue
                dx, dy = target.x - x, target.y - 25 - y
                d = math.hypot(dx, dy)
                if d < 24:
                    self.cv.delete(item); self.balls.remove(ball)
                    target.jump(9)
                    self.say(target, "Бух! ❄")
                else:
                    ball[1], ball[2] = x + dx / d * 22, y + dy / d * 22
                    self.cv.coords(item, x - 8, y - 8, x + 8, y + 8)
            for t in self.texts[:]:
                t[1] -= 1
                self.cv.move(t[0], 0, -1)
                if t[1] <= 0:
                    self.cv.delete(t[0]); self.texts.remove(t)


    return Forest, list(KINDS)


# ---------- автооновлення з GitHub ----------
UPDATE_REPO = "mamchurkiril/Nimbo"
UPDATE_HOSTS = ("api.github.com", "github.com", "raw.githubusercontent.com")
UPDATE_EVERY_H = 20                              # як часто перевіряти у фоні
SCRIPT_PATH = os.path.abspath(__file__)


def build_key(text):
    """Ключ для порівняння збірок: «ДД.ММ.РРРР.N» (як BUILD) або звичайне «1.2.3»."""
    nums = [int(n) for n in re.findall(r"\d+", str(text))[:6]]
    if len(nums) >= 3 and 1 <= nums[0] <= 31 and 1 <= nums[1] <= 12 and 2000 <= nums[2] <= 2999:
        return (1, nums[2], nums[1], nums[0], nums[3] if len(nums) > 3 else 0)
    return (0,) + tuple(nums)


class Updater:
    """Перевірка й встановлення нових збірок із GitHub. Уся мережа — у фоновому потоці;
    Tk чіпає лише головний потік (черга + after). Нічого не ставиться без перевірок:
    лише адреси GitHub, контрольна сума SHA-256 (якщо є), перевірка синтаксису Python,
    резервна копія попередньої збірки."""
    MAX_BYTES = 110 * 1024 * 1024        # ліміт GitHub на файл — 100 МБ

    def __init__(self, app):
        self.app = app
        root = app.root
        self.status = tk.StringVar(master=root, value="Оновлення ще не перевірялись")
        self.detail = tk.StringVar(master=root, value="Натисніть «Перевірити», щоб порівняти з GitHub.")
        self.latest = tk.StringVar(master=root, value="—")
        self.state = "idle"       # idle | checking | uptodate | available | downloading | ready | error
        self.progress = 0.0       # 0..1; від’ємне — невідомо скільки
        self.info = None
        self.notes = ""
        self.staged = None
        self.tick = 0
        self._q = queue.Queue()
        self._thread = None
        self._pump_id = None

    # ---------- стан і черга ----------
    @property
    def busy(self):
        return self._thread is not None and self._thread.is_alive()

    def set(self, state=None, status=None, detail=None, progress=None):
        if state is not None:
            self.state = state
        if status is not None:
            self.status.set(status)
        if detail is not None:
            self.detail.set(detail)
        if progress is not None:
            self.progress = progress
        self.app.update_ui_refresh()

    def _post(self, **kw):                       # лише з робочого потоку
        self._q.put(kw)

    def _pump(self):
        self._pump_id = None
        try:
            while True:
                kw = self._q.get_nowait()
                if "info" in kw:
                    self.info = kw.pop("info")
                if "notes" in kw:
                    self.notes = kw.pop("notes")
                if "latest" in kw:
                    self.latest.set(kw.pop("latest"))
                if "checked" in kw:
                    self.app.update_checked.set(kw.pop("checked"))
                    self.app.schedule_save()
                note = kw.pop("notify", None)
                auto = kw.pop("auto_install", False)
                self.set(**kw)
                if note:
                    self.app.say(note)
                if auto:
                    self.install()
        except queue.Empty:
            pass
        self.tick += 1
        if self.busy or not self._q.empty():
            self._pump_id = self.app.root.after(90, self._pump)
            if self.progress < 0:
                self.app.update_ui_refresh()     # рухома смужка, поки невідомо скільки
        else:
            self.app.update_ui_refresh()

    def _start(self, fn, *args):
        if self.busy:
            return False
        self._thread = threading.Thread(target=fn, args=args, daemon=True)
        self._thread.start()
        if self._pump_id is None:
            self._pump_id = self.app.root.after(90, self._pump)
        return True

    # ---------- мережа ----------
    @staticmethod
    def _allowed(url):
        import urllib.parse
        p = urllib.parse.urlparse(url)
        host = p.hostname or ""
        return p.scheme == "https" and (host in UPDATE_HOSTS or host.endswith(".githubusercontent.com"))

    def _get(self, url, limit=2_000_000, progress=None, rng=None):
        import urllib.request
        if not self._allowed(url):
            raise ValueError("Адреса не належить GitHub.")
        headers = {"User-Agent": "Nimbo-updater"}
        if url.startswith("https://api.github.com/"):
            headers["Accept"] = "application/vnd.github+json"
        if rng:
            headers["Range"] = rng
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
            if not self._allowed(resp.geturl()):
                raise ValueError("Перенаправлення веде не на GitHub.")
            total = int(resp.headers.get("Content-Length") or 0)
            if total > limit and not rng:
                raise ValueError("Файл завеликий.")
            chunks, got = [], 0
            while True:
                part = resp.read(65536)
                if not part:
                    break
                got += len(part)
                if got > limit:
                    raise ValueError("Файл завеликий.")
                chunks.append(part)
                if progress and total:
                    progress(min(1.0, got / total))
            return b"".join(chunks)

    @staticmethod
    def _why(e):
        import urllib.error
        if isinstance(e, urllib.error.HTTPError):
            if e.code == 404:
                return "Репозиторій не знайдено або він приватний."
            if e.code in (403, 429):
                return "GitHub тимчасово обмежив запити. Спробуйте за годину."
            return f"GitHub відповів помилкою {e.code}."
        if isinstance(e, urllib.error.URLError):
            return "Немає зʼєднання з інтернетом."
        if isinstance(e, (SyntaxError, UnicodeDecodeError)):
            return "Завантажений файл пошкоджений — оновлення скасовано, нічого не змінено."
        return (str(e) or e.__class__.__name__)[:200]

    def _pick_asset(self, assets):
        frozen = getattr(sys, "frozen", False)
        mine = os.path.basename(sys.executable if frozen else SCRIPT_PATH).lower()
        ext = ".exe" if frozen else ".py"
        pool = [a for a in assets if a["name"].lower().endswith(ext) and a["url"]]
        for a in pool:
            if a["name"].lower() == mine:
                return a
        pool.sort(key=lambda a: (any(w in a["name"].lower() for w in ("setup", "install")),
                                 "nimbo" not in a["name"].lower()))
        return pool[0] if pool else None

    def _manifest(self):
        """version.json поруч із Nimbo.exe в гілці main: {"build", "sha256", "file", "notes", "page"}."""
        import urllib.error
        import urllib.parse
        frozen = getattr(sys, "frozen", False)
        for branch in ("main", "master"):
            base = f"https://raw.githubusercontent.com/{UPDATE_REPO}/{branch}/"
            try:
                man = json.loads(self._get(base + "version.json", limit=200_000).decode("utf-8-sig"))
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):
                    continue
                raise
            if not isinstance(man, dict) or not man.get("build"):
                continue
            name = str(man.get("file") or "Nimbo.exe")
            if not frozen and man.get("script"):
                name = str(man["script"])             # з вихідного коду можна оновитись лише .py-файлом
            if "/" in name or "\\" in name or name.startswith("."):
                raise ValueError("Некоректне імʼя файла у version.json.")
            sha = str(man.get("sha256") or "").strip().lower()
            notes = man.get("notes") or ""
            if isinstance(notes, list):
                notes = "\n".join("• " + str(n) for n in notes)
            asset = dict(name=name, url=base + urllib.parse.quote(name), size=int(man.get("size") or 0),
                         digest="sha256:" + sha if re.fullmatch(r"[0-9a-f]{64}", sha) else "")
            return dict(version=str(man["build"]), notes=str(notes),
                        page=str(man.get("page") or f"https://github.com/{UPDATE_REPO}"),
                        sums=[], asset=asset, manual=not frozen and not name.lower().endswith(".py"))
        return None

    def _release(self):
        """Запасний шлях: GitHub Releases, якщо ви колись почнете публікувати релізи."""
        import urllib.error
        try:
            rel = json.loads(self._get(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest").decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            return None
        if not rel.get("tag_name"):
            return None
        assets = [dict(name=a.get("name", ""), url=a.get("browser_download_url", ""),
                       size=a.get("size", 0), digest=a.get("digest") or "")
                  for a in rel.get("assets", [])]
        info = dict(version=str(rel["tag_name"]).lstrip("vV"), notes=rel.get("body") or "",
                    page=rel.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases",
                    sums=[a for a in assets if "sha256" in a["name"].lower()],
                    asset=self._pick_asset(assets), manual=False)
        return info if info["asset"] else None

    def _blob_fallback(self):
        """Без version.json: порівнюємо запущений Nimbo.exe з файлом у репозиторії за git-сумою.
        Це не каже «новіший чи старіший», лише «інший», тому в тексті так і написано."""
        import hashlib
        if not getattr(sys, "frozen", False):
            return None
        meta = json.loads(self._get(f"https://api.github.com/repos/{UPDATE_REPO}/contents/Nimbo.exe").decode("utf-8"))
        remote, url = str(meta.get("sha") or ""), str(meta.get("download_url") or "")
        if not remote or not url:
            return None
        h = hashlib.sha1(b"blob %d\0" % os.path.getsize(sys.executable))
        with open(sys.executable, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        same = h.hexdigest() == remote
        return dict(version=BUILD if same else "інша збірка", notes="", sums=[], manual=False,
                    page=f"https://github.com/{UPDATE_REPO}", force_newer=not same,
                    asset=dict(name="Nimbo.exe", url=url, size=int(meta.get("size") or 0),
                               digest="git-sha1:" + remote))

    def _latest(self):
        info = self._manifest() or self._release() or self._blob_fallback()
        if info is None:
            raise ValueError("У репозиторії немає version.json, релізів чи Nimbo.exe для порівняння.")
        return info

    # ---------- перевірка ----------
    def check(self, silent=False):
        if self.state == "ready" or self.busy:
            return
        self._start(self._check_job, silent)
        self.set(state="checking", status="Перевіряю оновлення…", detail="Звертаюсь до GitHub.", progress=-1.0)

    def _check_job(self, silent):
        try:
            info = self._latest()
            stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            newer = info.get("force_newer") or build_key(info["version"]) > build_key(BUILD)
            if newer:
                title = ("Є інша збірка на GitHub" if info.get("force_newer")
                         else f"Доступна збірка {info['version']}")
                if info.get("manual"):
                    detail = "Ви запустили Nimbo з вихідного коду (.py). Готову збірку Nimbo.exe можна завантажити зі сторінки репозиторію."
                elif info.get("force_newer"):
                    detail = "Файл на GitHub відрізняється від вашого. Налаштування збережуться."
                else:
                    detail = "Нова версія чекає на встановлення. Налаштування збережуться."
                self._post(info=info, notes=info.get("notes", ""), latest=info["version"], checked=stamp,
                           state="available", status=title, detail=detail, progress=0.0,
                           notify="Доступне оновлення Nimbo." if silent else None,
                           auto_install=bool(silent and self.app.auto_update_install.get()
                                             and not info.get("manual")))
            else:
                self._post(info=info, notes=info.get("notes", ""), latest=info["version"], checked=stamp,
                           state="uptodate", status="У вас остання версія",
                           detail=f"Збірка {BUILD} — найновіша на GitHub.", progress=1.0)
        except Exception as e:
            self._post(state="error", status="Не вдалося перевірити", detail=self._why(e), progress=0.0)

    def auto_check(self):
        app = self.app
        try:
            if app.auto_update.get() and not self.busy and self.state not in ("ready", "downloading"):
                last, due = app.update_checked.get(), True
                if last:
                    try:
                        age = datetime.datetime.now() - datetime.datetime.strptime(last, "%Y-%m-%d %H:%M")
                        due = age.total_seconds() > UPDATE_EVERY_H * 3600
                    except ValueError:
                        due = True
                if due:
                    self.check(silent=True)
        finally:
            app.root.after(6 * 3600 * 1000, self.auto_check)

    # ---------- встановлення ----------
    def install(self):
        if not self.info or self.busy or self.state != "available":
            return
        if self.info.get("manual"):
            self.app.update_open_page()
            return
        self.set(state="downloading", status="Завантажую оновлення…",
                 detail="Файл береться лише з GitHub й перевіряється перед встановленням.", progress=0.0)
        self._start(self._install_job, self.info)

    def _verify_digest(self, data, asset, info):
        """True — сума збіглась; False — суми немає; збіг порушено — помилка."""
        import hashlib
        got = hashlib.sha256(data).hexdigest()
        want = ""
        digest = str(asset.get("digest") or "")
        if digest.lower().startswith("git-sha1:"):        # git-сума файла з API репозиторію
            got = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            want = digest[9:].strip().lower()
        elif digest.lower().startswith("sha256:"):
            want = digest[7:].strip().lower()
        if not want:
            for s in info.get("sums", []):
                try:
                    text = self._get(s["url"], limit=200_000).decode("utf-8", "replace")
                except Exception:
                    continue
                for line in text.splitlines():
                    parts = line.split()
                    if len(parts) >= 2 and parts[-1].lstrip("*") == asset["name"]:
                        want = parts[0].lower()
                        break
                if want:
                    break
        if not want:
            return False
        if got != want:
            raise ValueError("Контрольна сума не збігається — файл не встановлено.")
        return True

    def backup_dir(self):
        folder = os.path.join(data_dir(), "backup")
        os.makedirs(folder, exist_ok=True)
        return folder

    def backups(self):
        try:
            folder = self.backup_dir()
            names = [n for n in os.listdir(folder) if n.endswith(".bak")]
        except OSError:
            return []
        paths = [os.path.join(folder, n) for n in names]
        return sorted(paths, key=os.path.getmtime, reverse=True)

    def _stage_script(self, data):
        import shutil
        text = data.decode("utf-8-sig")
        m = re.search(r'^BUILD\s*=\s*"([^"]+)"', text, re.M)
        if not m or "__main__" not in text:
            raise ValueError("Файл не схожий на програму Nimbo — оновлення скасовано.")
        if build_key(m.group(1)) <= build_key(BUILD):
            raise ValueError(f"На GitHub лежить збірка {m.group(1)}, вона не новіша за вашу.")
        compile(text, "nimbo_update", "exec")           # кине SyntaxError, якщо файл пошкоджений
        backup = os.path.join(self.backup_dir(), f"{os.path.basename(SCRIPT_PATH)}.{BUILD}.bak")
        shutil.copy2(SCRIPT_PATH, backup)
        for old in self.backups()[3:]:                  # лишаємо три останні копії
            try:
                os.remove(old)
            except OSError:
                pass
        tmp = SCRIPT_PATH + ".update"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, SCRIPT_PATH)
        return m.group(1)

    def _stage_exe(self, data):
        new = os.path.join(os.path.dirname(sys.executable), "Nimbo_update.exe")
        with open(new, "wb") as f:
            f.write(data)
        self.staged = new

    def _install_job(self, info):
        try:
            asset = info["asset"]
            frozen = getattr(sys, "frozen", False)
            data = self._get(asset["url"], limit=self.MAX_BYTES,
                             progress=lambda p: self._post(progress=p))
            self._post(status="Перевіряю файл…", detail="Контрольна сума й синтаксис.", progress=1.0)
            verified = self._verify_digest(data, asset, info)
            if frozen:
                if not verified:
                    raise ValueError("Для .exe потрібна контрольна сума: додайте sha256 у version.json "
                                     "(його створює make_update.py).")
                if data[:2] != b"MZ":
                    raise ValueError("Це не програма Windows (.exe).")
                self._stage_exe(data)
                new = info["version"]
            else:
                new = self._stage_script(data)
            tail = "Контрольну суму перевірено." if verified else "Контрольної суми в релізі немає — перевірено синтаксис."
            title = "Оновлення встановлено" if info.get("force_newer") else f"Збірку {new} встановлено"
            self._post(state="ready", latest=new, status=title,
                       detail=f"{tail} Перезапустіть Nimbo, щоб почати працювати з новою версією.",
                       progress=1.0, notify=f"Nimbo {new} готовий — перезапустіть програму.")
        except Exception as e:
            self._post(state="error", status="Не вдалося встановити", detail=self._why(e), progress=0.0)

    def restore(self):
        import shutil
        files = self.backups()
        if self.busy:
            return
        if getattr(sys, "frozen", False):
            bak = sys.executable + ".bak"
            if not os.path.exists(bak):
                self.app.say("Попередньої збірки ще немає: вона з’являється після першого оновлення.")
                return
            try:
                new = os.path.join(os.path.dirname(sys.executable), "Nimbo_update.exe")
                shutil.copy2(bak, new)
                self.staged = new
            except OSError as e:
                self.set(state="error", status="Не вдалося повернути збірку", detail=self._why(e), progress=0.0)
                return
            self.set(state="ready", status="Попередню збірку підготовлено",
                     detail="Перезапустіть Nimbo — стара версія повернеться на місце.", progress=1.0)
            return
        if not files:
            self.app.say("Попередньої збірки ще немає: вона з’являється після першого оновлення.")
            return
        try:
            shutil.copy2(files[0], SCRIPT_PATH)
        except OSError as e:
            self.set(state="error", status="Не вдалося повернути збірку", detail=self._why(e), progress=0.0)
            return
        name = os.path.basename(files[0])
        self.set(state="ready", status="Попередню збірку повернено",
                 detail=f"Файл {name}. Перезапустіть Nimbo.", progress=1.0)

    def restart(self):
        import subprocess
        flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0       # DETACHED_PROCESS | NEW_PROCESS_GROUP
        try:
            if getattr(sys, "frozen", False) and self.staged and os.path.exists(self.staged):
                cur, new = sys.executable, self.staged
                args = "".join(f' "{a}"' for a in sys.argv[1:])
                inner = (f'copy /y "{cur}" "{cur}.bak" >nul 2>&1 & '
                         f'(for /l %i in (1,1,15) do @if exist "{new}" (move /y "{new}" "{cur}" >nul 2>&1 '
                         f'|| ping -n 2 127.0.0.1 >nul)) & start "" "{cur}"{args}')
                subprocess.Popen('cmd /s /c "' + inner + '"', creationflags=flags, close_fds=True)
            else:
                helper = "import subprocess,sys,time;time.sleep(3);subprocess.Popen(sys.argv[1:])"
                subprocess.Popen([sys.executable, "-c", helper, sys.executable, SCRIPT_PATH] + sys.argv[1:],
                                 creationflags=flags, close_fds=True)
        except Exception as e:
            self.set(state="error", status="Не вдалося перезапустити", detail=self._why(e), progress=0.0)
            return
        self.app.quit()


class ForestApp(SeasonalSnowApp):
    _forest = None

    # ---------- автооновлення: сторінка «Оновлення» ----------
    def upd(self):
        u = self.__dict__.get("_upd")
        if u is None:
            u = self._upd = Updater(self)
            self.root.after(25000, u.auto_check)            # перша тиха перевірка після запуску
        return u

    @staticmethod
    def update_plain(text):
        """Примітки релізу без розмітки Markdown, не довші за кілька абзаців."""
        out = []
        for line in str(text or "").replace("\r", "").splitlines():
            line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
            line = re.sub(r"^\s*[-*+]\s+", "• ", line)
            line = re.sub(r"(\*\*|__|`)", "", line)
            line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
            out.append(line.rstrip())
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
        return text[:1400] + ("…" if len(text) > 1400 else "")

    def update_state_color(self):
        C, st = self.C, self.upd().state
        return {"uptodate": C["ok"], "ready": C["ok"], "available": "#f59e0b",
                "error": C["err"]}.get(st, C["accent"])

    def page_update(self, f):
        C, s, u = self.C, self.ui_px, self.upd()
        ui = self._upd_ui = {}
        hero = tk.Frame(f, bg=C["card"])
        round_corners(hero, s(16), C["bg"], C["card"], C["line"])
        hero.pack(fill="x", padx=24, pady=(16, 0))
        top = tk.Frame(hero, bg=C["card"])
        top.pack(fill="x", padx=22, pady=(22, 0))
        ui["badge"] = tk.Canvas(top, width=s(68), height=s(68), bg=C["card"], highlightthickness=0)
        ui["badge"].pack(side="left", padx=(0, 18))
        txt = tk.Frame(top, bg=C["card"])
        txt.pack(side="left", fill="x", expand=True)
        tk.Label(txt, textvariable=u.status, bg=C["card"], fg=C["fg"], font=self.ui_font(16, True),
                 anchor="w").pack(anchor="w")
        tk.Label(txt, textvariable=u.detail, bg=C["card"], fg=C["muted"], font=self.ui_font(10),
                 anchor="w", justify="left", wraplength=s(440)).pack(anchor="w", pady=(4, 0))
        chips = tk.Frame(hero, bg=C["card"])
        chips.pack(fill="x", padx=22, pady=(16, 0))
        for caption, text, var in (("Ваша збірка", BUILD, None), ("На GitHub", "", u.latest)):
            pill = tk.Frame(chips, bg=C["soft"], highlightthickness=1, highlightbackground=C["line"], padx=12, pady=6)
            pill.pack(side="left", padx=(0, 10))
            tk.Label(pill, text=caption, bg=C["soft"], fg=C["muted"], font=self.ui_font(9)).pack(side="left")
            tk.Label(pill, text=text, textvariable=var, bg=C["soft"], fg=C["fg"],
                     font=self.ui_font(10, True)).pack(side="left", padx=(8, 0))
        ui["bar"] = tk.Canvas(hero, height=s(10), bg=C["card"], highlightthickness=0)
        ui["bar"].pack(fill="x", padx=22, pady=(18, 0))
        ui["bar"].bind("<Configure>", lambda e: self.update_ui_refresh())
        btns = tk.Frame(hero, bg=C["card"])
        btns.pack(fill="x", padx=22, pady=(16, 22))
        ui["check"] = self.ui_button(btns, "Перевірити оновлення", u.check)
        ui["install"] = self.ui_button(btns, "Встановити оновлення", u.install, accent=True)
        ui["restart"] = self.ui_button(btns, "Перезапустити Nimbo", u.restart, accent=True)
        ui["page"] = self.ui_button(btns, "Що змінилось", self.update_open_page)
        ui["btns"] = btns

        group = self.ui_group(f, "Що в новій збірці")
        ui["notes"] = tk.StringVar(master=self.root, value="")
        block = self.ui_block(group)
        tk.Label(block, textvariable=ui["notes"], bg=C["card"], fg=C["fg"], font=self.ui_font(10),
                 anchor="w", justify="left", wraplength=s(560)).pack(fill="x")

        group = self.ui_group(f, "Налаштування")
        self.ui_switch(self.ui_row(group, "Перевіряти автоматично",
                                   "Раз на добу, у фоні й без вікон. Нову збірку лише показує."),
                       self.auto_update).pack()
        self.ui_switch(self.ui_row(group, "Завантажувати автоматично",
                                   "Знайдену збірку встановлює сама; перезапуск — лише коли ви скажете."),
                       self.auto_update_install).pack()
        ui["last"] = tk.StringVar(master=self.root, value="")
        self.ui_row(group, "Остання перевірка", subvar=ui["last"])
        self.ui_button(self.ui_row(group, "Репозиторій", f"github.com/{UPDATE_REPO}"), "Відкрити",
                       lambda: self.update_open_page(True)).pack()
        row = self.ui_row(group, "Попередня збірка", "Копія зберігається перед кожним оновленням (три останні).")
        self.ui_button(row, "Повернути", u.restore).pack()

        group = self.ui_group(f, "Безпека")
        self.ui_note(self.ui_block(group),
                     "Файли завантажуються лише з github.com і githubusercontent.com. Перед заміною Nimbo "
                     "звіряє SHA-256 (якщо вона є в релізі), перевіряє, що файл — справжня програма Nimbo "
                     "без синтаксичних помилок і не старіша за вашу, і кладе копію поточної збірки в папку "
                     "backup. Нічого не запускається без вашого перезапуску.").pack(fill="x")
        self.update_ui_refresh()

    def update_open_page(self, repo=False):
        import webbrowser
        u = self.upd()
        url = f"https://github.com/{UPDATE_REPO}"
        if not repo and u.info and u.info.get("page"):
            url = u.info["page"]
        if u._allowed(url):
            webbrowser.open(url)

    def update_badge_sync(self):
        badge, u = self.__dict__.get("update_badge"), self.__dict__.get("_upd")
        if badge is None or u is None:
            return
        try:
            show = u.state in ("available", "downloading", "ready")
            text = {"available": "⬇ Є оновлення " + u.latest.get(), "downloading": "⬇ Завантаження…",
                    "ready": "⟳ Перезапустіть Nimbo"}.get(u.state, "")
            if show:
                badge.config(text=text)
                if not badge.winfo_ismapped():
                    badge.pack(anchor="w", pady=(0, 4))
            else:
                badge.pack_forget()
        except tk.TclError:
            pass

    def update_ui_refresh(self):
        u = self.__dict__.get("_upd")
        if u is None:
            return
        self.update_badge_sync()
        ui = self.__dict__.get("_upd_ui")
        if not ui:
            return
        C, s, st = self.C, self.ui_px, u.state
        col = self.update_state_color()
        try:
            badge = ui["badge"]
            badge.delete("all")
            n = s(68)
            badge.create_oval(s(4), s(4), n - s(4), n - s(4), fill=mix_hex(C["card"], col, 0.16),
                              outline=col, width=s(3))
            glyph = {"uptodate": "✓", "ready": "✓", "available": "⬇", "downloading": "⬇",
                     "error": "!"}.get(st, "⟳")
            badge.create_text(n / 2, n / 2, text=glyph, fill=col, font=("Segoe UI Symbol", 24, "bold"))
            bar = ui["bar"]
            bar.delete("all")
            w, h = bar.winfo_width(), bar.winfo_height()
            if w > 24:
                pad = h / 2
                bar.create_line(pad, h / 2, w - pad, h / 2, width=h, capstyle="round", fill=C["seg"])
                span = w - 2 * pad
                if u.progress < 0:                               # невідомо скільки: смужка їздить туди-сюди
                    t = (u.tick * 0.03) % 2
                    t = t if t <= 1 else 2 - t
                    x0 = pad + t * span * 0.72
                    bar.create_line(x0, h / 2, x0 + span * 0.28, h / 2, width=h, capstyle="round", fill=col)
                elif u.progress > 0:
                    bar.create_line(pad, h / 2, pad + span * min(1.0, u.progress), h / 2, width=h,
                                    capstyle="round", fill=col)
            for key in ("check", "install", "restart", "page"):
                ui[key].pack_forget()
            ui["check"].config(text="Перевіряю…" if st == "checking" else "Перевірити оновлення",
                               state="disabled" if st in ("checking", "downloading", "ready") else "normal")
            ui["check"].pack(side="left")
            manual = bool(u.info and u.info.get("manual"))
            ui["install"].config(text="Відкрити сторінку завантаження" if manual else "Встановити оновлення")
            if st == "available":
                ui["install"].pack(side="left", padx=(10, 0))
            if st == "ready":
                ui["restart"].pack(side="left", padx=(10, 0))
            if u.info and u.info.get("page") and st == "uptodate":
                ui["page"].pack(side="left", padx=(10, 0))
            ui["notes"].set(self.update_plain(u.notes) or
                            "Опис змін зʼявиться після перевірки — його береться з релізу на GitHub.")
            ui["last"].set(self.update_checked.get() or "ще не було")
        except tk.TclError:
            pass          # панель саме перебудовується


    def forest(self):
        if self._forest is None:
            make, self._forest_kinds = _forest_factory()
            self._forest = make(self)
        return self._forest

    def page_seasonal(self, parent):
        super().page_seasonal(parent)
        if sys.platform != "win32":
            return
        forest = self.forest()
        group = self.ui_group(parent, "Тварини та ельфи")
        row = self.ui_row(group, "Кого викликати",
                          "ЛКМ: тягнути й клікати. ПКМ: їжа, Shift+ПКМ: сніжка, Ctrl+ПКМ: прибрати. F8/F9: сніжка/їжа")
        self.ui_chips(row, [(k, k) for k in self._forest_kinds], forest.kind.get, forest.kind.set,
                      watch=(forest.kind,), cols=2).pack()
        for title, label, command in (
                ("Один персонаж", "Викликати", lambda: forest.spawn(forest.kind.get())),
                ("П’ять таких", "+5", lambda: forest.spawn(forest.kind.get(), 5)),
                ("Випадковий натовп", "+15", lambda: forest.crowd(15)),
                ("Прибрати всіх", "Очистити", forest.clear)):
            self.ui_button(self.ui_row(group, title), label, command).pack()
        self.ui_switch(self.ui_row(group, "Анімації персонажів"), forest.animate).pack()
        self.ui_switch(self.ui_row(group, "Ховати за вікнами", "Персонажів не видно над вмістом програм"),
                       forest.hide_behind).pack()
        night = self.ui_group(parent, "Нічна вечірка в лісі")
        self.ui_switch(self.ui_row(night, "Вечірка", "Санта регоче й підспівує, великі ельфи тверкають спиною до вас; неон, гірлянда, ліхтарі, великий салют"),
                       forest.party, command=forest.set_party).pack()
        self.ui_button(self.ui_row(night, "Салют", "Кілька залпів одразу"), "Бабах!", forest.salute).pack()


_INSTANCE_MUTEX = None


def acquire_instance():
    """Мьютекс закриває гонку двох одночасних запусків; ОС звільняє його сама."""
    global _INSTANCE_MUTEX
    if sys.platform != "win32":
        return True
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    handle = k32.CreateMutexW(None, False, "Local\\NimboSingleInstance")
    already = ctypes.get_last_error() == 183          # ERROR_ALREADY_EXISTS
    if handle:
        _INSTANCE_MUTEX = handle
    return not already


def fast_timer():
    """Таймер Windows з кроком 1 мс: інакше after() спізнюється до ~15 мс."""
    if sys.platform == "win32":
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)    # ОС скасує сама після виходу
        except Exception:
            pass


if __name__ == "__main__":
    if not other_copy_running(show="--background" not in sys.argv) and acquire_instance():
        # Не вмикаємо глобальний таймер Windows 1 мс для 30 FPS.
        app = ForestApp()
        gc.collect()
        gc.freeze()          # стартові об'єкти не перевіряються щоразу: менше мікрозаїкань
        app.root.after(5000, app.trim_mem)       # коли все намальовано — звільнити зайве
        app.root.mainloop()