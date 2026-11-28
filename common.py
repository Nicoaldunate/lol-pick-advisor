"""Utilidades compartidas: configuración, rutas y datos de campeones (Data Dragon)."""
import json
import os
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
MATCHES_PATH = os.path.join(DATA_DIR, "matches.jsonl")
CHAMPIONS_PATH = os.path.join(DATA_DIR, "champions.json")

ROLES = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
ROLE_ES = {"TOP": "Top", "JUNGLE": "Jungla", "MIDDLE": "Mid", "BOTTOM": "ADC", "UTILITY": "Support"}
# El cliente (LCU) usa minúsculas para las posiciones
LCU_ROLE = {"top": "TOP", "jungle": "JUNGLE", "middle": "MIDDLE", "bottom": "BOTTOM", "utility": "UTILITY"}

DEFAULT_CONFIG = {
    "riot_api_key": "",
    "platform": "la2",
    "region": "americas",
    "tiers": ["challenger", "grandmaster", "master"],
    "max_players": 300,
    "matches_per_player": 20,
    "min_patch": "",
    "lockfile_path": "",
    "top_n": 5,
    "min_games": 20,
    "only_owned": True,
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    if os.environ.get("RIOT_API_KEY"):
        cfg["riot_api_key"] = os.environ["RIOT_API_KEY"]
    return cfg


def _get_json(url):
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def load_champions(refresh=False):
    """Devuelve {champion_id (int): nombre}. Se descarga de Data Dragon y se guarda en caché."""
    os.makedirs(DATA_DIR, exist_ok=True)
    if not refresh and os.path.exists(CHAMPIONS_PATH):
        with open(CHAMPIONS_PATH, encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    try:
        version = _get_json("https://ddragon.leagueoflegends.com/api/versions.json")[0]
        data = _get_json(f"https://ddragon.leagueoflegends.com/cdn/{version}/data/es_ES/champion.json")
        champs = {int(c["key"]): c["name"] for c in data["data"].values()}
        with open(CHAMPIONS_PATH, "w", encoding="utf-8") as f:
            json.dump(champs, f, ensure_ascii=False)
        return champs
    except Exception as e:  # sin internet: se muestran los IDs
        print(f"[aviso] No se pudo descargar la lista de campeones: {e}")
        return {}


def champ_name(champs, cid):
    return champs.get(int(cid), f"#{cid}")
