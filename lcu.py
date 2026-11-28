"""Conexión con el cliente de League (LCU API, local en tu PC).
Durante la selección de campeones lee: tu rol, picks aliados, picks enemigos, bans
y los campeones que puedes elegir."""
import base64
import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.request

from common import LCU_ROLE

LOCKFILE_CANDIDATES = [
    r"C:\Riot Games\League of Legends\lockfile",
    r"D:\Riot Games\League of Legends\lockfile",
    r"C:\Program Files\Riot Games\League of Legends\lockfile",
]

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE  # el cliente usa un certificado autofirmado en 127.0.0.1


def _from_process():
    """Lee puerto y token de la línea de comandos de LeagueClientUx.exe."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"name='LeagueClientUx.exe'\").CommandLine"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:
        return None
    port = re.search(r"--app-port=(\d+)", out)
    token = re.search(r"--remoting-auth-token=([\w-]+)", out)
    if port and token:
        return int(port.group(1)), token.group(1)
    return None


def _from_lockfile(extra_path=""):
    for path in ([extra_path] if extra_path else []) + LOCKFILE_CANDIDATES:
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                parts = f.read().strip().split(":")  # nombre:pid:puerto:contraseña:protocolo
            if len(parts) >= 4:
                return int(parts[2]), parts[3]
    return None


class LCU:
    def __init__(self, lockfile_path=""):
        self.lockfile_path = lockfile_path
        self.port = self.auth = None

    def connect(self):
        creds = _from_lockfile(self.lockfile_path) or _from_process()
        if not creds:
            self.port = None
            return False
        self.port = creds[0]
        self.auth = "Basic " + base64.b64encode(f"riot:{creds[1]}".encode()).decode()
        return True

    def get(self, path):
        if not self.port and not self.connect():
            return None
        req = urllib.request.Request(f"https://127.0.0.1:{self.port}{path}",
                                     headers={"Authorization": self.auth, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, context=_CTX, timeout=3) as r:
                return json.loads(r.read().decode("utf-8") or "null")
        except urllib.error.HTTPError:
            return None
        except (urllib.error.URLError, OSError):
            self.port = None  # cliente cerrado o reiniciado: reconectar en la próxima
            return None

    def champ_select_state(self):
        """Devuelve None si no estás en selección, o un dict con el estado."""
        phase = self.get("/lol-gameflow/v1/gameflow-phase")
        if phase is None:
            return {"phase": "SinCliente"}
        if phase != "ChampSelect":
            return {"phase": phase}
        s = self.get("/lol-champ-select/v1/session")
        if not s:
            return {"phase": phase}
        return parse_session(s, self.get("/lol-champ-select/v1/pickable-champion-ids"))


def parse_session(s, pickable=None):
    me_cell = s.get("localPlayerCellId")
    my_team = s.get("myTeam", [])
    me = next((p for p in my_team if p.get("cellId") == me_cell), {})

    def champ_of(p):
        return p.get("championId") or p.get("championPickIntent") or 0

    allies = [champ_of(p) for p in my_team if p.get("cellId") != me_cell and champ_of(p)]
    enemies = [p.get("championId") for p in s.get("theirTeam", []) if p.get("championId")]
    bans = set(s.get("bans", {}).get("myTeamBans", []) + s.get("bans", {}).get("theirTeamBans", []))
    for group in s.get("actions", []):
        for a in group:
            if a.get("type") == "ban" and a.get("completed") and a.get("championId"):
                bans.add(a["championId"])
    return {
        "phase": "ChampSelect",
        "role": LCU_ROLE.get((me.get("assignedPosition") or "").lower()),
        "my_champ": champ_of(me),
        "allies": allies,
        "enemies": enemies,
        "bans": [b for b in bans if b and b > 0],
        "pickable": set(pickable) if pickable else None,
    }
