#!/usr/bin/env python3
"""Flervalgstrening i terminalen.

  python3 quiz.py            # alle oppgaver, tilfeldig rekkefølge
  python3 quiz.py M02 M08    # bare enkelte moduler
  python3 quiz.py --every 5 --start 2   # spørsmål 2, 7, 12 ... i hver modul
  python3 quiz.py error M03  # bare spørsmål du har svart feil på (fra feil.csv)

Svar med 1-4 / a-d (ett tastetrykk). Feil svar spørres på nytt 10 spørsmål senere,
og lagres i feil.csv (med antall ganger feil).
Trykk q for å avslutte.
"""
import csv
import datetime
import glob
import hashlib
import json
import os
import random
import re
import sys
import termios
import tty

ROOT = os.path.dirname(os.path.abspath(__file__))
KEYS = "abcdefg"
WRONG_CSV = os.path.join(ROOT, "feil.csv")
FIELDS = ["id", "modul", "spørsmål", "riktig_svar", "ganger_feil", "sist_feil"]


def qid(x):
    return x["mod"] + "-" + hashlib.sha1(x["q"].strip().encode()).hexdigest()[:10]


def read_wrong():
    if not os.path.exists(WRONG_CSV):
        return {}
    with open(WRONG_CSV, newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def record_wrong(x):
    rows = read_wrong()
    r = rows.get(qid(x)) or {"id": qid(x), "modul": x["mod"], "spørsmål": x["q"],
                             "riktig_svar": x["options"][x["answer"]], "ganger_feil": "0"}
    r["ganger_feil"] = str(int(r["ganger_feil"]) + 1)
    r["sist_feil"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    rows[r["id"]] = r
    with open(WRONG_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sorted(rows.values(), key=lambda r: (r["modul"], -int(r["ganger_feil"]))))


def load(modules):
    qs = []
    for f in sorted(glob.glob(os.path.join(ROOT, "compendium/mcq/M*.json"))):
        mod = os.path.basename(f)[:3]
        for x in json.load(open(f, encoding="utf-8")):
            qs.append({"mod": mod, "q": x["q"], "options": x["options"], "answer": int(x["answer"]),
                       "explanation": x.get("explanation", ""), "source": x.get("source", "")})
    for f in sorted(glob.glob(os.path.join(ROOT, "quizzes/quiz-M*.md"))):
        mod = os.path.basename(f)[5:8]
        text = open(f, encoding="utf-8").read()
        for block in re.split(r"\n(?=\*\*\d+\.\*\*)", text)[1:]:
            lines = block.strip().splitlines()
            q = re.sub(r"^\*\*\d+\.\*\*\s*", "", lines[0])
            opts, fb, ans = [], [], None
            for l in lines[1:]:
                if not l.startswith("- "):
                    continue
                l = l[2:]
                if l.startswith("*Tilbakemelding"):
                    fb.append(l.replace("*Tilbakemelding:*", "").strip())
                    continue
                if l.startswith("✅"):
                    ans = len(opts)
                    l = l[1:].strip()
                opts.append(re.sub(r"\s*\*\(.*?\)\*$", "", l))
            if ans is not None and len(opts) >= 2:
                qs.append({"mod": mod, "q": q, "options": opts, "answer": ans,
                           "explanation": " ".join(fb), "source": "emnets quiz"})
    if modules:
        qs = [x for x in qs if x["mod"] in modules]
    return qs


def getch():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Flervalgstrening")
    ap.add_argument("modules", nargs="*", help="f.eks. M02 M08 (standard: alle). Skriv 'error' først for feil-quiz")
    ap.add_argument("--wrong", action="store_true", help="bare spørsmål fra feil.csv (samme som 'error')")
    ap.add_argument("--every", type=int, default=1, help="ta hvert N-te spørsmål i hver modul")
    ap.add_argument("--start", type=int, default=1, help="hvilket spørsmål i hver modul man starter på (1 = første)")
    ap.add_argument("--ordered", action="store_true", help="ikke bland – ta spørsmålene i rekkefølge")
    a = ap.parse_args()
    if a.modules and a.modules[0].lower() in ("error", "feil", "wrong"):
        a.wrong, a.modules = True, a.modules[1:]
    def norm(m):  # accepts M03, MO3, m3, 3
        d = re.sub(r"\D", "", m.upper().replace("O", "0"))
        if not d:
            sys.exit(f"Ukjent modul: {m} (bruk f.eks. M03 eller 3)")
        return f"M{int(d):02d}"
    wanted = {norm(m) for m in a.modules}
    all_qs = load(wanted)
    missing = wanted - {x["mod"] for x in all_qs}
    if missing:
        sys.exit(f"Fant ingen oppgaver for {', '.join(sorted(missing))} (moduler: M01–M10)")
    if a.wrong:
        ids = read_wrong()
        all_qs = [x for x in all_qs if qid(x) in ids]
        if not all_qs:
            sys.exit("Ingen feil registrert ennå" + (f" for {', '.join(sorted(wanted))}" if wanted else "") + ".")
    queue = []
    for mod in sorted({x["mod"] for x in all_qs}):  # select per module so every topic is covered
        queue += [x for x in all_qs if x["mod"] == mod][max(a.start, 1) - 1::max(a.every, 1)]
    if not queue:
        sys.exit("Fant ingen oppgaver.")
    if not a.ordered:
        random.shuffle(queue)
    total, right, wrong = len(queue), 0, 0
    while queue:
        x = queue.pop(0)
        os.system("clear")
        print(f"{'FEIL-QUIZ  ' if a.wrong else ''}[{x['mod']}]  Riktige: {right}  Feil: {wrong}  Igjen: {len(queue) + 1}  (av {total})\n")
        print(x["q"] + "\n")
        for i, o in enumerate(x["options"]):
            print(f"  {i + 1}/{KEYS[i]})  {o}")
        print()
        n = len(x["options"])
        while True:
            c = getch().lower()
            if c in ("q", "\x03"):
                os.system("clear")
                print(f"Avsluttet. Riktige: {right}  Feil: {wrong}")
                return
            idx = int(c) - 1 if c.isdigit() else KEYS.find(c)
            if 0 <= idx < n:
                break
        correct = x["answer"]
        if idx == correct:
            right += 1
            print("✅ RIKTIG")
        else:
            wrong += 1
            record_wrong(x)
            print(f"❌ FEIL – du svarte {KEYS[idx]}. Riktig svar: {correct + 1}/{KEYS[correct]}) {x['options'][correct]}")
            queue.insert(min(10, len(queue)), x)
        if x["explanation"]:
            print(f"\n{x['explanation']}")
        if x["source"]:
            print(f"({x['source']})")
        print("\n[trykk en tast for neste – q avslutter]")
        if getch().lower() in ("q", "\x03"):
            break
    os.system("clear")
    print(f"Ferdig! Riktige: {right}  Feil: {wrong}")


if __name__ == "__main__":
    main()
