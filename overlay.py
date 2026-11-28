"""Overlay: ventana pequeña, siempre encima, que durante la selección de campeones
muestra los mejores picks contra el equipo enemigo.

Uso:  python overlay.py          (se conecta al cliente de League)
      python overlay.py --demo   (simula una selección para probar sin el cliente)
Arrastra la ventana con el mouse. Clic derecho para cerrar.
"""
import argparse
import random
import sys
import threading
import tkinter as tk

from common import ROLE_ES, ROLES, champ_name, load_champions, load_config
from lcu import LCU
from recommender import Stats, recommend

BG, FG, DIM, GOOD, BAD, GOLD = "#0b1220", "#e8e6e3", "#8a93a6", "#4cc38a", "#e5534b", "#c8aa6e"
PHASES_ES = {"SinCliente": "Esperando el cliente de League…", "None": "En el cliente",
             "Lobby": "En el lobby", "Matchmaking": "Buscando partida…",
             "ReadyCheck": "Partida encontrada", "InProgress": "En partida",
             "EndOfGame": "Fin de partida"}


class Overlay:
    def __init__(self, demo=False):
        self.cfg = load_config()
        self.champs = load_champions()
        self.stats = Stats.load()
        self.lcu = LCU(self.cfg["lockfile_path"])
        self.demo = demo
        self.last_key = None

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.92)
        self.root.configure(bg=BG)
        self.root.geometry("+40+120")
        self.root.bind("<ButtonPress-1>", self._start_drag)
        self.root.bind("<B1-Motion>", self._drag)
        self.root.bind("<Button-3>", lambda e: self.root.destroy())

        tk.Label(self.root, text="PICK ADVISOR", bg=BG, fg=GOLD,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
        self.header = tk.Label(self.root, text="", bg=BG, fg=DIM, font=("Segoe UI", 9),
                               justify="left", wraplength=300)
        self.header.pack(anchor="w", padx=12)
        self.body = tk.Frame(self.root, bg=BG)
        self.body.pack(fill="both", padx=12, pady=(6, 10))

        if self.stats.matches == 0:
            self.header.config(text="No hay partidas descargadas.\nCorre primero:  python collect.py")
        self.root.after(200, self.tick)

    # --- arrastrar ventana ---
    def _start_drag(self, e):
        self._dx, self._dy = e.x, e.y

    def _drag(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    # --- ciclo de actualización ---
    def tick(self):
        threading.Thread(target=self._poll, daemon=True).start()
        self.root.after(1500, self.tick)

    def _poll(self):
        state = self._demo_state() if self.demo else self.lcu.champ_select_state()
        self.root.after(0, self.render, state)

    def _demo_state(self):
        if not hasattr(self, "_demo"):
            pool = [c for r in ROLES for c, gw in self.stats.role[r].items() if gw[0] >= 5]
            pool = list(dict.fromkeys(pool)) or list(self.champs)[:20]
            random.shuffle(pool)
            self._demo = {"phase": "ChampSelect", "role": random.choice(ROLES), "my_champ": 0,
                          "allies": pool[:2], "enemies": pool[2:6], "bans": pool[6:10], "pickable": None}
        return self._demo

    def render(self, state):
        if not state or state.get("phase") != "ChampSelect":
            phase = str((state or {}).get("phase"))
            if self.stats.matches:
                self.header.config(text=f"{PHASES_ES.get(phase, phase)}\n"
                                        f"Datos: {self.stats.matches} partidas")
            self._clear()
            self.last_key = None
            return

        key = (state["role"], tuple(state["enemies"]), tuple(state["allies"]), tuple(sorted(state["bans"])))
        if key == self.last_key:
            return
        self.last_key = key

        pickable = state["pickable"] if self.cfg["only_owned"] else None
        recs, enemy_roles = recommend(self.stats, state["role"], state["enemies"], state["allies"],
                                      unavailable=state["bans"], pickable=pickable,
                                      top_n=self.cfg["top_n"], min_games=self.cfg["min_games"])
        role_txt = ROLE_ES.get(state["role"], "rol desconocido")
        enemies_txt = ", ".join(champ_name(self.champs, e) for e in state["enemies"]) or "aún no eligen"
        self.header.config(text=f"Tu rol: {role_txt}\nEnemigos: {enemies_txt}")
        self._clear()
        if not recs:
            tk.Label(self.body, text="Sin datos suficientes para este rol.", bg=BG, fg=DIM,
                     font=("Segoe UI", 9)).pack(anchor="w")
            return
        for i, r in enumerate(recs, 1):
            row = tk.Frame(self.body, bg=BG)
            row.pack(fill="x", pady=2)
            wr = r["winrate"] * 100
            tk.Label(row, text=f"{i}. {champ_name(self.champs, r['champ'])}", bg=BG, fg=FG,
                     font=("Segoe UI", 11, "bold")).pack(side="left")
            if not state["role"]:
                tk.Label(row, text=f" ({ROLE_ES[r['role']]})", bg=BG, fg=DIM,
                         font=("Segoe UI", 9)).pack(side="left")
            tk.Label(row, text=f"{wr:.1f}%", bg=BG, fg=GOOD if wr >= 50 else BAD,
                     font=("Segoe UI", 11, "bold")).pack(side="right")
            reasons = "  ".join(f"{'+' if d >= 0 else ''}{d * 100:.1f} {kind} {champ_name(self.champs, c)}"
                                for d, c, kind in r["reasons"] if abs(d) >= 0.002)
            tk.Label(self.body, text=f"   {r['games']} partidas · {reasons}", bg=BG, fg=DIM,
                     font=("Segoe UI", 8), wraplength=300, justify="left").pack(anchor="w")

    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    Overlay(demo=ap.parse_args().demo).run()
    sys.exit(0)
