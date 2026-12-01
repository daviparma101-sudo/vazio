# -*- coding: utf-8 -*-
import os, sys, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pynput import keyboard, mouse
import core, app as appmod

tmp = tempfile.mkdtemp()
core.data_dir = lambda: tmp
os.makedirs(os.path.join(tmp, "Macros"), exist_ok=True)
a = appmod.App()
kb, ms = keyboard.Controller(), mouse.Controller()
ok = []
def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        a.root.update(); time.sleep(0.01)
def check(n, c, i=""): ok.append(c); print(("PASS " if c else "FAIL ") + n + ("  -> " + i if i else ""))

a.root.update(); pump(0.3)
check("janela fixa (não maximiza)", a.root.resizable() == (False, False) or a.root.resizable() == (0, 0), "geom=" + a.root.geometry())

a.cfg["minimize_on_record"] = False
a.toggle_record(); pump(0.4)
check("estado gravando", a.state == "recording")
ms.position = (600, 500); pump(0.05); ms.click(mouse.Button.left); kb.press('k'); kb.release('k'); pump(0.2)
a.hk.q.put("record"); pump(0.3)             # para pelo atalho global (fila)
check("gravou e parou via atalho", a.state == "idle" and len(a.macro.events) >= 4, "%d ações" % len(a.macro.events))

a.open_editor(); pump(0.2)
n0 = len(a.macro.events)
check("editor lista ações", len(a.editor.tree.get_children()) > 0)
first = a.editor.tree.get_children()[0]; a.editor.tree.selection_set(first); a.editor.duplicate(); pump(0.1)
check("editor duplicar", len(a.macro.events) == n0 + 1)
a.editor.tree.selection_set(a.editor.tree.get_children()[0]); a.editor.delete(); pump(0.1)
check("editor excluir", len(a.macro.events) == n0)

path = os.path.join(tmp, "Macros", "ui.macro"); a._save_to(path); a.macro = core.Macro(); a.open_path(path); pump(0.1)
check("salvar/abrir pela interface", len(a.macro.events) == n0 and a.macro.name == "ui")
a.open_manager(); pump(0.3)
check("gerenciador lista macro", "ui.macro" in a.manager.tree.get_children())
a.open_options(); pump(0.2); a.options.v["speed"][0].set("2"); a.options.v["infinite"][0].set(True); pump(0.1)
check("opções aplicam na config", a.cfg["speed"] == "2" and a.cfg["infinite"] is True)

a.warned = True; a._warned_res = a.macro.path
a.toggle_play(); pump(0.5)
check("reproduzindo (infinito)", a.state == "playing")
a.toggle_pause(); pump(0.3); check("pausado", a.state == "paused")
a.toggle_pause(); pump(0.3); check("continuou", a.state == "playing")
a.hk.q.put("stop"); pump(0.6)
check("parada de emergência via atalho", a.state == "idle" and a.player is None)

try:
    from PIL import ImageGrab
    [w.destroy() for w in (a.options.win, a.manager.win, a.editor.win)]; a.root.geometry("+40+40"); pump(0.5)
    img = ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop((0, 0, 420, 220)); img.save("/home/claude/screenshot_main.png")
except Exception as e:
    print("sem screenshot:", e)
a.on_close() if False else None
a.hk.stop(); a.root.destroy()
print("%d/%d" % (sum(ok), len(ok))); sys.exit(0 if all(ok) else 1)
