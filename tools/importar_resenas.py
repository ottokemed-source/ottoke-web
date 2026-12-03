r"""Brings new answers of the reviews form into the console, switched off.

Run by .github/workflows/resenas.yml once a day and from the "Traer reseñas" button in Pages
CMS, or by hand:
    $env:RESENAS_URL='https://script.google.com/macros/s/.../exec'; $env:RESENAS_CLAVE='...'
    python tools/importar_resenas.py
The Apps Script in the private answers sheet (tools/resenas.gs) hands over the rows only with
the key. Each valid new row becomes src/content/resenas/<id>.json with "visible": false, so
nothing reaches the page until a client switches it on. A file that exists is never touched.
    python tools/importar_resenas.py --check   runs the self-check, no network.
"""
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "src" / "content" / "resenas"
LIMITS = {"nombre": (1, 60), "texto": (1, 1000), "compro": (0, 120)}


def fetch(url, clave):
    """The sheet's answer. The URL and the key are never printed."""
    query = urllib.parse.urlencode({"clave": clave})
    with urllib.request.urlopen(f"{url}{'&' if '?' in url else '?'}{query}", timeout=30) as response:
        return json.load(response)


def stars(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return int(number) if number.is_integer() and 1 <= number <= 5 else None


def review(fila):
    """The file content of one row, or the reason it is skipped (never the review text)."""
    if not isinstance(fila, dict):
        return None, "not an object"
    data = {"estrellas": stars(fila.get("estrellas"))}
    if data["estrellas"] is None:
        return None, "stars outside 1-5"
    for field, (low, high) in LIMITS.items():
        # the page counts as JavaScript does: UTF-16 units, BOM and spaces trimmed
        text = str(fila.get(field) or "").strip().strip("﻿").strip()
        if not low <= len(text.encode("utf-16-le")) // 2 <= high:
            return None, f"{field} length outside {low}-{high}"
        data[field] = text
    marca = str(fila.get("marca") or "").strip()
    try:
        fecha = date.fromisoformat(marca[:10]).isoformat()
    except ValueError:
        return None, "no valid timestamp"
    out = {"nombre": data["nombre"], "estrellas": data["estrellas"], "texto": data["texto"]}
    if data["compro"]:
        out["compro"] = data["compro"]
    out.update(fecha=fecha, visible=False)
    return hashlib.sha1((marca + data["texto"]).encode("utf-8")).hexdigest()[:12], out


class Refused(ValueError):
    """The sheet script said no, or sent no rows."""


def importar(payload, folder):
    """Writes the new rows; returns the number of new files. Raises on a refusal."""
    if not isinstance(payload, dict) or "error" in payload or not isinstance(payload.get("filas"), list):
        reason = payload.get("error") if isinstance(payload, dict) else None
        raise Refused(f"the sheet script refused: {reason}" if reason else "the answer has no list of rows")
    folder.mkdir(parents=True, exist_ok=True)
    new = 0
    for number, fila in enumerate(payload["filas"], start=2):  # row 1 of the sheet is the header
        slug, out = review(fila)
        if slug is None:
            print(f"::warning::Row {number} skipped: {out}")
            continue
        try:
            with open(folder / f"{slug}.json", "x", encoding="utf-8") as file:
                file.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
            new += 1
        except FileExistsError:
            pass
    return new


def run(env, get=fetch, folder=FOLDER):
    url, clave = env.get("RESENAS_URL"), env.get("RESENAS_CLAVE")
    if not url or not clave:
        print("::error::RESENAS_URL or RESENAS_CLAVE is missing (GitHub: Settings, Secrets, Actions).")
        return 1
    try:
        payload = get(url, clave)
        new = importar(payload, folder)
    except ValueError as error:  # urllib puts the URL with the key into its own messages
        print(f"::error::{error if isinstance(error, Refused) else type(error).__name__}. Nothing was written.")
        return 1
    except OSError as error:  # network, timeout, HTTP error: the type only, the URL stays out
        print(f"::error::The sheet did not answer ({type(error).__name__}). Nothing was written.")
        return 1
    print(f"{new} new review(s).")
    return 0


def check():
    good = {"marca": "2026-03-14T10:20:00-05:00", "estrellas": 5, "nombre": " Ana ", "texto": "Me encantó el señor norigae.", "compro": ""}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        # missing env: refused before any request
        assert run({}, get=lambda *_: 1 / 0, folder=folder) == 1
        # wrong key: refused, nothing written
        assert run({"RESENAS_URL": "u", "RESENAS_CLAVE": "k"}, get=lambda *_: {"error": "clave"}, folder=folder) == 1
        assert not list(folder.iterdir())
        # a new row: one file, switched off, stripped, accents kept, empty "compro" left out
        assert run({"RESENAS_URL": "u", "RESENAS_CLAVE": "k"}, get=lambda *_: {"filas": [good]}, folder=folder) == 0
        (path,) = folder.iterdir()
        text = path.read_text(encoding="utf-8")
        assert "señor" in text and json.loads(text) == {"nombre": "Ana", "estrellas": 5, "texto": "Me encantó el señor norigae.", "fecha": "2026-03-14", "visible": False}
        # the same row again: the file stays as the client left it
        path.write_text(text.replace("false", "true"), encoding="utf-8")
        assert importar({"filas": [good]}, folder) == 0
        assert json.loads(path.read_text(encoding="utf-8"))["visible"] is True
        # bad rows are skipped and the good one in the same answer still lands
        bad = [{**good, "estrellas": 6}, {**good, "estrellas": "4.5"}, {**good, "nombre": "  "}, {**good, "texto": "x" * 1001},
               {**good, "compro": "x" * 121}, {**good, "marca": "ayer"}, "row"]
        other = {**good, "texto": "Otra reseña.", "compro": "Taller de Seollal", "estrellas": "4"}
        assert importar({"filas": bad + [other]}, folder) == 1
        assert len(list(folder.iterdir())) == 2
        saved = [json.loads(p.read_text(encoding="utf-8")) for p in folder.iterdir()]
        assert {"compro": "Taller de Seollal", "estrellas": 4}.items() <= next(s for s in saved if s.get("compro")).items()
        # an emoji counts twice, as on the page: 999 letters and one emoji are too long
        assert importar({"filas": [{**good, "texto": "x" * 999 + "😀"}]}, folder) == 0
        # a bad URL never shows the key
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            assert run({"RESENAS_URL": "u", "RESENAS_CLAVE": "secreta"}, folder=folder) == 1
        assert "secreta" not in log.getvalue()
        # an answer without rows is a failure, not "nothing new"
        assert run({"RESENAS_URL": "u", "RESENAS_CLAVE": "k"}, get=lambda *_: {"x": 1}, folder=folder) == 1
    print("check ok")
    return 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else run(os.environ))
