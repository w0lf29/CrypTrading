"""Contrôles locaux et bilans UTC de la campagne fictive."""

import json
import sqlite3
from contextlib import closing
from decimal import Decimal as D

from . import feeds, news
from .timeutils import iso
from .engine import PAIRS, Quote, encode
from .experiment import VARIANTS

DAY = 86400
INTERVAL = 15


def write(path, content):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def read_db(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    return closing(db)


def manifest(folder):
    return json.loads((folder / "campagne.json").read_text())


def manual_schedule(folder):
    path = folder / "duree.json"
    if path.exists():
        return json.loads(path.read_text())
    # Les anciennes sessions manuelles enregistrent le premier lancement dans le journal.
    log = folder / "commandes.jsonl"
    if log.exists():
        with log.open() as stream:
            for line in stream:
                item = json.loads(line)
                if item.get("action") == "start":
                    return dict(start=item["ts"], seconds=None)
    return dict(start=None, seconds=None)


def manual_end(folder):
    schedule = manual_schedule(folder)
    if schedule["start"] is not None and schedule["seconds"] is not None:
        return schedule["start"] + schedule["seconds"]
    return None


def manual_expired(folder, now):
    end = manual_end(folder)
    return end is not None and now >= end


def end_time(folder, plan):
    # Le tableau de bord peut modifier la fin pendant que le processus suit les cours.
    if (folder / "campagne.json").exists():
        plan = manifest(folder)
    stop = folder / "arret"
    if stop.exists():
        return max(plan["start"], min(plan["end"], int(stop.stat().st_mtime)))
    return plan["end"]


def request_stop(folder):
    try:
        (folder / "arret").touch(exist_ok=False)
    except FileExistsError:
        pass


def status(folder, now):
    if not folder or not (folder / "campagne.json").is_file():
        return None
    plan = manifest(folder)
    end = end_time(folder, plan)
    path = folder / "etat.json"
    data = json.loads(path.read_text()) if path.exists() else dict(checked=None, issues=[], events=[])
    if now >= end:
        state = "Arrêtée" if end < plan["end"] else "Terminée"
    elif now - (data["checked"] or plan["start"]) > 3 * INTERVAL:
        state = "Supervision interrompue"
    elif not data["checked"] or (not data.get("ready") and now - plan["start"] < 60):
        state = "Démarrage"
    else:
        state = "À surveiller" if data["issues"] else "En cours"
    reports = sorted((folder / "bilans").glob("*.md"), reverse=True)
    return dict(**plan, **data, until=end, state=state, finished=now >= end,
                reports=[p.stem for p in reports])


def inspect(folder, now, config, options, start):
    issues = []
    basket = manifest(folder).get("pairs") if folder.parent.name == "multidevises" else None
    try:
        quotes = json.loads((folder / "quotes.json").read_text())
        fresh = (any if basket else all)(Quote(D(quotes[p]["bid"]), D(quotes[p]["ask"]),
                          quotes[p]["timestamp"]).fresh(now, config) for p in (basket or PAIRS) if not basket or p in quotes)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        fresh = False
    with read_db(folder.parents[1] / "news.sqlite3") as db:
        _, status = news.filter_state(db, options, now)
        healthy = status == "ready"
    if not healthy and now - start >= 60:
        issues.append({"waiting": "Actualités en attente de classement",
                       "quota": "Quota quotidien OpenRouter atteint",
                       "limited": "Limitation temporaire OpenRouter",
                       "stale": "Collecte d’actualités périmée"}.get(
                           status, "Filtre d’actualités indisponible"))
    hour = now // 3600 * 3600
    late = []
    for name in VARIANTS:
        with read_db(folder / f"{name}.sqlite3") as db:
            s = json.loads(db.execute("SELECT state FROM portfolio").fetchone()[0])
        if not -1 <= now - s["valued_at"] <= config.max_age_seconds:
            fresh = False
        if now - max(start, hour) > 180 and s["last_hour"] != hour:
            late.append(name)
        if s["halted"] or s["daily"]:
            issues.append("Limite de risque atteinte · " + name)
    if not fresh and now - start >= config.max_age_seconds:
        issues.append("Cotations ou valorisations périmées")
    if late:
        issues.append("Décision horaire en retard · " + ", ".join(late))
    if (folder / "pause").exists():
        issues.append("Achats suspendus manuellement")
    return fresh, healthy, issues


def open_log(folder):
    db = sqlite3.connect(folder / "surveillance.sqlite3")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS checks (
          slot INTEGER PRIMARY KEY, ts INTEGER, fresh INTEGER, healthy INTEGER, issues TEXT);
        CREATE TABLE IF NOT EXISTS events (ts INTEGER, detail TEXT);
        CREATE TABLE IF NOT EXISTS reports (day TEXT PRIMARY KEY, ts INTEGER, closed INTEGER);
    """)
    return db


def record(db, plan, now, fresh, healthy, issues):
    last = db.execute("SELECT ts,issues FROM checks ORDER BY slot DESC LIMIT 1").fetchone()
    previous = set(json.loads(last[1])) if last else set()
    elapsed = now - (last[0] if last else plan["start"])
    events = []
    if elapsed > 3 * INTERVAL:
        events.append(f"Interruption des contrôles pendant {elapsed} s")
    events += ["Alerte · " + s for s in sorted(set(issues) - previous)]
    events += ["Fin d’alerte · " + s for s in sorted(previous - set(issues))]
    with db:
        db.executemany("INSERT INTO events VALUES (?,?)", [(now, msg) for msg in events])
        db.execute("INSERT OR REPLACE INTO checks VALUES (?,?,?,?,?)",
                   (now // INTERVAL, now, fresh, healthy, encode(issues)))


def performance(folder, name, start, end, cumulative):
    with read_db(folder / f"{name}.sqlite3") as db:
        marks = db.execute("SELECT * FROM daily_marks WHERE ts>=? AND ts<? ORDER BY ts",
                           (start, end)).fetchall()
        trades = db.execute("SELECT action,fee FROM journal WHERE ts>=? AND ts<?",
                            (start, end)).fetchall()
        decisions = db.execute("SELECT detail FROM decisions WHERE ts>=? AND ts<?",
                               (start, end)).fetchall()
    blocked = sum(bool(x["blocked"]) for r in decisions for x in json.loads(r[0]).values())
    actions = [r["action"] for r in trades]
    fees = sum(D(r["fee"]) for r in trades)
    values = "— | — | — | — | —"
    if marks:
        opening, closing_value = D(marks[0]["opening"]), D(marks[-1]["equity"])
        field = "overall_drawdown" if cumulative else "drawdown"
        drawdown = min(D(m[field]) for m in marks)
        change = f"{(closing_value/opening-1)*100:+.2f} %" if opening else "—"
        values = (f"{closing_value:.2f} | {change} | {drawdown:.2f} % | "
                  f"{marks[-1]['positions']} | {iso(marks[-1]['ts'])[:19]}")
    return (f"| {name} | {values} | {fees:.4f} | {actions.count('achat')} | "
            f"{actions.count('vente')} | {blocked} | {len(decisions)} |")


def report(folder, db, start, end, *, cumulative=False, ongoing=False):
    count, fresh, healthy = db.execute(
        "SELECT COUNT(*),SUM(fresh),SUM(healthy) FROM checks WHERE ts>=? AND ts<?",
        (start, end)).fetchone()
    slots = (end - 1) // INTERVAL - start // INTERVAL + 1
    events = db.execute("SELECT ts,detail FROM events WHERE ts>=? AND ts<? ORDER BY ts",
                        (start, end)).fetchall()
    title = "Bilan final" if cumulative else iso(start)[:10]
    rows = [
        f"# CrypTrading · {title}" + (" · provisoire" if ongoing else ""),
        "", f"Simulation uniquement · {iso(start)} au {iso(end)} (fin exclue).",
        "", *feeds.note(folder, end), f"Contrôles effectués {count}/{slots} · cours et valorisations frais {fresh or 0}/{slots}"
            f" · filtre d’actualités disponible {healthy or 0}/{slots}.",
        "", "| Variante | Valeur € | Variation nette | Recul maximal | Positions | Dernier relevé UTC | Frais € | Achats | Ventes | Achats filtrés | Décisions |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *(performance(folder, name, start, end, cumulative) for name in VARIANTS),
        "", "Les variations utilisent les dernières valorisations observées, positions ouvertes incluses. "
        "Les frais de sortie futurs sont exclus. Un tiret indique une valorisation manquante. "
        "Les contrôles sont regroupés par tranche de 15 secondes. Les périodes sans cours "
        "peuvent masquer un passage sous un stop. Aucun ordre n’est reconstitué.",
        "", "## Incidents et reprises", "",
        *(f"- {iso(ts)} · {detail}" for ts, detail in events),
    ]
    if not events:
        rows.append("Aucun changement d’alerte enregistré.")
    if count < slots:
        rows.append(f"\n{slots-count} tranche{'s' if slots-count > 1 else ''} sans contrôle.")
    dest = folder / "bilans"
    dest.mkdir(exist_ok=True)
    filename = "final" if cumulative else title
    write(dest / f"{filename}.md", "\n".join(rows) + "\n")


def publish(folder, db, plan, now, *, force=False):
    """Rattraper les journées hors ligne, même si le serveur redémarre après l'échéance."""
    end = end_time(folder, plan)
    # Les observations sont à la seconde. Un arrêt manuel peut suivre un dernier
    # relevé dans la même seconde. L'échéance programmée reste strictement exclue.
    limit = min(manifest(folder)["end"], end + 1)
    until = min(now + 1, limit)
    start = plan["start"]
    previous = {day: (ts, closed) for day, ts, closed in db.execute("SELECT * FROM reports")}
    while start < until:
        boundary = (start // DAY + 1) * DAY
        day = iso(start)[:10]
        target = folder / "bilans" / (day + ".md")
        ongoing = now < min(boundary, end)
        ts, closed = previous.get(day, (0, False))
        if force or not target.exists() or (not closed and (not ongoing or now - ts >= 60)):
            report(folder, db, start, min(boundary, until), ongoing=ongoing)
            with db:
                db.execute("INSERT OR REPLACE INTO reports VALUES (?,?,?)", (day, now, not ongoing))
        start = boundary
    if now >= end:
        report(folder, db, plan["start"], limit, cumulative=True)
    last = db.execute("SELECT ts,issues,fresh,healthy FROM checks ORDER BY slot DESC LIMIT 1").fetchone()
    events = db.execute("SELECT ts,detail FROM events ORDER BY rowid DESC LIMIT 10").fetchall()
    write(folder / "etat.json", encode(dict(ready=bool(last and last[2] and last[3]),
                                            checked=last[0] if last else None,
                                            issues=json.loads(last[1]) if last else [], events=events)))
