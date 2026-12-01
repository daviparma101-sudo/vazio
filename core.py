# -*- coding: utf-8 -*-
"""Macro Recorder Pro - núcleo (sem interface): gravação, reprodução, arquivos e atalhos."""
import json
import os
import sys
import time
import threading
import queue

from pynput import keyboard, mouse
from pynput.keyboard import Key, KeyCode
from pynput.mouse import Button

FORMAT_VERSION = 1
MACRO_EXTS = (".macro", ".json")
BUTTONS = {"left": Button.left, "right": Button.right, "middle": Button.middle}


# ----------------------------------------------------------------- caminhos
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def data_dir():
    """Pasta de dados ao lado do .exe (versão portátil); se não der para escrever, usa o APPDATA."""
    candidates = [os.path.join(app_dir(), "MacroRecorderPro_dados"),
                  os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "MacroRecorderPro")]
    for base in candidates:
        try:
            os.makedirs(os.path.join(base, "Macros"), exist_ok=True)
            probe = os.path.join(base, ".w")
            with open(probe, "w") as f:
                f.write("1")
            os.remove(probe)
            return base
        except OSError:
            continue
    return os.path.expanduser("~")


DEFAULT_CONFIG = {
    "repeats": "1", "infinite": False, "interval": "0", "speed": "1",
    "coords": "absolute",          # absolute | relative (janela ativa)
    "precision": "normal",         # max | normal | eco
    "minimize_on_record": True, "topmost": True,
    "macros_dir": "",
    "hotkeys": {"record": "f9", "play": "f10", "pause": "f11", "stop": "f12"},
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(os.path.join(data_dir(), "config.json"), encoding="utf-8") as f:
            saved = json.load(f)
        hk = saved.pop("hotkeys", {})
        cfg.update(saved)
        cfg["hotkeys"].update(hk)
    except (OSError, ValueError):
        pass
    if not cfg["macros_dir"] or not os.path.isdir(cfg["macros_dir"]):
        cfg["macros_dir"] = os.path.join(data_dir(), "Macros")
        os.makedirs(cfg["macros_dir"], exist_ok=True)
    return cfg


def save_config(cfg):
    try:
        with open(os.path.join(data_dir(), "config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def parse_float(text, default, minimum=None):
    try:
        v = float(str(text).lower().replace("x", "").replace("s", "").replace(",", ".").strip())
    except ValueError:
        return default
    if minimum is not None and v < minimum:
        return minimum
    return v


# ----------------------------------------------------------------- teclas
def key_to_dict(key):
    if isinstance(key, Key):
        return {"key": key.name}
    d = {}
    vk = getattr(key, "vk", None)
    ch = getattr(key, "char", None)
    if vk is not None:
        d["vk"] = vk
    if ch and ch.isprintable():
        d["char"] = ch
    return d


def dict_to_key(d):
    if "key" in d:
        return getattr(Key, d["key"], None)
    if "vk" in d:
        return KeyCode.from_vk(d["vk"])
    if "char" in d:
        return KeyCode.from_char(d["char"])
    return None


def key_ident(d):
    return d.get("key") or d.get("vk") or d.get("char")


def key_label(d):
    if "key" in d:
        return d["key"]
    if "char" in d:
        return d["char"]
    if "vk" in d:
        vk = d["vk"]
        if 0x30 <= vk <= 0x5A:
            return chr(vk)
        return "VK %d" % vk
    return "?"


def get_foreground_rect():
    """Retângulo da janela ativa (somente Windows)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        import ctypes.wintypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        if not h:
            return None
        r = ctypes.wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom
    except Exception:
        return None


# ----------------------------------------------------------------- macro
class Macro:
    def __init__(self, name="Nova macro", events=None, meta=None, path=None):
        self.name = name
        self.events = events or []
        self.meta = meta or {}
        self.path = path
        self.dirty = False

    @property
    def duration(self):
        return self.events[-1]["t"] if self.events else 0.0

    def sort(self):
        self.events.sort(key=lambda e: e["t"])  # estável

    def save(self, path):
        data = {"format": "MacroRecorderPro", "version": FORMAT_VERSION, "name": self.name,
                "meta": dict(self.meta, duration=round(self.duration, 3), count=len(self.events)),
                "events": self.events}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        os.replace(tmp, path)
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.dirty = False

    @staticmethod
    def load(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "events" not in data:
            raise ValueError("Arquivo não é uma macro válida.")
        m = Macro(os.path.splitext(os.path.basename(path))[0], data["events"], data.get("meta", {}), path)
        m.sort()
        return m


# ----------------------------------------------------------------- gravação
class Recorder:
    PRESETS = {"max": (0.0, 0), "normal": (0.008, 2), "eco": (0.02, 6)}

    def __init__(self, hotkeys=(), precision="normal", relative=False, ignore_rect=None):
        self.events = []
        self._hk = set(hotkeys)
        self._min_dt, self._min_dist = self.PRESETS.get(precision, self.PRESETS["normal"])
        self.relative = relative
        self._ignore_rect = ignore_rect
        self._held = {}        # ident -> dict
        self._btns = {}        # nome -> (x,y)
        self._last_move = (0.0, None, None)
        self._kl = self._ml = None
        self._t0 = 0.0

    def _now(self):
        return round(time.perf_counter() - self._t0, 4)

    def start(self):
        self._t0 = time.perf_counter()
        self._kl = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._ml = mouse.Listener(on_move=self._on_move, on_click=self._on_click, on_scroll=self._on_scroll)
        self._kl.start()
        self._ml.start()

    def stop(self):
        for l in (self._kl, self._ml):
            if l:
                l.stop()
        for l in (self._kl, self._ml):
            if l:
                l.join(timeout=1.0)
        t = self._now()
        # fecha o que ficou pressionado, para a macro não deixar nada preso
        for d in list(self._held.values()):
            self.events.append(dict(d, t=t, type="key_up"))
        for name, (x, y) in list(self._btns.items()):
            self.events.append({"t": t, "type": "up", "x": x, "y": y, "btn": name})
        self._held.clear()
        self._btns.clear()
        evs = list(self.events)
        evs.sort(key=lambda e: e["t"])
        return evs

    # teclado
    def _is_hotkey(self, key):
        return isinstance(key, Key) and key.name in self._hk

    def _on_press(self, key):
        if self._is_hotkey(key):
            return
        d = key_to_dict(key)
        if not d:
            return
        self._held[key_ident(d)] = d
        self.events.append(dict(d, t=self._now(), type="key_down"))

    def _on_release(self, key):
        if self._is_hotkey(key):
            return
        d = key_to_dict(key)
        if not d:
            return
        self._held.pop(key_ident(d), None)
        self.events.append(dict(d, t=self._now(), type="key_up"))

    # mouse
    def _skip(self, x, y):
        if self._ignore_rect:
            r = self._ignore_rect()
            if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                return True
        return False

    def _mev(self, typ, x, y, **kw):
        ev = {"t": self._now(), "type": typ, "x": int(x), "y": int(y)}
        if self.relative:
            r = get_foreground_rect()
            if r:
                ev["rx"], ev["ry"] = int(x - r[0]), int(y - r[1])
        ev.update(kw)
        self.events.append(ev)

    def _on_move(self, x, y):
        if self._skip(x, y):
            return
        now = time.perf_counter()
        lt, lx, ly = self._last_move
        if lx is not None and self._min_dt:
            if now - lt < self._min_dt:
                return
            if abs(x - lx) + abs(y - ly) < self._min_dist:
                return
        self._last_move = (now, x, y)
        self._mev("move", x, y)

    def _on_click(self, x, y, button, pressed):
        if self._skip(x, y):
            return
        name = button.name if button.name in BUTTONS else None
        if not name:
            return
        if pressed:
            self._btns[name] = (int(x), int(y))
        else:
            self._btns.pop(name, None)
        self._mev("down" if pressed else "up", x, y, btn=name)

    def _on_scroll(self, x, y, dx, dy):
        if self._skip(x, y):
            return
        self._mev("scroll", x, y, dx=int(dx), dy=int(dy))


# ----------------------------------------------------------------- reprodução
class Player(threading.Thread):
    def __init__(self, macro, repeats=1, infinite=False, interval=0.0, speed=1.0, relative=False):
        super().__init__(daemon=True)
        self.events = list(macro.events)
        self.duration = macro.duration
        self.repeats = max(1, int(repeats))
        self.infinite = infinite
        self.interval = max(0.0, interval)
        self.speed = max(0.01, speed)
        self.relative = relative
        self.current_rep = 0
        self.reps_done = 0
        self.index = 0
        self.progress = 0.0
        self.finished = False
        self.error = None
        self.started_at = 0.0
        self.elapsed = 0.0
        self._halt = threading.Event()
        self._paused = threading.Event()
        self._base = 0.0
        self._kb = keyboard.Controller()
        self._ms = mouse.Controller()
        self._held_keys = {}
        self._held_btns = {}

    # controle externo
    def pause(self):
        self._paused.set()

    def resume(self):
        self._paused.clear()

    def stop(self):
        self._halt.set()
        self._paused.clear()

    @property
    def paused(self):
        return self._paused.is_set()

    # laço principal
    def run(self):
        self.started_at = time.perf_counter()
        self._timer(True)
        try:
            n = 0
            while True:
                n += 1
                self.current_rep = n
                if not self._play_once():
                    break
                self.reps_done = n
                if not self.infinite and n >= self.repeats:
                    break
                self._base = time.perf_counter()
                if self.interval and not self._wait_until(self.interval):
                    break
        except Exception as e:  # nunca deixa a thread morrer sem liberar as teclas
            self.error = e
        finally:
            self._release_all()
            self.elapsed = time.perf_counter() - self.started_at
            self._timer(False)
            self.finished = True

    @staticmethod
    def _timer(on):
        if sys.platform == "win32":
            try:
                import ctypes
                (ctypes.windll.winmm.timeBeginPeriod if on else ctypes.windll.winmm.timeEndPeriod)(1)
            except Exception:
                pass

    def _play_once(self):
        self._base = time.perf_counter()
        total = max(self.duration, 1e-9)
        self.index = 0
        for i, ev in enumerate(self.events):
            if not self._wait_until(ev["t"] / self.speed):
                return False
            self._exec(ev)
            self.index = i + 1
            frac = ev["t"] / total
            self.progress = (((self.current_rep - 1) + frac) / self.repeats) if not self.infinite else frac
        if not self.events:
            self.progress = 1.0
        return True

    def _wait_until(self, offset):
        """Espera (interrompível e pausável) até base+offset. False se foi parado."""
        while True:
            if self._halt.is_set():
                return False
            if self._paused.is_set():
                t_p = time.perf_counter()
                held_k, held_b = dict(self._held_keys), dict(self._held_btns)
                self._release_all()                    # nada fica preso enquanto pausado
                while self._paused.is_set() and not self._halt.is_set():
                    self._halt.wait(0.02)
                if self._halt.is_set():
                    return False
                self._base += time.perf_counter() - t_p  # o tempo restante é preservado
                self._restore(held_k, held_b)
                continue
            rem = self._base + offset - time.perf_counter()
            if rem <= 0:
                return True
            if rem > 0.004:
                self._halt.wait(min(rem - 0.002, 0.02))

    # execução de eventos
    def _pos(self, ev):
        if self.relative and "rx" in ev:
            r = get_foreground_rect()
            if r:
                return r[0] + ev["rx"], r[1] + ev["ry"]
        return ev["x"], ev["y"]

    def _exec(self, ev):
        try:
            t = ev["type"]
            if t == "key_down":
                k = dict_to_key(ev)
                if k is not None:
                    self._kb.press(k)
                    self._held_keys[key_ident(ev)] = k
            elif t == "key_up":
                k = dict_to_key(ev)
                if k is not None:
                    self._kb.release(k)
                self._held_keys.pop(key_ident(ev), None)
            elif t == "move":
                self._ms.position = self._pos(ev)
            elif t == "down":
                self._ms.position = self._pos(ev)
                self._ms.press(BUTTONS[ev["btn"]])
                self._held_btns[ev["btn"]] = True
            elif t == "up":
                self._ms.position = self._pos(ev)
                self._ms.release(BUTTONS[ev["btn"]])
                self._held_btns.pop(ev["btn"], None)
            elif t == "scroll":
                self._ms.position = self._pos(ev)
                self._ms.scroll(ev.get("dx", 0), ev.get("dy", 0))
        except Exception:
            pass

    def _restore(self, keys, btns):
        for ident, k in keys.items():
            try:
                self._kb.press(k)
                self._held_keys[ident] = k
            except Exception:
                pass
        for b in btns:
            try:
                self._ms.press(BUTTONS[b])
                self._held_btns[b] = True
            except Exception:
                pass

    def _release_all(self):
        for k in list(self._held_keys.values()):
            try:
                self._kb.release(k)
            except Exception:
                pass
        for b in list(self._held_btns):
            try:
                self._ms.release(BUTTONS[b])
            except Exception:
                pass
        self._held_keys.clear()
        self._held_btns.clear()


# ----------------------------------------------------------------- atalhos globais
class HotkeyManager:
    """Escuta teclas globais e coloca a ação numa fila (a interface consome)."""

    def __init__(self, mapping):
        self.q = queue.Queue()
        self.mapping = dict(mapping)   # ação -> nome da tecla ("f9")
        self._down = set()
        self._last = {}
        self._l = None

    def set_mapping(self, mapping):
        self.mapping = dict(mapping)

    def start(self):
        self._l = keyboard.Listener(on_press=self._press, on_release=self._release)
        self._l.start()

    def stop(self):
        if self._l:
            self._l.stop()

    def _press(self, key):
        if not isinstance(key, Key):
            return
        if key.name in self._down:
            return
        self._down.add(key.name)
        now = time.perf_counter()
        for action, name in self.mapping.items():
            if name == key.name and now - self._last.get(action, -1) > 0.25:  # debounce
                self._last[action] = now
                self.q.put(action)

    def _release(self, key):
        if isinstance(key, Key):
            self._down.discard(key.name)
