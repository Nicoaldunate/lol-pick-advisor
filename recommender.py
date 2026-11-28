"""Motor de recomendación: a partir de las partidas descargadas calcula qué campeón,
en tu rol, tiene la mejor tasa de victoria estimada contra el equipo enemigo (y junto a tus aliados).

Cada winrate se "encoge" hacia un valor base (suavizado bayesiano) para que un matchup con
3 partidas no pese lo mismo que uno con 300.
"""
import itertools
import json
import os
from collections import defaultdict

from common import MATCHES_PATH, ROLES

K = 30            # fuerza del suavizado (partidas "virtuales")
W_LANE = 0.6      # peso extra del rival directo de línea
W_SYN = 0.5       # peso de la sinergia con aliados


def _gw():
    return [0, 0]


class Stats:
    def __init__(self):
        self.role = defaultdict(lambda: defaultdict(_gw))      # role -> champ -> [g, w]
        self.vs = defaultdict(lambda: defaultdict(_gw))        # (role, champ) -> enemy -> [g, w]
        self.lane = defaultdict(lambda: defaultdict(_gw))      # (role, champ) -> enemy de su línea -> [g, w]
        self.syn = defaultdict(lambda: defaultdict(_gw))       # (role, champ) -> aliado -> [g, w]
        self.champ_roles = defaultdict(lambda: defaultdict(int))
        self.matches = 0

    def add_match(self, m):
        parts = [p for p in m["p"] if p[1] in ROLES]
        if len(parts) != 10:
            return
        self.matches += 1
        for c, r, t, w in parts:
            self.role[r][c][0] += 1
            self.role[r][c][1] += w
            self.champ_roles[c][r] += 1
            for c2, r2, t2, _ in parts:
                if c2 == c:
                    continue
                table = self.syn if t2 == t else self.vs
                table[(r, c)][c2][0] += 1
                table[(r, c)][c2][1] += w
                if t2 != t and r2 == r:
                    self.lane[(r, c)][c2][0] += 1
                    self.lane[(r, c)][c2][1] += w

    @classmethod
    def load(cls, path=MATCHES_PATH):
        s = cls()
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        s.add_match(json.loads(line))
                    except (ValueError, KeyError):
                        pass
        return s


def shrink(gw, prior, k=K):
    g, w = gw
    return (w + prior * k) / (g + k)


def infer_enemy_roles(stats, enemies):
    """Asigna a cada campeón enemigo el rol más probable (sin repetir roles)."""
    enemies = list(enemies)[:5]
    if not enemies:
        return {}

    def p(c, r):
        cr = stats.champ_roles.get(c, {})
        return (cr.get(r, 0) + 1) / (sum(cr.values()) + 5)

    best, best_score = None, -1
    for roles in itertools.permutations(ROLES, len(enemies)):
        score = 1.0
        for c, r in zip(enemies, roles):
            score *= p(c, r)
        if score > best_score:
            best, best_score = roles, score
    return dict(zip(enemies, best))


def score_champion(stats, champ, role, enemies, enemy_roles, allies):
    base_gw = stats.role[role].get(champ)
    if not base_gw:
        return None
    base = shrink(base_gw, 0.5)
    total = base
    reasons = []
    for e in enemies:
        d = shrink(stats.vs[(role, champ)].get(e, [0, 0]), base) - base
        if enemy_roles.get(e) == role:
            d += W_LANE * (shrink(stats.lane[(role, champ)].get(e, [0, 0]), base) - base)
        total += d
        reasons.append((d, e, "vs"))
    for a in allies:
        d = W_SYN * (shrink(stats.syn[(role, champ)].get(a, [0, 0]), base) - base)
        total += d
        reasons.append((d, a, "con"))
    reasons.sort(key=lambda x: -abs(x[0]))
    return {"champ": champ, "role": role, "winrate": total, "base": base,
            "games": base_gw[0], "reasons": reasons[:3]}


def recommend(stats, role, enemies, allies=(), unavailable=(), pickable=None, top_n=5, min_games=20):
    """role: 'TOP'… o None (si no se conoce se prueban todos los roles)."""
    enemies = [e for e in enemies if e]
    allies = [a for a in allies if a]
    unavailable = set(unavailable) | set(enemies) | set(allies)
    enemy_roles = infer_enemy_roles(stats, enemies)
    roles = [role] if role else ROLES
    results = {}
    for r in roles:
        for champ, (g, _) in stats.role[r].items():
            if g < min_games or champ in unavailable:
                continue
            if pickable is not None and champ not in pickable:
                continue
            res = score_champion(stats, champ, r, enemies, enemy_roles, allies)
            if res and (champ not in results or res["winrate"] > results[champ]["winrate"]):
                results[champ] = res
    ranked = sorted(results.values(), key=lambda x: -x["winrate"])
    return ranked[:top_n], enemy_roles
