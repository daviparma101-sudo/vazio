# -*- coding: utf-8 -*-
"""Testes do núcleo. Rodam em Linux com X virtual (xvfb-run) usando um observador independente."""
import os, sys, time, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pynput import keyboard, mouse
from pynput.keyboard import Key
from pynput.mouse import Button
import core

kb, ms = keyboard.Controller(), mouse.Controller()
RESULTS = []

def check(name, ok, info=""):
    RESULTS.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + (("  -> " + info) if info else ""))

def record(action, settle=0.3, **kw):
    r = core.Recorder(**kw); r.start(); time.sleep(0.4)
    action(); time.sleep(settle)
    return r.stop()

def types(evs): return [e["type"] for e in evs]

# 1. teclado
evs = record(lambda: [kb.press('a'), kb.release('a'), kb.press('b'), kb.release('b')])
chars = [e.get("char") for e in evs if e["type"] == "key_down"]
check("1 gravação de teclado", chars == ['a', 'b'] and types(evs).count("key_up") == 2, str(chars))

# 2. combinações
def combo():
    with kb.pressed(Key.ctrl): kb.press('c'); kb.release('c')
    with kb.pressed(Key.alt): kb.press(Key.tab); kb.release(Key.tab)
evs = record(combo)
names = [(e["type"], e.get("key") or e.get("char") or e.get("vk")) for e in evs if e["type"].startswith("key")]
check("2 combinações (Ctrl+C, Alt+Tab)", names[0][1] in ("ctrl", "ctrl_l") and any(n[1] == "tab" for n in names)
      and any(n[1] in ("alt", "alt_l") for n in names), str(names))

# 3. cliques
def clicks():
    ms.position = (100, 100)
    for b in (Button.left, Button.right, Button.middle): ms.click(b); time.sleep(0.05)
evs = record(clicks)
btns = [e["btn"] for e in evs if e["type"] == "down"]
check("3 cliques esquerdo/direito/meio", btns == ["left", "right", "middle"] and types(evs).count("up") == 3, str(btns))

# 4. movimento + redução
def moves():
    for i in range(200): ms.position = (200 + i, 300); time.sleep(0.002)
full = [e for e in record(moves, precision="max") if e["type"] == "move"]
eco = [e for e in record(moves, precision="eco") if e["type"] == "move"]
check("4 movimento do mouse (máx vs econômico)", len(full) > 100 and 0 < len(eco) < len(full), "%d vs %d" % (len(full), len(eco)))

# 5. scroll vertical e horizontal
def scrolls(): ms.scroll(0, 3); time.sleep(0.05); ms.scroll(2, 0)
evs = [e for e in record(scrolls) if e["type"] == "scroll"]
check("5 scroll vertical e horizontal", any(e["dy"] != 0 for e in evs) and any(e["dx"] != 0 for e in evs), str([(e['dx'], e['dy']) for e in evs]))

# --- helper: reproduz observando
def play_observed(macro, wait=0.5, **kw):
    obs = core.Recorder(precision="max"); obs.start(); time.sleep(0.4)
    p = core.Player(macro, **kw); p.start()
    return obs, p

mac = core.Macro("t", [
    {"t": 0.0, "type": "move", "x": 400, "y": 400},
    {"t": 0.10, "type": "key_down", "char": "x"}, {"t": 0.15, "type": "key_up", "char": "x"},
    {"t": 0.30, "type": "down", "x": 410, "y": 410, "btn": "left"}, {"t": 0.35, "type": "up", "x": 410, "y": 410, "btn": "left"},
])
# 6. reprodução e fidelidade de tempo
obs, p = play_observed(mac); p.join(5); time.sleep(0.3); got = obs.stop()
kd = [e for e in got if e["type"] == "key_down"]; dn = [e for e in got if e["type"] == "down"]
gap = dn[0]["t"] - kd[0]["t"] if kd and dn else -1
check("6 reprodução (teclas+mouse, tempo fiel)", len(kd) == 1 and len(dn) == 1 and abs(gap - 0.20) < 0.06, "intervalo %.3fs (esperado 0.200)" % gap)

# velocidade 2x
t0 = time.perf_counter(); p = core.Player(mac, speed=2.0); p.start(); p.join(5); d = time.perf_counter() - t0
check("6b velocidade 2x", 0.12 < d < 0.30, "%.3fs (esperado ~0.175)" % d)

# 7. repetição
obs, p = play_observed(mac, repeats=3); p.join(8); time.sleep(0.3); got = obs.stop()
check("7 repetição (3x)", sum(1 for e in got if e["type"] == "down") == 3 and p.reps_done == 3,
      "cliques=%d reps=%d" % (sum(1 for e in got if e["type"] == "down"), p.reps_done))
# intervalo entre repetições
t0 = time.perf_counter(); p = core.Player(mac, repeats=2, interval=0.5); p.start(); p.join(8); d = time.perf_counter() - t0
check("7b intervalo entre repetições", 1.0 < d < 1.4, "%.2fs (esperado ~1.1)" % d)

# 8. infinita
p = core.Player(mac, infinite=True); p.start(); time.sleep(1.5); p.stop(); p.join(2)
check("8 repetição infinita + parar", p.reps_done >= 3 and p.finished and not p.is_alive(), "reps=%d" % p.reps_done)

# 9. pausar / continuar
pm = core.Macro("p", [{"t": 0.0, "type": "key_down", "char": "p"}, {"t": 0.0, "type": "key_up", "char": "p"},
                       {"t": 1.0, "type": "key_down", "char": "q"}, {"t": 1.0, "type": "key_up", "char": "q"}])
obs, p = play_observed(pm); time.sleep(0.5); p.pause(); t_pause = time.perf_counter(); time.sleep(1.5)
mid = [e for e in obs.events if e["type"] == "key_down" and e.get("char") == "q"]
p.resume(); p.join(5); time.sleep(0.3); got = obs.stop()
total = time.perf_counter() - t_pause
ps = [e for e in got if e["type"] == "key_down" and e.get("char") == "p"]; qs = [e for e in got if e["type"] == "key_down" and e.get("char") == "q"]
rest = qs[0]["t"] - ps[0]["t"] if qs and ps else -1
check("9 pausar e continuar (sem reiniciar, tempo restante preservado)",
      len(ps) == 1 and len(qs) == 1 and not mid and 1.9 < rest < 3.4 and abs((rest) - (1.0 + 1.5)) < 0.35,
      "'p'=%d 'q'=%d, q durante pausa=%d, p->q=%.2fs (esperado ~2.5 = 1.0 de macro + 1.5 de pausa)" % (len(ps), len(qs), len(mid), rest))

# 9b. pausa com tecla segurada: solta na pausa e re-pressiona ao continuar
hm = core.Macro("h", [{"t": 0.0, "type": "key_down", "char": "h"}, {"t": 1.0, "type": "key_up", "char": "h"}])
obs, p = play_observed(hm); time.sleep(0.5); p.pause(); time.sleep(0.4); p.resume(); p.join(5); time.sleep(0.3); got = obs.stop()
seq = [(e["type"]) for e in got if e.get("char") == "h"]
check("9b estado das teclas na pausa (solta e restaura)", seq == ["key_down", "key_up", "key_down", "key_up"], str(seq))

# 10. interrupção de emergência com tecla e botão presos
em = core.Macro("e", [{"t": 0.0, "type": "key_down", "char": "z"}, {"t": 0.0, "type": "down", "x": 50, "y": 50, "btn": "left"},
                       {"t": 5.0, "type": "key_up", "char": "z"}])
obs, p = play_observed(em); time.sleep(0.6); t0 = time.perf_counter(); p.stop(); p.join(2); lat = time.perf_counter() - t0; time.sleep(0.3); got = obs.stop()
released = any(e["type"] == "key_up" and e.get("char") == "z" for e in got) and any(e["type"] == "up" and e["btn"] == "left" for e in got)
check("10 parada de emergência (nada fica preso)", released and lat < 0.2 and not p.is_alive(), "latência %.0f ms" % (lat * 1000))

# 11. salvar/abrir
tmp = tempfile.mkdtemp(); path = os.path.join(tmp, "teste.macro")
m = core.Macro("x", list(mac.events), {"screen": [1920, 1080]}); m.save(path); m2 = core.Macro.load(path)
check("11 salvar e abrir macro", m2.events == mac.events and m2.name == "teste" and m2.meta["count"] == 5)

# 12. muitas ações
big = [{"t": i * 0.0001, "type": "move", "x": i % 800, "y": i % 600} for i in range(200000)]
bm = core.Macro("big", big); bp = os.path.join(tmp, "big.macro")
t0 = time.perf_counter(); bm.save(bp); b2 = core.Macro.load(bp); d = time.perf_counter() - t0
check("12 macro grande (200 mil ações)", len(b2.events) == 200000, "salvar+abrir %.1fs, %.1f MB" % (d, os.path.getsize(bp) / 1e6))

# 13. fechar durante reprodução
lm = core.Macro("l", [{"t": 0.0, "type": "move", "x": 1, "y": 1}, {"t": 30.0, "type": "move", "x": 2, "y": 2}])
p = core.Player(lm, infinite=True); p.start(); time.sleep(0.5); t0 = time.perf_counter(); p.stop(); p.join(2)
check("13 fechar durante reprodução", not p.is_alive() and time.perf_counter() - t0 < 0.3)

# hotkeys globais
hk = core.HotkeyManager({"record": "f9", "stop": "f12"}); hk.start(); time.sleep(0.4)
kb.press(Key.f9); kb.release(Key.f9); kb.press(Key.f12); kb.release(Key.f12); time.sleep(0.4)
acts = []
while not hk.q.empty(): acts.append(hk.q.get())
hk.stop()
check("atalhos globais configuráveis", acts == ["record", "stop"], str(acts))

print("\n%d/%d testes aprovados" % (sum(1 for _, ok in RESULTS if ok), len(RESULTS)))
sys.exit(0 if all(ok for _, ok in RESULTS) else 1)
