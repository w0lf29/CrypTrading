"""Comparer le filtre ML à la stratégie d'origine, hors des données d'apprentissage."""

import csv
import json
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

from .backtest import frames, iso, metrics, simulate, write_csv
from .ml import ROOT, Model, decide
from .strategy import STRATEGIES


def train(plan):
    data = frames(Path("data/archive"), plan.start, plan.split)
    model = Model.fit(data, plan.split)
    model.save(ROOT / "model.json")
    print(f"{model.version} · {model.count} observations · {iso(model.cutoff)} exclu")


def closed_trades(events):
    entries = {}
    trades = {}
    for ts, pair, side, _, qty, price, fee, *_ in events:
        amount = float(qty) * float(price)
        if side == "achat":
            entries[pair] = ts, amount + float(fee)
        elif side == "vente":
            start, paid = entries.pop(pair)
            trades[start, pair] = amount - float(fee) - paid
    return trades


def compare(model, data, config, rules, spread, strategy, margin):
    baseline = simulate(data, config, rules, spread, strategy)
    trades = closed_trades(baseline.events)
    rows = [dict(variant="référence", **metrics(data, baseline, config.capital),
                 filtered=0, missed_wins=0, avoided_losses=0)]
    audit = []
    for label in ("direction", "coûts"):
        decisions = {}

        def check(frame, pair, quote):
            decision = decide(model, pair, frame.features[pair], frame.ts, quote, config, margin)
            decisions[frame.ts, pair] = decision
            return decision.accepts(label)

        filtered = simulate(data, config, rules, spread, strategy, entry_filter=check)
        skipped = [k for k, d in decisions.items() if not d.accepts(label)]
        missed = [trades[k] for k in skipped if k in trades]
        rows.append(dict(variant=label, **metrics(data, filtered, config.capital),
                         filtered=len(skipped), missed_wins=sum(v > 0 for v in missed),
                         avoided_losses=sum(v < 0 for v in missed)))
        audit.extend(dict(utc=iso(ts), pair=p, strategy=strategy, variant=label,
                          probability=d.probability, edge_pct=d.edge_pct, allow=d.accepts(label),
                          reference_net_eur=trades.get((ts, p))) for (ts, p), d in decisions.items())
    return rows, audit


def evaluate_ai(config, options, plan):
    model = Model.load(ROOT / "model.json")
    if (model.start != plan.start or model.cutoff != plan.split or options.recent_start < plan.end
            or options.recent_end > int(datetime.now(UTC).timestamp())):
        raise ValueError("Périodes incompatibles avec le modèle ou le plan")
    lines = ["# Évaluation du filtre statistique", "",
             f"Apprentissage sur {model.count} observations, du {iso(model.start)[:10]} au "
             f"{iso(model.cutoff)[:10]} exclu. Seuil net strictement supérieur à {options.margin} %.",
             "La variante coûts exige une marge nette estimée après frais, écart et glissement. "
             "La variante direction retient les probabilités de hausse supérieures à 50 %. "
             "Cette seconde comparaison exploratoire a été ajoutée après observation des résultats "
             "du filtre de coûts.", "",
             "Les actualités sont évaluées en direct uniquement. Les résultats passés "
             "ne constituent pas une estimation garantie des gains futurs.", ""]
    stats, audit = [], []
    for period, root, start, end in [
        ("Historique déjà étudié", "archive", plan.split, plan.end),
        ("Fenêtre récente", "history", options.recent_start, options.recent_end),
    ]:
        data = frames(Path("data") / root, start, end)
        score = model.score(data, end)
        lines.extend([f"## {period} · {iso(start)[:10]} au {iso(end)[:10]} exclu", "",
                      f"Score de Brier sur {score['n']} prévisions à 24 h, plus faible si meilleur. "
                      f"Modèle {score['brier']:.5f}, fréquence constante d’apprentissage {score['constant']:.5f}.",
                      "", "| Coûts | Stratégie | Variante | Net | Recul maximal | Frais | Allers-retours | Gains manqués | Pertes évitées |",
                      "|---|---|---|---:|---:|---:|---:|---:|---:|"])
        for scenario, factor in (("normaux", 1), ("dégradés", plan.stress)):
            cfg = replace(config, slippage_pct=config.slippage_pct * factor)
            if cfg.slippage_pct >= 100:
                raise ValueError("Glissement dégradé excessif")
            for strategy in STRATEGIES:
                rows, decisions = compare(model, data, cfg, plan.rules, plan.spread*factor,
                                          strategy, options.margin)
                for r in rows:
                    stats.append(dict(period=period, scenario=scenario, **r))
                    lines.append(f"| {scenario} | {strategy} | {r['variant']} | "
                                 f"{r['net_pct']:+.3f} % | {r['drawdown_pct']:.2f} % | "
                                 f"{r['fees_eur']:.2f} € | {r['round_trips']} | "
                                 f"{r['missed_wins']} | {r['avoided_losses']} |")
                audit.extend(dict(period=period, scenario=scenario, **d) for d in decisions)
        lines.append("")
    lines.extend(["Un résultat sans transaction correspond à une conservation en euros. "
                  "Le bilan compare les gains et pertes des achats refusés à ceux des opérations "
                  "effectivement ouvertes par la référence sur la même paire à la même heure. "
                  "Les deux trajectoires de portefeuille peuvent ensuite diverger.",
                  "", "Les fenêtres de 24 h se recouvrent. Les observations ne sont donc pas indépendantes. "
                  "La marge estimée utilise les amplitudes moyennes des hausses et baisses d’apprentissage, "
                  "sans connaître la sortie réelle de la stratégie ni le déclenchement éventuel d’un stop.",
                  "", "[Bilan](bilan.csv) · [Décisions](decisions.csv) · [Paramètres](evaluation.json)"])
    write_csv(ROOT / "bilan.csv", stats)
    with (ROOT / "decisions.csv").open("w", newline="") as file:
        fields = ["period", "scenario", "utc", "pair", "strategy", "variant",
                  "probability", "edge_pct", "allow", "reference_net_eur"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(audit)
    (ROOT / "evaluation.json").write_text(json.dumps(dict(model=asdict(model), config=asdict(config),
        plan=asdict(plan), options=asdict(options)), default=str, indent=2))
    (ROOT / "rapport.md").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))
