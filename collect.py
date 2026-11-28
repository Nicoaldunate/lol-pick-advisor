"""Descarga partidas ranked de jugadores de alto elo desde la API de Riot y las guarda
en data/matches.jsonl (una línea por partida). Se puede interrumpir y volver a correr:
las partidas ya descargadas se saltan.

Uso:  python collect.py            (usa config.json)
      python collect.py --limit 500
"""
import argparse
import collections
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from common import DATA_DIR, MATCHES_PATH, load_config


class RiotAPI:
    """Cliente mínimo con límite de peticiones (clave de desarrollo: 20/1s y 100/2min)."""

    def __init__(self, key, limits=((20, 1.0), (100, 120.0))):
        self.key = key
        self.limits = limits
        self.history = collections.deque()

    def _wait_slot(self):
        while True:
            now = time.time()
            longest = max(w for _, w in self.limits)
            while self.history and now - self.history[0] > longest:
                self.history.popleft()
            wait = 0.0
            for count, window in self.limits:
                recent = [t for t in self.history if now - t < window]
                if len(recent) >= count:
                    wait = max(wait, window - (now - recent[0]) + 0.05)
            if wait <= 0:
                self.history.append(now)
                return
            time.sleep(wait)

    def get(self, host, path, params=None):
        url = f"https://{host}.api.riotgames.com{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(5):
            self._wait_slot()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.key,
                                                  "User-Agent": "lol-pick-advisor/1.0",
                                                  "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    retry = int(e.headers.get("Retry-After", "10"))
                    print(f"  límite alcanzado, esperando {retry}s…")
                    time.sleep(retry)
                    continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(2 * (attempt + 1))
                    continue
                if e.code in (401, 403):
                    sys.exit("La API rechazó la clave (401/403). Las claves de desarrollo duran 24 h: "
                             "genera una nueva en https://developer.riotgames.com y ponla en config.json.")
                if e.code == 404:
                    return None
                raise
            except urllib.error.URLError:
                time.sleep(2 * (attempt + 1))
        return None


def high_elo_puuids(api, cfg):
    puuids = []
    for tier in cfg["tiers"]:
        data = api.get(cfg["platform"], f"/lol/league/v4/{tier}leagues/by-queue/RANKED_SOLO_5x5")
        if not data:
            continue
        entries = sorted(data.get("entries", []), key=lambda e: -e.get("leaguePoints", 0))
        for e in entries:
            pid = e.get("puuid")
            if not pid and e.get("summonerId"):  # respaldo para respuestas antiguas
                s = api.get(cfg["platform"], f"/lol/summoner/v4/summoners/{e['summonerId']}")
                pid = s and s.get("puuid")
            if pid:
                puuids.append(pid)
            if len(puuids) >= cfg["max_players"]:
                return puuids
        print(f"  {tier}: {len(puuids)} jugadores acumulados")
    return puuids


def patch_ok(version, min_patch):
    if not min_patch:
        return True
    try:
        v = tuple(int(x) for x in version.split(".")[:2])
        m = tuple(int(x) for x in min_patch.split(".")[:2])
        return v >= m
    except ValueError:
        return True


def compact(match):
    info = match["info"]
    return {
        "id": match["metadata"]["matchId"],
        "patch": ".".join(info.get("gameVersion", "").split(".")[:2]),
        "p": [[pt["championId"], pt.get("teamPosition") or pt.get("individualPosition", ""),
               pt["teamId"], 1 if pt["win"] else 0] for pt in info["participants"]],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="máximo de partidas nuevas a descargar")
    args = ap.parse_args()

    cfg = load_config()
    if not cfg["riot_api_key"].startswith("RGAPI-"):
        sys.exit("Falta la clave: pon tu 'riot_api_key' en config.json o en la variable RIOT_API_KEY.")
    os.makedirs(DATA_DIR, exist_ok=True)
    api = RiotAPI(cfg["riot_api_key"])

    seen = set()
    if os.path.exists(MATCHES_PATH):
        with open(MATCHES_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    seen.add(json.loads(line)["id"])
                except (ValueError, KeyError):
                    pass
    print(f"Partidas ya guardadas: {len(seen)}")

    print("Buscando jugadores de alto elo…")
    puuids = high_elo_puuids(api, cfg)
    print(f"Jugadores: {len(puuids)}")

    new = 0
    with open(MATCHES_PATH, "a", encoding="utf-8") as out:
        for i, puuid in enumerate(puuids, 1):
            ids = api.get(cfg["region"], f"/lol/match/v5/matches/by-puuid/{puuid}/ids",
                          {"queue": 420, "type": "ranked", "count": cfg["matches_per_player"]}) or []
            for mid in ids:
                if mid in seen:
                    continue
                seen.add(mid)
                m = api.get(cfg["region"], f"/lol/match/v5/matches/{mid}")
                if not m or len(m["info"].get("participants", [])) != 10:
                    continue
                if m["info"].get("gameDuration", 0) < 300:  # remakes
                    continue
                if not patch_ok(m["info"].get("gameVersion", ""), cfg["min_patch"]):
                    continue
                out.write(json.dumps(compact(m)) + "\n")
                out.flush()
                new += 1
                if args.limit and new >= args.limit:
                    print(f"Listo: {new} partidas nuevas.")
                    return
            print(f"[{i}/{len(puuids)}] partidas nuevas: {new}")
    print(f"Listo: {new} partidas nuevas (total {len(seen)}).")


if __name__ == "__main__":
    main()
