"""Controles du robot, sans GitHub : python tools/test_shop.py [dossier de modules d'essai] [dossier du site a fabriquer]"""
import copy
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

SAMPLES = Path(sys.argv[1]) if len(sys.argv) > 1 else None
WORK = Path(tempfile.mkdtemp(prefix="shop-test-"))
os.environ["SHOP_ROOT"] = str(WORK)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shop  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("OK    " if ok else "ECHEC ") + name + (f" : {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


GOOD = {"format": "patchbay-module", "version": 1, "name": "Voix radio", "author": "Alex", "description": "Une voix\nchaude {[\"", "licence": "MIT", "moduleVersion": "1.0",
        "sound": {"blocks": [{"kind": "code", "code": "out = in", "x": 0, "y": 0, "params": {}}], "cables": [[-1, 0, 0, 0], [0, 0, -1, 0]]},
        "controls": [], "look": {"colour": "#2ec4b6", "icon": "pbmodule"}, "presets": []}


def text(**changes):
    m = copy.deepcopy(GOOD)
    m.update(changes)
    return json.dumps(m)


def body(module):
    return "### Module\r\n\r\n```json\r\n" + module.replace("\n", "\r\n") + "\r\n```\r\n\r\n### Rules / Règles\r\n\r\n- [x] {ok}"


def refused(raw):
    try:
        shop.read_module(shop.cut_json(raw))
    except shop.Refused:
        return True
    return False


def request(command, module, user=1, number=7, age=600, tamper=None, author=shop.BOT):
    """Joue une demande : verification, puis accord. Renvoie la reponse du robot."""
    ev, out, comments = WORK / "event.json", WORK / "reply.md", WORK / "comments.json"
    issue = {"number": number, "title": "[Module] x", "body": body(module), "user": {"id": user, "login": f"user{user}"}}
    ev.write_text(json.dumps({"issue": issue}), encoding="utf-8")
    os.environ.update(GITHUB_EVENT_PATH=str(ev), SHOP_REPLY=str(out), SHOP_COMMENTS=str(comments))
    shop.cmd_check()
    answer = out.read_text(encoding="utf-8")
    if command == "publish":
        when = (datetime.now(timezone.utc) - timedelta(seconds=age)).strftime("%Y-%m-%dT%H:%M:%SZ")
        comments.write_text(json.dumps([[{"user": {"login": author}, "body": answer, "created_at": when}], [{"user": {"login": "x"}, "body": "hello", "created_at": when}]]), encoding="utf-8")
        if tamper:
            issue["body"] = body(tamper)
            ev.write_text(json.dumps({"issue": issue}), encoding="utf-8")
        shop.cmd_publish()
        answer = out.read_text(encoding="utf-8")
    return answer


check("bon module accepte", not refused(body(text())))
two = [{"kind": "code", "code": "out = in"}] * 2
bad = {
    "vide": "", "sans module": "bonjour", "coupe": body(text())[:200], "trop imbrique": "{" + '"a":{' * 500, "trop gros": body(text(description="x" * 61000)),
    "nan": body(text()).replace('"x": 0', '"x": NaN'), "infini": body(text()).replace('"x": 0', '"x": 1e999'), "autre format": body(text(format="zip")),
    "version vraie": body(text(version=True)), "auteur vide": body(text(author=" ")), "description vide": body(text(description="")),
    "nom trop long": body(text(name="x" * 41)), "texte inverse": body(text(name="abc\u202edef")), "lien": body(text(description="http://x.test")),
    "licence": body(text(licence="All rights reserved")), "numero": body(text(moduleVersion="1.0; rm -rf /")), "nom liste": body(text(name=["a"])),
    "bloc interdit": body(text()).replace('"kind": "code"', '"kind": "input"'), "bloc liste": body(text()).replace('"kind": "code"', '"kind": ["code"]'),
    "boucle": body(text(sound={"blocks": two, "cables": [[-1, 0, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0], [1, 0, -1, 0]]})),
    "sans sortie": body(text(sound={"blocks": two, "cables": [[-1, 0, 0, 0], [1, 0, -1, 0]]})),
    "cable hors limite": body(text(sound={"blocks": two, "cables": [[-1, 0, 9, 0]]})),
    "bouton inconnu": body(text(sound={"blocks": [{"kind": "comp"}], "cables": GOOD["sound"]["cables"]},
                                controls=[{"id": "a", "name": "A", "value": 0, "targets": [{"block": 0, "param": "zzz", "from": 0, "to": 1}]}])),
    "icone": body(text(look={"colour": "#2ec4b6", "icon": "../x"})), "couleur": body(text(look={"colour": "red", "icon": "comp"})),
}
wrong = [k for k, v in bad.items() if not refused(v)]
check(f"{len(bad)} modules pieges refuses", not wrong, ", ".join(wrong))
extra = shop.read_module(shop.cut_json(body(text(evil="x"))))
check("ce qui est inconnu n'est pas garde", "evil" not in extra)

check("publication", "Published" in request("publish", text()) and (WORK / "modules" / "voix-radio.pbmodule").exists())
check("meme version refusee", "higher version" in request("check", text()))
check("mise a jour par un autre compte refusee", "already used" in request("check", text(moduleVersion="2.0"), user=2))
check("nom presque pareil refuse", "too close" in request("check", text(name="Voix  Radio!"), user=2))
check("1.10 est plus recent que 1.9", "Published" in request("publish", text(moduleVersion="1.9")) and "Published" in request("publish", text(moduleVersion="1.10")))
check("change apres la verification : refuse", "changed after" in request("publish", text(name="Autre"), tamper=text(name="Autre", description="tout autre")))
check("change a l'instant : refuse", "two minutes" in request("publish", text(name="Autre"), age=20))
check("fausse reponse du robot ignoree", "Not published" in request("publish", text(name="Autre"), author="user1"))
check("rien n'a ete publie par erreur", list(shop.load_shop()["modules"]) == ["voix-radio"])
check("nom sans lettres latines", "module-31" in request("check", text(name="音楽"), number=31))
os.environ["REMOVE_ID"] = "../shop"
try:
    shop.cmd_remove()
    check("retrait d'un chemin refuse", False)
except SystemExit:
    check("retrait d'un chemin refuse", True)
os.environ["REMOVE_ID"] = "voix-radio"
shop.cmd_remove()
check("retrait", not (WORK / "modules" / "voix-radio.pbmodule").exists() and "voix-radio" in shop.load_shop()["removed"])
check("un nom retire ne peut pas etre repris", "removed one" in request("check", text(moduleVersion="9.0"), user=2))

if SAMPLES:
    problems, files = [], sorted(SAMPLES.glob("*.pbmodule"))
    for i, f in enumerate(files):
        answer = request("publish", f.read_text(encoding="utf-8"), user=100 + i % 3, number=100 + i)
        if "Published" not in answer:
            problems.append(f"{f.name}: {answer[:160]}")
    check(f"{len(files)} modules fabriques par Patchbay acceptes", files and not problems, " | ".join(problems[:5]))
if len(sys.argv) > 2:
    shop.cmd_site(sys.argv[2])
    check("site fabrique", len(json.loads((Path(sys.argv[2]) / "index.json").read_text(encoding="utf-8"))["modules"]) == len(shop.load_shop()["modules"]))

print(f"{len(failures)} echec(s)" if failures else "TOUT EST BON")
sys.exit(1 if failures else 0)
