# Pick Advisor para League of Legends

Una ventana que se queda encima del cliente durante la selección de campeones y te sugiere los mejores picks para tu rol contra el equipo enemigo.

Solo necesita Python 3 (sin librerías extra).

## Cómo funciona

1. **`collect.py`** descarga partidas ranked de jugadores Challenger/GM/Master con la **API de Riot** y las guarda en `data/matches.jsonl`.
2. **`recommender.py`** calcula para cada campeón de tu rol su winrate estimado contra cada enemigo, contra tu rival directo de línea (con peso extra) y junto a tus aliados. Los matchups con pocas partidas pesan menos que los que tienen muchas.
3. **`overlay.py`** lee la selección de campeones desde el **cliente de League** (API local LCU) cada 1,5 s y muestra el top 5. Solo sugiere campeones que tienes y que no están baneados ni elegidos.

## Puesta en marcha

1. Copia `config.example.json` como `config.json`. Consigue una clave en https://developer.riotgames.com (la de desarrollo dura 24 h) y pégala en `riot_api_key`. `config.json` está en `.gitignore` para que la clave no se suba.
2. Revisa `platform` (`la2` = LAS, `la1` = LAN, `na1`, `euw1`…) y `region` (`americas` para LAS/LAN/NA).
3. Descarga datos (con la clave de desarrollo son unas 50 partidas por minuto; se puede cortar y retomar):
   ```
   python collect.py
   ```
4. Abre el overlay antes de entrar a la cola:
   ```
   python overlay.py
   ```
   Arrástralo con el clic izquierdo y ciérralo con el clic derecho. `python overlay.py --demo` simula una selección.

## Ajustes (`config.json`)

| clave | qué hace |
|---|---|
| `min_patch` | ej. `"25.23"` descarta partidas de parches anteriores |
| `min_games` | partidas mínimas de un campeón en el rol para sugerirlo |
| `only_owned` | `false` para sugerir también campeones que no tienes |
| `max_players`, `matches_per_player` | cuántos datos descargar |

## Nota sobre las reglas de Riot

Solo funciona en selección de campeones, igual que Porofessor o Blitz, que Riot permite. No muestra nada durante la partida. Si lo publicas para otras personas, tienes que registrarlo como producto en el portal de desarrolladores para obtener una clave de producción.
