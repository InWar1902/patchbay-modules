"""Robot de la boutique Patchbay Audio. Bibliotheque standard de Python uniquement.

  shop.py check     verifie la demande (issue) de l'evenement GitHub et prepare une reponse
  shop.py publish   range le module d'une demande acceptee, puis refait la liste
  shop.py remove    retire un module (variable REMOVE_ID)
  shop.py site DIR  fabrique le site servi a Patchbay : index.json et les modules

Tout ce qui vient d'une demande est ecrit par des inconnus : c'est lu depuis le fichier de l'evenement, jamais place dans une commande.
"""
import hashlib
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("SHOP_ROOT") or Path(__file__).resolve().parent.parent)
RULES = json.loads((Path(__file__).resolve().parent / "rules.json").read_text(encoding="utf-8"))
MAX_BYTES = 60000
MAX_DEPTH, MAX_KEYS, MAX_ITEMS = 12, 6000, 20000
LICENCES = ("CC BY 4.0", "CC0 1.0", "MIT")
MARK = "<!-- patchbay-check "
BOT = "github-actions[bot]"
MIN_AGE = 120          # secondes entre la verification et l'accord : on n'accepte pas un texte change a l'instant


class Refused(Exception):
    pass


# ---------------------------------------------------------------- lecture prudente
def invisible(c):
    o = ord(c)
    return (o < 32 or o == 127 or 0x80 <= o < 0xA0 or 0x200B <= o <= 0x200F or 0x2028 <= o <= 0x202E
            or 0x2060 <= o <= 0x206F or o == 0xFEFF or 0xD800 <= o <= 0xDFFF)


def clean(value, limit, what, multi=False):
    if not isinstance(value, str):
        raise Refused(f"{what}: text expected.")
    value = value.replace("\r\n", "\n").strip()
    if any(invisible(c) and not (multi and c == "\n") for c in value):
        raise Refused(f"{what}: hidden characters are not allowed.")
    if len(value) > limit:
        raise Refused(f"{what}: too long ({limit} characters at most).")
    return value


def cut_json(body):
    """Le premier objet JSON du texte, sans jamais lancer le lecteur sur quelque chose de trop gros ou trop imbrique."""
    start = body.find("{")
    if start < 0:
        raise Refused("No module found. In Patchbay Audio, use “Publish to the shop…”, then paste with Ctrl+V.")
    depth = keys = items = 0
    in_string = escaped = False
    for i in range(start, len(body)):
        c = body[i]
        if in_string:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                in_string = False
            continue
        if c == '"':
            in_string = True
        elif c in "{[":
            depth += 1
            if depth > MAX_DEPTH:
                raise Refused("The module is nested too deeply.")
        elif c in "}]":
            depth -= 1
            if depth == 0:
                text = body[start:i + 1]
                if len(text.encode("utf-8", "replace")) > MAX_BYTES:
                    raise Refused(f"The module is too big ({MAX_BYTES} bytes at most).")
                return text
        elif c == ":":
            keys += 1
        elif c == ",":
            items += 1
        if keys > MAX_KEYS or items > MAX_ITEMS:
            raise Refused("The module contains too many elements.")
    raise Refused("The module is incomplete: copy it again from Patchbay Audio.")


def number(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi or not math.isfinite(v):
        raise Refused(f"{what}: impossible value.")
    return v


def integer(v, lo, hi, what):
    number(v, lo, hi, what)
    if v != int(v):
        raise Refused(f"{what}: impossible value.")
    return int(v)


def table(v, limit, what, least=0):
    if not isinstance(v, list) or not least <= len(v) <= limit:
        raise Refused(f"{what}: {least} to {limit} expected.")
    return v


def obj(v, what):
    if not isinstance(v, dict):
        raise Refused(f"{what}: incorrect.")
    return v


def version_key(v):
    if not re.fullmatch(r"[0-9]{1,4}(\.[0-9]{1,4}){0,2}", v):
        raise Refused("Version: use numbers and dots, for example 1.0 or 1.2.3.")
    parts = [int(x) for x in v.split(".")]
    return parts + [0] * (3 - len(parts))


def read_module(text):
    """Verifie un module et renvoie seulement ce qui est connu. Patchbay refait une verification complete a l'installation."""
    def forbidden(_):
        raise Refused("Impossible number.")
    try:
        m = json.loads(text, parse_constant=forbidden)
    except (ValueError, RecursionError):
        raise Refused("The module is damaged: copy it again from Patchbay Audio.")
    obj(m, "Module")
    if m.get("format") != "patchbay-module" or m.get("version") != 1 or isinstance(m.get("version"), bool):
        raise Refused("This is not a Patchbay Audio module.")

    out = {"format": "patchbay-module", "version": 1}
    out["name"] = clean(m.get("name"), 40, "Name")
    out["author"] = clean(m.get("author"), 40, "Author")
    out["description"] = clean(m.get("description"), 600, "Description", True)
    for key in ("name", "author", "description"):
        if not out[key]:
            raise Refused(f"{key.capitalize()} is missing.")
        if re.search(r"://|\bwww\.", out[key], re.I):
            raise Refused(f"{key.capitalize()}: links are not allowed.")
    out["licence"] = m.get("licence")
    if out["licence"] not in LICENCES:
        raise Refused("Licence: choose one that lets others use the module (" + ", ".join(LICENCES) + ").")
    out["moduleVersion"] = clean(m.get("moduleVersion"), 12, "Version")
    version_key(out["moduleVersion"])

    sound = obj(m.get("sound"), "Sound")
    blocks = table(sound.get("blocks"), 24, "Blocks", 1)
    for b in blocks:
        kind = obj(b, "Block").get("kind")
        if not isinstance(kind, str) or kind not in RULES["blocks"]:
            raise Refused("Unknown or forbidden block. Update Patchbay Audio if it is a new one.")
        if kind == "code":
            code = b.get("code")
            if not isinstance(code, str) or not code.strip() or len(code) > 24000 or any(invisible(c) and c not in "\n\t\r" for c in code):
                raise Refused("The code of this module is incorrect.")
        for v in obj(b.get("params", {}), "Settings").values():
            number(v, -1.0e6, 1.0e6, "Setting")
        for axis in ("x", "y"):
            integer(b.get(axis, 0), -20000, 20000, "Position")

    n = len(blocks)
    links = []
    for c in table(sound.get("cables"), 256, "Cables", 1):
        table(c, 4, "Cable", 4)
        links.append((integer(c[0], -1, n - 1, "Cable"), integer(c[2], -1, n - 1, "Cable")))
        integer(c[1], 0, 1, "Cable")
        integer(c[3], 0, 1, "Cable")
    check_path(n, links)
    out["sound"] = {"blocks": blocks, "cables": sound["cables"]}

    ids, used = set(), set()
    controls = table(m.get("controls", []), 24, "Controls")
    for c in controls:
        cid = obj(c, "Control").get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,24}", cid) or cid in ids:
            raise Refused("Control: incorrect identifier.")
        ids.add(cid)
        if not clean(c.get("name"), 24, "Control name"):
            raise Refused("A control has no name.")
        number(c.get("value"), 0, 1, "Control")
        for t in table(c.get("targets"), 8, "Control", 1):
            block = integer(obj(t, "Control").get("block"), 0, n - 1, "Control")
            param = t.get("param")
            known = RULES["blocks"][blocks[block]["kind"]]
            if not isinstance(param, str) or (known is not None and param not in known) or (block, param) in used:
                raise Refused("A control moves an unknown setting.")
            used.add((block, param))
            number(t.get("from"), -1.0e6, 1.0e6, "Control")
            number(t.get("to"), -1.0e6, 1.0e6, "Control")
    out["controls"] = controls

    look = obj(m.get("look", {}), "Look")
    colour, icon = look.get("colour"), look.get("icon")
    if not isinstance(colour, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", colour) or not isinstance(icon, str) or icon not in RULES["icons"]:
        raise Refused("Look: unknown colour or icon.")
    out["look"] = look

    presets = table(m.get("presets", []), 24, "Presets")
    for p in presets:
        clean(obj(p, "Preset").get("name"), 40, "Preset name")
        for v in obj(p.get("values"), "Preset").values():
            number(v, 0, 1, "Preset")
    out["presets"] = presets
    return out


def check_path(n, links):
    waiting = [sum(1 for s, d in links if d == i and s >= 0) for i in range(n)]
    ready, seen = [i for i in range(n) if waiting[i] == 0], 0
    while ready:
        b = ready.pop()
        seen += 1
        for s, d in links:
            if s == b and d >= 0:
                waiting[d] -= 1
                if waiting[d] == 0:
                    ready.append(d)
    if seen != n:
        raise Refused("The cables form a loop.")
    reached, grew, out = {-1}, True, False
    while grew:
        grew = False
        for s, d in links:
            if s in reached:
                if d == -1:
                    out = True
                elif d not in reached:
                    reached.add(d)
                    grew = True
    if not out:
        raise Refused("No sound can come out of this module.")


# ---------------------------------------------------------------- registre
def load_shop():
    f = ROOT / "shop.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"modules": {}, "removed": {}}


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:48].strip("-")


def choose_id(shop, module, owner, issue):
    """Identifiant du module. Un nom deja pris par un autre compte est refuse ; le meme compte fait une mise a jour."""
    name = module["name"].casefold()
    for mid, e in shop["modules"].items():
        if e["owner"] == owner and e["name"].casefold() == name:
            if version_key(module["moduleVersion"]) <= version_key(e["version"]):
                raise Refused(f"Version {e['version']} is already in the shop: use a higher version number.")
            return mid, True
    if any(e["name"].casefold() == name for e in shop["modules"].values()):
        raise Refused("This name is already used in the shop: choose another one.")
    mid = slug(module["name"]) or f"module-{issue}"
    if mid in shop["modules"] or mid in shop["removed"]:
        raise Refused("This name is too close to another module (or to a removed one): choose another one.")
    return mid, False


# ---------------------------------------------------------------- demandes GitHub
def event():
    return json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))


def examine(issue):
    module = read_module(cut_json(issue.get("body") or ""))
    text = dump(module)
    if len(text.encode("utf-8")) > MAX_BYTES * 2:
        raise Refused("The module is too big.")
    mid, update = choose_id(load_shop(), module, int(issue["user"]["id"]), int(issue["number"]))
    return module, text, mid, update, hashlib.sha256(text.encode("utf-8")).hexdigest()


def reply(text, **outputs):
    save(Path(os.environ["SHOP_REPLY"]), text)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            for k, v in outputs.items():
                f.write(f"{k}={v}\n")


def cmd_check():
    try:
        module, _, mid, update, sha = examine(event()["issue"])
    except Refused as e:
        reply(f"{MARK}refused -->\n**Not accepted yet.** {e}\n\n"
              "Fix the module in Patchbay Audio, copy it again, then edit your request above: it will be checked again.\n\n"
              "**Pas encore accepté.** Corrige le module dans Patchbay Audio, copie-le à nouveau, puis modifie ta demande : elle sera revérifiée.\n", result="refused")
        return
    code = sum(1 for b in module["sound"]["blocks"] if b["kind"] == "code")
    reply(f"{MARK}{sha} -->\n**Automatic check passed.** {'Update of' if update else 'New module:'} `{mid}`, version {module['moduleVersion']}, "
          f"{len(module['sound']['blocks'])} block(s), {code} with custom code. The shop owner will now have a look.\n\n"
          "**Vérification automatique réussie.** Le responsable de la boutique va maintenant regarder.\n", result="ok")


def approved_text_is_the_checked_one(comments, sha, now):
    last = None
    for c in (c for page in comments for c in (page if isinstance(page, list) else [page])):      # une liste par page de reponses
        if (c.get("user") or {}).get("login") == BOT and (c.get("body") or "").startswith(MARK):
            last = c
    if last is None or not last["body"].startswith(f"{MARK}{sha} -->"):
        raise Refused("The module changed after the last check. Wait for the new check, look at it again, then put the label back.")
    when = datetime.fromisoformat(last["created_at"].replace("Z", "+00:00"))
    if (now - when).total_seconds() < MIN_AGE:
        raise Refused("This module was sent or changed less than two minutes ago. Look at it again, then put the label back.")


def cmd_publish():
    issue = event()["issue"]
    try:
        module, text, mid, _, sha = examine(issue)
        comments = json.loads(Path(os.environ["SHOP_COMMENTS"]).read_text(encoding="utf-8"))
        approved_text_is_the_checked_one(comments, sha, datetime.now(timezone.utc))
    except Refused as e:
        reply(f"**Not published.** {e}\n", result="refused")
        return
    shop = load_shop()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    first = shop["modules"].get(mid, {}).get("first", today)
    shop["modules"][mid] = {"name": module["name"], "author": module["author"], "owner": int(issue["user"]["id"]), "account": issue["user"]["login"],
                            "version": module["moduleVersion"], "first": first, "date": today, "request": int(issue["number"])}
    save(ROOT / "modules" / f"{mid}.pbmodule", text)
    save(ROOT / "shop.json", dump(shop))
    reply(f"**Published!** `{mid}` version {module['moduleVersion']} will be in the shop in a few minutes. Thank you!\n\n"
          "**Publié !** Il sera dans la boutique dans quelques minutes. Merci !\n", result="ok", id=mid)


def cmd_remove():
    mid = os.environ.get("REMOVE_ID", "").strip()
    shop = load_shop()
    if not re.fullmatch(r"[a-z0-9-]{1,60}", mid) or mid not in shop["modules"]:
        sys.exit("Module inconnu / unknown module: " + ", ".join(sorted(shop["modules"])))
    entry = shop["modules"].pop(mid)
    shop["removed"][mid] = {"name": entry["name"], "date": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    (ROOT / "modules" / f"{mid}.pbmodule").unlink(missing_ok=True)
    save(ROOT / "shop.json", dump(shop))


def cmd_site(target):
    """index.json + modules/<id>.<debut de l'empreinte>.pbmodule : une nouvelle version change de nom, donc jamais de vieux fichier en memoire."""
    target = Path(target)
    shop, modules = load_shop(), []
    for mid, e in sorted(shop["modules"].items()):
        data = (ROOT / "modules" / f"{mid}.pbmodule").read_bytes()
        m = read_module(data.decode("utf-8"))
        sha = hashlib.sha256(data).hexdigest()
        modules.append({"id": mid, "name": m["name"], "author": m["author"], "account": e["account"], "description": m["description"],
                        "licence": m["licence"], "version": m["moduleVersion"], "icon": m["look"]["icon"], "colour": m["look"]["colour"],
                        "size": len(data), "sha256": sha, "first": e["first"], "date": e["date"]})
        save(target / "modules" / f"{mid}.{sha[:12]}.pbmodule", data.decode("utf-8"))
    index = {"format": "patchbay-shop", "version": 1, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "modules": modules,
             "removed": [{"id": k, "name": v["name"]} for k, v in sorted(shop["removed"].items())]}
    save(target / "index.json", dump(index))
    page = ROOT / "web" / "index.html"
    if page.exists():
        save(target / "index.html", page.read_text(encoding="utf-8"))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "site" and len(sys.argv) == 3:
        cmd_site(sys.argv[2])
    elif command in ("check", "publish", "remove"):
        {"check": cmd_check, "publish": cmd_publish, "remove": cmd_remove}[command]()
    else:
        sys.exit(__doc__)
