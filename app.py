# -*- coding: utf-8 -*-
"""Macro Recorder Pro - interface (tkinter, janela pequena estilo TinyTask)."""
import os
import queue
import sys
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

if sys.platform == "win32":          # coordenadas reais em telas com escala > 100%
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

import core

BG, PANEL, HOVER, ACCENT = "#141416", "#26262b", "#34343b", "#e53935"
TEXT, MUTED, DISABLED = "#ececec", "#8d8d96", "#55555c"
FONT = ("Segoe UI", 8)
APP_NAME = "Macro Recorder Pro"


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def fmt_time(sec):
    m, s = divmod(max(0.0, sec), 60)
    return "%d:%04.1f" % (m, s)


def dark_titlebar(win):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        v = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), 4)
    except Exception:
        pass


def setup_style(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL, font=FONT)
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("TCheckbutton", background=BG, foreground=TEXT, focuscolor=BG)
    s.map("TCheckbutton", background=[("active", BG)])
    s.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT,
                arrowcolor=TEXT, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=20, borderwidth=0)
    s.configure("Treeview.Heading", background=HOVER, foreground=TEXT, relief="flat")
    s.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#ffffff")])
    s.configure("Vertical.TScrollbar", background=HOVER, troughcolor=BG, bordercolor=BG, arrowcolor=TEXT)


def rrect(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


class Btn(tk.Canvas):
    """Botão com cantos arredondados, ícone desenhado ou texto."""

    def __init__(self, master, w, h, command, icon=None, text=None, hint="", on_hint=None):
        super().__init__(master, width=w, height=h, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self.w, self.h, self.cmd, self.icon, self.text = w, h, command, icon, text
        self.hint, self.on_hint = hint, on_hint
        self.enabled, self.active, self.hover, self.down = True, False, False, False
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, down=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(down=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.draw()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        if "hover" in kw and self.on_hint:
            self.on_hint(self.hint if kw["hover"] else None)
        self.draw()

    def _release(self, e):
        was = self.down
        self._set(down=False)
        if was and self.enabled and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.cmd()

    def configure_state(self, enabled=None, active=None, icon=None):
        if enabled is not None:
            self.enabled = enabled
            self.config(cursor="hand2" if enabled else "arrow")
        if active is not None:
            self.active = active
        if icon is not None:
            self.icon = icon
        self.draw()

    def draw(self):
        self.delete("all")
        if self.active:
            fill = ACCENT
        elif self.enabled and self.down:
            fill = "#44444c"
        elif self.enabled and self.hover:
            fill = HOVER
        else:
            fill = PANEL
        rrect(self, 1, 1, self.w - 1, self.h - 1, 9, fill=fill)
        fg = "#ffffff" if self.active else (TEXT if self.enabled else DISABLED)
        cx, cy = self.w / 2, self.h / 2
        i = self.icon
        if i == "rec":
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, fill=ACCENT if self.enabled else DISABLED, outline="")
        elif i == "stop":
            self.create_rectangle(cx - 7, cy - 7, cx + 7, cy + 7, fill=fg, outline="")
        elif i == "play":
            self.create_polygon(cx - 6, cy - 9, cx - 6, cy + 9, cx + 9, cy, fill=fg, outline="")
        elif i == "pause":
            self.create_rectangle(cx - 7, cy - 8, cx - 2, cy + 8, fill=fg, outline="")
            self.create_rectangle(cx + 2, cy - 8, cx + 7, cy + 8, fill=fg, outline="")
        if self.text:
            self.create_text(cx, cy, text=self.text, fill=fg, font=("Segoe UI", 8))


class App:
    def __init__(self):
        self.cfg = core.load_config()
        self.macro = core.Macro()
        self.state = "idle"              # idle | recording | playing | paused
        self.recorder = None
        self.player = None
        self._own_rect = None
        self._hint = None
        self._flash = ""
        self._flash_until = 0
        self._warned_res = None
        self.editor = self.options = self.manager = None

        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.geometry("340x142")
        self.root.resizable(False, False)          # sem maximizar, tamanho fixo
        self.root.attributes("-topmost", bool(self.cfg["topmost"]))
        if sys.platform == "win32":
            try:
                self.root.iconbitmap(resource_path("icon.ico"))
            except Exception:
                pass
        setup_style(self.root)
        dark_titlebar(self.root)
        self._build()

        self.hk = core.HotkeyManager(self.cfg["hotkeys"])
        self.hk.start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh()
        self.root.after(40, self.poll)

    # ------------------------------------------------------------ interface
    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(pady=(10, 0))
        h = self.set_hint
        self.b_rec = Btn(top, 76, 40, self.toggle_record, icon="rec", hint="Gravar", on_hint=h)
        self.b_play = Btn(top, 76, 40, self.toggle_play, icon="play", hint="Reproduzir", on_hint=h)
        self.b_pause = Btn(top, 76, 40, self.toggle_pause, icon="pause", hint="Pausar / Continuar", on_hint=h)
        self.b_stop = Btn(top, 76, 40, self.stop_all, icon="stop", hint="Parar tudo (emergência)", on_hint=h)
        for b in (self.b_rec, self.b_play, self.b_pause, self.b_stop):
            b.pack(side="left", padx=3)

        mid = tk.Frame(self.root, bg=BG)
        mid.pack(pady=(6, 0))
        for text, cmd, hint in (("Salvar", self.save, "Salvar macro (Ctrl+S)"), ("Abrir", self.open_dialog, "Abrir macro (Ctrl+O)"),
                                ("Editor", self.open_editor, "Editar ações"), ("Macros", self.open_manager, "Gerenciar macros"),
                                ("Opções", self.open_options, "Repetição, velocidade e atalhos")):
            Btn(mid, 61, 24, cmd, text=text, hint=hint, on_hint=h).pack(side="left", padx=2)

        self.l_status = tk.Label(self.root, bg=BG, fg=TEXT, font=("Segoe UI", 9, "bold"), anchor="w")
        self.l_status.pack(fill="x", padx=14, pady=(8, 0))
        self.l_info = tk.Label(self.root, bg=BG, fg=MUTED, font=FONT, anchor="w")
        self.l_info.pack(fill="x", padx=14)
        self.bar = tk.Canvas(self.root, height=4, bg=PANEL, highlightthickness=0)
        self.bar.pack(fill="x", padx=14, pady=(5, 0))
        self.root.bind("<Control-s>", lambda e: self.save())
        self.root.bind("<Control-o>", lambda e: self.open_dialog())

    def set_hint(self, text):
        self._hint = text
        self.refresh()

    def set_progress(self, frac):
        self.bar.delete("all")
        w = self.bar.winfo_width()
        if frac > 0:
            self.bar.create_rectangle(0, 0, w * min(1, frac), 4, fill=ACCENT, outline="")

    def flash(self, text, secs=3):
        self._flash, self._flash_until = text, time.time() + secs
        self.refresh()

    def refresh(self):
        s = self.state
        self.b_rec.configure_state(enabled=s in ("idle", "recording"), active=(s == "recording"),
                                   icon="stop" if s == "recording" else "rec")
        self.b_play.configure_state(enabled=s in ("idle", "playing", "paused"), active=(s == "playing"),
                                    icon="play")
        self.b_pause.configure_state(enabled=s in ("playing", "paused"), active=(s == "paused"),
                                     icon="play" if s == "paused" else "pause")
        self.b_stop.configure_state(enabled=s != "idle")
        hk = self.cfg["hotkeys"]
        if s == "idle":
            n = len(self.macro.events)
            txt = self._hint or ("Pronto" if n else "Pronto · grave uma macro")
            if time.time() < self._flash_until:
                txt = self._flash
            self.l_status.config(text=txt, fg=TEXT)
            self.l_info.config(text="%s%s · %d ações · %s    [%s grava · %s toca]" % (
                self.macro.name, "*" if self.macro.dirty else "", n, fmt_time(self.macro.duration),
                hk["record"].upper(), hk["play"].upper()))
        elif s == "recording":
            n = len(self.recorder.events) if self.recorder else 0
            self.l_status.config(text="● Gravando · %d eventos" % n, fg=ACCENT)
            self.l_info.config(text="%s para parar a gravação" % hk["record"].upper())
        else:
            p = self.player
            if p:
                total = "∞" if p.infinite else str(p.repeats)
                label = "❚❚ Pausado" if s == "paused" else "▶ Reproduzindo"
                self.l_status.config(text="%s · repetição %d/%s · %d%%" % (label, max(1, p.current_rep), total, int(p.progress * 100)),
                                     fg=TEXT)
                self.l_info.config(text="%s · %d ações · %s    [%s pausa · %s para]" % (
                    self.macro.name, len(self.macro.events), fmt_time(time.perf_counter() - p.started_at),
                    hk["pause"].upper(), hk["stop"].upper()))
                self.set_progress(p.progress)
        if s != "playing" and s != "paused":
            self.set_progress(0)

    # ------------------------------------------------------------ laço
    def poll(self):
        try:
            while True:
                self.do_action(self.hk.q.get_nowait())
        except queue.Empty:
            pass
        try:
            if self.root.state() == "normal":
                x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
                self._own_rect = (x - 8, y - 40, x + self.root.winfo_width() + 8, y + self.root.winfo_height() + 8)
            else:
                self._own_rect = None
        except tk.TclError:
            return
        if self.state in ("playing", "paused") and self.player and self.player.finished:
            self.on_play_done()
        if self.state != "idle" or self._flash_until:
            self.refresh()
        self.root.after(60, self.poll)

    def do_action(self, action):
        if action == "record":
            self.toggle_record()
        elif action == "play":
            self.toggle_play()
        elif action == "pause":
            self.toggle_pause()
        elif action == "stop":
            self.stop_all()

    # ------------------------------------------------------------ gravar
    def toggle_record(self):
        if self.state == "idle":
            self.start_record()
        elif self.state == "recording":
            self.stop_record()

    def start_record(self):
        if self.macro.events and self.macro.dirty:
            if not messagebox.askyesno(APP_NAME, "A macro atual não foi salva.\nSubstituir por uma nova gravação?"):
                return
        self.recorder = core.Recorder(hotkeys=self.cfg["hotkeys"].values(), precision=self.cfg["precision"],
                                      relative=self.cfg["coords"] == "relative", ignore_rect=lambda: self._own_rect)
        self.recorder.start()
        self.state = "recording"
        self.refresh()
        if self.cfg["minimize_on_record"]:
            self.root.iconify()

    def stop_record(self):
        events = self.recorder.stop()
        self.recorder = None
        self.state = "idle"
        self.root.deiconify()
        self.root.lift()
        if not events:
            self.flash("Nenhuma ação foi gravada")
            return
        base = events[0]["t"]
        for e in events:                      # a macro começa no primeiro evento
            e["t"] = round(e["t"] - base, 4)
        self.macro = core.Macro("Gravação " + time.strftime("%H-%M-%S"), events,
                                {"screen": [self.root.winfo_screenwidth(), self.root.winfo_screenheight()],
                                 "coords": self.cfg["coords"]})
        self.macro.dirty = True
        self.flash("Gravado: %d ações" % len(events))
        self.refresh()

    # ------------------------------------------------------------ reproduzir
    def toggle_play(self):
        if self.state == "idle":
            self.start_play()
        elif self.state in ("playing", "paused"):
            self.stop_all()

    def start_play(self):
        if not self.macro.events:
            self.flash("Nada para reproduzir")
            return
        scr = self.macro.meta.get("screen")
        now = [self.root.winfo_screenwidth(), self.root.winfo_screenheight()]
        if scr and list(scr) != now and self._warned_res != self.macro.path:
            if not messagebox.askokcancel(APP_NAME, "Esta macro foi gravada em %dx%d, mas a tela atual é %dx%d.\n"
                                          "As coordenadas dos cliques podem não bater. Reproduzir mesmo assim?" % (scr[0], scr[1], now[0], now[1])):
                return
            self._warned_res = self.macro.path
        c = self.cfg
        self.player = core.Player(self.macro, repeats=int(core.parse_float(c["repeats"], 1, 1)), infinite=c["infinite"],
                                  interval=core.parse_float(c["interval"], 0, 0), speed=core.parse_float(c["speed"], 1, 0.01),
                                  relative=c["coords"] == "relative")
        self.player.start()
        self.state = "playing"
        self.refresh()

    def toggle_pause(self):
        if self.state == "playing":
            self.player.pause()
            self.state = "paused"
        elif self.state == "paused":
            self.player.resume()
            self.state = "playing"
        self.refresh()

    def stop_all(self):
        if self.state == "recording":
            self.stop_record()
        elif self.state in ("playing", "paused") and self.player:
            self.player.stop()      # solta teclas/botões na própria thread; on_play_done finaliza

    def on_play_done(self):
        p = self.player
        self.state = "idle"
        self.player = None
        if p.error:
            self.flash("Erro na reprodução: %s" % p.error, 6)
        else:
            self.flash("Concluído · %d repetições · %s" % (p.reps_done, fmt_time(p.elapsed)), 5)
        self.refresh()

    # ------------------------------------------------------------ arquivos
    def macros_dir(self):
        return self.cfg["macros_dir"]

    def save(self):
        if not self.macro.events:
            self.flash("Nada para salvar")
            return False
        if self.macro.path:
            return self._save_to(self.macro.path)
        return self.save_as()

    def save_as(self):
        p = filedialog.asksaveasfilename(parent=self.root, initialdir=self.macros_dir(), initialfile=self.macro.name,
                                         defaultextension=".macro", filetypes=[("Macro", "*.macro"), ("JSON", "*.json")])
        return self._save_to(p) if p else False

    def _save_to(self, path):
        try:
            self.macro.save(path)
        except OSError as e:
            messagebox.showerror(APP_NAME, "Não foi possível salvar:\n%s" % e)
            return False
        self.flash("Salvo: " + os.path.basename(path))
        self.refresh()
        return True

    def open_dialog(self):
        p = filedialog.askopenfilename(parent=self.root, initialdir=self.macros_dir(),
                                       filetypes=[("Macros", "*.macro *.json"), ("Todos", "*.*")])
        if p:
            self.open_path(p)

    def open_path(self, path):
        if self.state != "idle":
            self.flash("Pare a gravação/reprodução antes")
            return
        try:
            m = core.Macro.load(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, "Não foi possível abrir a macro:\n%s" % e)
            return
        self.macro = m
        self._warned_res = None
        self.flash("Aberta: " + m.name)
        self.macro_changed(False)

    def new_macro(self):
        if self.state != "idle":
            return
        if self.macro.events and self.macro.dirty and not messagebox.askyesno(APP_NAME, "Descartar a macro atual não salva?"):
            return
        self.macro = core.Macro()
        self.macro_changed(False)

    def macro_changed(self, dirty=True):
        if dirty:
            self.macro.dirty = True
        self.refresh()
        if self.editor and self.editor.win.winfo_exists():
            self.editor.fill()

    # ------------------------------------------------------------ janelas
    def open_editor(self):
        if self.editor and self.editor.win.winfo_exists():
            self.editor.win.lift()
            self.editor.fill()
        else:
            self.editor = Editor(self)

    def open_options(self):
        if self.options and self.options.win.winfo_exists():
            self.options.win.lift()
        else:
            self.options = Options(self)

    def open_manager(self):
        if self.manager and self.manager.win.winfo_exists():
            self.manager.win.lift()
            self.manager.fill()
        else:
            self.manager = Manager(self)

    def toplevel(self, title, size):
        w = tk.Toplevel(self.root)
        w.title(title)
        w.configure(bg=BG)
        w.geometry(size)
        w.attributes("-topmost", bool(self.cfg["topmost"]))
        w.transient(self.root)
        dark_titlebar(w)
        return w

    # ------------------------------------------------------------ encerrar
    def on_close(self):
        if self.state == "recording" and self.recorder:
            self.recorder.stop()
            self.recorder = None
        if self.player:
            self.player.stop()
            self.player.join(1.0)
        self.state = "idle"
        if self.macro.events and self.macro.dirty:
            self.root.deiconify()
            ans = messagebox.askyesnocancel(APP_NAME, "Salvar a macro antes de sair?")
            if ans is None:
                return
            if ans and not self.save():
                return
        self.hk.stop()
        core.save_config(self.cfg)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ===================================================================== editor
class Editor:
    def __init__(self, app):
        self.app = app
        self.win = app.toplevel("Editor de ações", "560x380")
        self.show_moves = tk.BooleanVar(value=False)
        self.show_moves.trace_add("write", lambda *a: self.fill())
        bar = tk.Frame(self.win, bg=BG)
        bar.pack(fill="x", padx=8, pady=6)
        for text, cmd in (("Excluir", self.delete), ("Duplicar", self.duplicate), ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1)),
                          ("Tempo…", self.edit_time), ("Coordenadas…", self.edit_xy)):
            Btn(bar, 82 if len(text) > 2 else 34, 24, cmd, text=text).pack(side="left", padx=2)
        ttk.Checkbutton(bar, text="mostrar movimentos", variable=self.show_moves).pack(side="right")
        cols = ("n", "tipo", "detalhe", "x", "y", "t")
        self.tree = ttk.Treeview(self.win, columns=cols, show="headings", selectmode="extended")
        for c, t, w in (("n", "#", 56), ("tipo", "Tipo", 100), ("detalhe", "Tecla / Botão", 120), ("x", "X", 60), ("y", "Y", 60), ("t", "Tempo (s)", 90)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(self.win, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(0, 6), pady=(0, 8))
        self.tree.pack(fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        self.win.bind("<Delete>", lambda e: self.delete())
        self.fill()

    @staticmethod
    def describe(e):
        t = e["type"]
        if t in ("key_down", "key_up"):
            return ("Tecla ↓" if t == "key_down" else "Tecla ↑"), core.key_label(e)
        if t == "move":
            return "Mover", ""
        if t in ("down", "up"):
            return ("Botão ↓" if t == "down" else "Botão ↑"), e["btn"]
        if t == "scroll":
            return "Scroll", "%+d, %+d" % (e.get("dx", 0), e.get("dy", 0))
        return t, ""

    def fill(self):
        sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for i, e in enumerate(self.app.macro.events):
            if e["type"] == "move" and not self.show_moves.get():
                continue
            tipo, det = self.describe(e)
            self.tree.insert("", "end", iid=str(i), values=(i + 1, tipo, det, e.get("x", ""), e.get("y", ""), "%.3f" % e["t"]))
        keep = [s for s in sel if self.tree.exists(s)]
        if keep:
            self.tree.selection_set(keep)

    def _sel(self):
        return sorted(int(i) for i in self.tree.selection())

    def _busy(self):
        if self.app.state != "idle":
            self.app.flash("Pare a gravação/reprodução para editar")
            return True
        return False

    def delete(self):
        sel = self._sel()
        if not sel or self._busy():
            return
        for i in reversed(sel):
            del self.app.macro.events[i]
        self.app.macro_changed()

    def duplicate(self):
        sel = self._sel()
        if not sel or self._busy():
            return
        ev = self.app.macro.events
        for i in reversed(sel):
            ev.insert(i + 1, dict(ev[i]))
        self.app.macro_changed()

    def move(self, d):
        sel = self._sel()
        if len(sel) != 1 or self._busy():
            return
        order = [int(i) for i in self.tree.get_children()]
        pos = order.index(sel[0])
        if not 0 <= pos + d < len(order):
            return
        a, b = sel[0], order[pos + d]
        ev = self.app.macro.events
        ev[a], ev[b] = ev[b], ev[a]
        ev[a]["t"], ev[b]["t"] = ev[b]["t"], ev[a]["t"]      # troca também o instante: a ordem muda, o ritmo não
        self.app.macro_changed()
        self.tree.selection_set(str(b))
        self.tree.see(str(b))

    def edit_time(self):
        sel = self._sel()
        if not sel or self._busy():
            return
        cur = self.app.macro.events[sel[0]]["t"]
        v = simpledialog.askfloat("Tempo da ação", "Tempo (segundos desde o início):", initialvalue=cur, minvalue=0, parent=self.win)
        if v is None:
            return
        self.app.macro.events[sel[0]]["t"] = round(v, 4)
        self.app.macro.sort()
        self.app.macro_changed()

    def edit_xy(self):
        sel = self._sel()
        if not sel or self._busy():
            return
        e = self.app.macro.events[sel[0]]
        if "x" not in e:
            self.app.flash("Essa ação não tem coordenadas")
            return
        s = simpledialog.askstring("Coordenadas", "X, Y:", initialvalue="%d, %d" % (e["x"], e["y"]), parent=self.win)
        if not s:
            return
        try:
            x, y = [int(p) for p in s.replace(";", ",").split(",")]
        except ValueError:
            messagebox.showerror(APP_NAME, "Use o formato: 640, 360", parent=self.win)
            return
        for i in sel:
            ev = self.app.macro.events[i]
            if "x" in ev:
                ev["x"], ev["y"] = x, y
                ev.pop("rx", None)
                ev.pop("ry", None)
        self.app.macro_changed()


# ===================================================================== opções
class Options:
    KEYS = ["f%d" % i for i in range(1, 13)]
    PREC = {"Máxima": "max", "Normal": "normal", "Econômica": "eco"}
    COORD = {"Absolutas (tela)": "absolute", "Relativas à janela ativa": "relative"}

    def __init__(self, app):
        self.app, c = app, app.cfg
        self.win = app.toplevel("Opções", "330x420")
        self.win.resizable(False, False)
        f = tk.Frame(self.win, bg=BG)
        f.pack(fill="both", expand=True, padx=14, pady=10)
        f.columnconfigure(1, weight=1)
        self.v = {}
        r = 0

        def combo(label, key, values, width=14, readonly=False, mapping=None):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3)
            inv = {v: k for k, v in mapping.items()} if mapping else None
            var = tk.StringVar(value=inv[c[key]] if inv else str(c[key]))
            cb = ttk.Combobox(f, textvariable=var, values=values, width=width, state="readonly" if readonly else "normal")
            cb.grid(row=r, column=1, sticky="w", pady=3)
            self.v[key] = (var, mapping)
            var.trace_add("write", lambda *a: self.apply())
            r += 1

        def check(label, key):
            nonlocal r
            var = tk.BooleanVar(value=bool(c[key]))
            ttk.Checkbutton(f, text=label, variable=var).grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
            self.v[key] = (var, None)
            var.trace_add("write", lambda *a: self.apply())
            r += 1

        combo("Repetições", "repeats", ["1", "5", "10", "50", "100"])
        check("Repetição infinita", "infinite")
        combo("Intervalo entre repetições (s)", "interval", ["0", "0.5", "1", "2", "5"])
        combo("Velocidade", "speed", ["0.25", "0.5", "1", "1.5", "2", "3", "5", "10"])
        combo("Coordenadas", "coords", list(self.COORD), 22, True, self.COORD)
        combo("Precisão do movimento", "precision", list(self.PREC), 14, True, self.PREC)
        check("Minimizar a janela ao gravar", "minimize_on_record")
        check("Manter sempre no topo", "topmost")
        ttk.Label(f, text="Atalhos globais", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 2))
        r += 1
        self.hkv = {}
        for key, label in (("record", "Gravar / parar gravação"), ("play", "Reproduzir / parar"), ("pause", "Pausar / continuar"), ("stop", "Parar tudo (emergência)")):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=c["hotkeys"][key].upper())
            ttk.Combobox(f, textvariable=var, values=[k.upper() for k in self.KEYS], width=6, state="readonly").grid(row=r, column=1, sticky="w")
            var.trace_add("write", lambda *a: self.apply())
            self.hkv[key] = var
            r += 1
        self.msg = tk.Label(f, bg=BG, fg=ACCENT, font=FONT, anchor="w")
        self.msg.grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        ttk.Label(f, text="Pasta das macros").grid(row=r, column=0, sticky="w", pady=(8, 0))
        Btn(f, 90, 24, self.pick_dir, text="Escolher…").grid(row=r, column=1, sticky="w", pady=(8, 0))
        self.win.protocol("WM_DELETE_WINDOW", self.close)

    def apply(self):
        c = self.app.cfg
        for key, (var, mapping) in self.v.items():
            val = var.get()
            c[key] = mapping[val] if mapping and val in mapping else val
        hk = {k: v.get().lower() for k, v in self.hkv.items()}
        if len(set(hk.values())) < 4:
            self.msg.config(text="Cada atalho precisa de uma tecla diferente.")
        else:
            self.msg.config(text="")
            c["hotkeys"] = hk
            self.app.hk.set_mapping(hk)
        self.app.root.attributes("-topmost", bool(c["topmost"]))
        self.app.refresh()

    def pick_dir(self):
        d = filedialog.askdirectory(parent=self.win, initialdir=self.app.cfg["macros_dir"])
        if d:
            self.app.cfg["macros_dir"] = d
            self.app.flash("Pasta: " + d)

    def close(self):
        self.apply()
        core.save_config(self.app.cfg)
        self.win.destroy()


# ===================================================================== gerenciador
class Manager:
    def __init__(self, app):
        self.app = app
        self.win = app.toplevel("Minhas macros", "470x330")
        bar = tk.Frame(self.win, bg=BG)
        bar.pack(fill="x", padx=8, pady=6)
        for text, cmd in (("Abrir", self.open), ("Nova", self.new), ("Renomear", self.rename), ("Excluir", self.delete), ("Pasta…", self.pick)):
            Btn(bar, 70, 24, cmd, text=text).pack(side="left", padx=2)
        self.tree = ttk.Treeview(self.win, columns=("nome", "dur", "acoes"), show="headings", selectmode="browse")
        for c, t, w in (("nome", "Nome", 230), ("dur", "Duração", 90), ("acoes", "Ações", 90)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w)
        self.tree.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.tree.bind("<Double-1>", lambda e: self.open())
        self.l = tk.Label(self.win, bg=BG, fg=MUTED, font=FONT, anchor="w")
        self.l.pack(fill="x", padx=8, pady=(0, 6))
        self.fill()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        d = self.app.macros_dir()
        self.l.config(text=d)
        try:
            names = sorted(f for f in os.listdir(d) if f.lower().endswith(core.MACRO_EXTS))
        except OSError:
            names = []
        for f in names:
            dur, n = "?", "?"
            try:
                import json
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    head = fh.read(600)
                m = json.loads(head[head.index('"meta"') + 7:head.index("}", head.index('"meta"')) + 1])
                dur, n = fmt_time(m.get("duration", 0)), m.get("count", "?")
            except Exception:
                pass
            self.tree.insert("", "end", iid=f, values=(os.path.splitext(f)[0], dur, n))

    def _path(self):
        s = self.tree.selection()
        return os.path.join(self.app.macros_dir(), s[0]) if s else None

    def open(self):
        p = self._path()
        if p:
            self.app.open_path(p)

    def new(self):
        name = simpledialog.askstring("Nova macro", "Nome da macro:", parent=self.win)
        if not name:
            return
        path = os.path.join(self.app.macros_dir(), name.strip() + ".macro")
        if os.path.exists(path):
            messagebox.showerror(APP_NAME, "Já existe uma macro com esse nome.", parent=self.win)
            return
        if self.app.state != "idle":
            return
        m = core.Macro(name.strip())
        try:
            m.save(path)
        except OSError as e:
            messagebox.showerror(APP_NAME, str(e), parent=self.win)
            return
        self.app.macro = m
        self.app.macro_changed(False)
        self.fill()

    def rename(self):
        p = self._path()
        if not p:
            return
        old = os.path.splitext(os.path.basename(p))[0]
        name = simpledialog.askstring("Renomear", "Novo nome:", initialvalue=old, parent=self.win)
        if not name or name.strip() == old:
            return
        new = os.path.join(os.path.dirname(p), name.strip() + os.path.splitext(p)[1])
        if os.path.exists(new):
            messagebox.showerror(APP_NAME, "Já existe uma macro com esse nome.", parent=self.win)
            return
        try:
            os.rename(p, new)
        except OSError as e:
            messagebox.showerror(APP_NAME, str(e), parent=self.win)
            return
        if self.app.macro.path == p:
            self.app.macro.path, self.app.macro.name = new, name.strip()
            self.app.refresh()
        self.fill()

    def delete(self):
        p = self._path()
        if p and messagebox.askyesno(APP_NAME, "Excluir '%s'?" % os.path.basename(p), parent=self.win):
            try:
                os.remove(p)
            except OSError as e:
                messagebox.showerror(APP_NAME, str(e), parent=self.win)
            if self.app.macro.path == p:
                self.app.macro.path = None
                self.app.macro.dirty = True
            self.fill()

    def pick(self):
        d = filedialog.askdirectory(parent=self.win, initialdir=self.app.macros_dir())
        if d:
            self.app.cfg["macros_dir"] = d
            core.save_config(self.app.cfg)
            self.fill()


if __name__ == "__main__":
    App().run()
