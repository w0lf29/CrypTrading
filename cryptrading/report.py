"""Rapport local, indépendant d'un navigateur ou d'un service externe."""

from datetime import datetime, timedelta
from math import ceil, floor

LABELS = {"euros": "Euros", "conservation": "Achat-conservation",
          "cassure": "Cassure", "croisement": "Croisement"}
COLORS = ("#64748b", "#087e8b", "#b04e0e", "#6852b8")


def number(x):
    return f"{x:.2f}".replace(".", ",")


def plot(folder, curves, start, capital):
    series = {key: [0.] + [float((v / capital - 1) * 100) for v in curves["normal_" + key]]
              for key in LABELS}
    hours = len(series["euros"]) - 1
    lower = floor(min(map(min, series.values()))) - 1
    upper = ceil(max(map(max, series.values()))) + 1

    def y(value):
        return 95 + (upper - value) * 285 / (upper - lower)

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="440" viewBox="0 0 1000 440">',
           '<rect width="100%" height="100%" fill="#f8fafc" rx="14"/>',
           '<g fill="#203044" font-family="Helvetica, sans-serif" font-size="15">',
           '<text x="32" y="34" font-size="21" font-weight="bold">Rendement net cumulé · coûts normaux</text>']
    for i in range(6):
        x = 82 + i * 172
        day = start + timedelta(hours=hours * i / 5)
        value = upper - (upper - lower) * i / 5
        svg += [f'<text x="{x}" y="412" text-anchor="middle">{day:%d/%m/%y}</text>',
                f'<path d="M82 {y(value)}H942" stroke="#d8e2ed"/>',
                f'<text x="70" y="{y(value)+5}" text-anchor="end">{value:.1f} %</text>']
    for i, (key, values) in enumerate(series.items()):
        x = 82 + 222 * i
        color = COLORS[i]
        # Préserver hauts et bas de chaque groupe d'heures dans l'ordre temporel.
        step = max(1, hours // 800)
        indices = {0, hours}
        for j in range(0, hours, step):
            group = range(j, min(j + step, hours + 1))
            indices.update((min(group, key=values.__getitem__), max(group, key=values.__getitem__)))
        points = " ".join(f"{82+k*860/hours:.2f},{y(values[k]):.2f}" for k in sorted(indices))
        svg += [f'<path d="M{x} 65h22" stroke="{color}" stroke-width="4"/>',
                f'<text x="{x+30}" y="70">{LABELS[key]}</text>',
                f'<polyline points="{points}" stroke="{color}" stroke-width="1.8" fill="none"/>']
    (folder / "courbes.svg").write_text("\n".join(svg + ["</g></svg>"]), encoding="utf-8")


def report(folder, metadata, stats, monthly, curves):
    capital = metadata["config"]["capital"]
    cfg = metadata["config"]
    plan = metadata["plan"]
    start = datetime.fromisoformat(metadata["start"])
    last = datetime.fromisoformat(metadata["end_exclusive"]) - timedelta(days=1)
    plot(folder, curves, start, capital)
    lines = [
        f"# CrypTrading · {'Test final' if folder.name == 'final' else 'Étude'}",
        f"Du {start:%d/%m/%Y} au {last:%d/%m/%Y} inclus, en UTC. "
        f"Capital initial de {capital} € par portefeuille, profil {cfg['profile']}.",
        "![Rendements des quatre portefeuilles](courbes.svg)",
    ]
    for scenario in ("normal", "dégradé"):
        group = [s for s in stats if s["scenario"] == scenario]
        lines.extend(["## Coûts normaux" if scenario == "normal" else "## Coûts dégradés",
                      "| Portefeuille | Solde final | Net | Recul maximal | Pire jour | Frais | Allers-retours | Stops | Exposition moyenne | Temps investi |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for s in group:
            lines.append(f"| {LABELS[s['strategy']]} | {number(s['final_eur'])} € | "
                         f"{number(s['net_pct'])} % | {number(s['drawdown_pct'])} % | "
                         f"{number(s['worst_day_pct'])} % | {number(s['fees_eur'])} € | "
                         f"{s['round_trips']} | {s['stops']} | {number(s['exposure_pct'])} % | "
                         f"{number(s['active_pct'])} % |")
        lines.append("")
        for s in group:
            if s["halt_utc"]:
                lines.append(f"- {LABELS[s['strategy']]} · achats suspendus depuis le "
                             f"{s['halt_utc'][:10]} à {s['halt_utc'][11:16]} UTC après le recul limite.")
        lines.append("")
        hold = next(s for s in group if s["strategy"] == "conservation")
        lines.append("**Comparaison à exposition moyenne égale**")
        for s in group:
            if s["strategy"] in ("cassure", "croisement"):
                ratio = s["exposure_pct"] / hold["exposure_pct"]
                if 0 <= ratio <= 1:
                    lines.append(f"- {LABELS[s['strategy']]} · {number(s['net_pct'])} % contre "
                                 f"{number(hold['net_pct'] * ratio)} % pour le panier ajusté.")
                else:
                    lines.append(f"- {LABELS[s['strategy']]} · comparaison impossible sans levier.")
    lines.extend(["", "## Régimes de marché",
                  "Moyenne des rendements mensuels nets, coûts normaux. Les mois sont classés "
                  "après la simulation selon la variation moyenne de BTC et ETH, avec un seuil "
                  "de ±5 %. Les mois de suspension sont inclus.",
                  "| Régime | Mois | Euros | Achat-conservation | Cassure | Croisement |",
                  "|---|---:|---:|---:|---:|---:|"])
    for regime in ("hausse", "latéral", "baisse"):
        rows = [m for m in monthly if m["regime"] == regime and m["scenario"] == "normal"]
        values = [number(sum(m[k] for m in rows) / len(rows)) + " %" if rows else "—" for k in LABELS]
        lines.append(f"| {regime} | {len(rows)} | " + " | ".join(values) + " |")
    lines.extend(["", "## Hypothèses et limites",
                  f"- Frais de {cfg['fee_pct']} % et glissement de {cfg['slippage_pct']} % par côté. "
                  f"Écart complet de {plan['spread']} %. Le scénario dégradé multiplie le glissement "
                  f"et l’écart par {plan['stress']}. La taille des ordres est recalculée.",
                  "- Le panier passif achète les deux actifs à la première ouverture avec les mêmes "
                  "budgets initiaux de risque. Il conserve les positions sans stop. Toutes les "
                  "positions sont vendues à la dernière clôture, frais inclus.",
                  "- Le panier ajusté est une comparaison descriptive a posteriori. Son rendement "
                  "net est multiplié par le rapport des expositions moyennes des deux portefeuilles. "
                  "Cette approximation ne détermine aucun ordre et ignore les minimums après mise à l’échelle.",
                  "- Le recul est mesuré aux clôtures horaires. L’exposition et le temps investi sont "
                  "échantillonnés après les ordres d’ouverture. Les seuils de suspension ne plafonnent pas les pertes.",
                  f"- {metadata['missing_hours']} heures avec une paire ou plus absente. "
                  f"Signaux bloqués pendant {metadata['blocked_hours']} heures, reprise après 203 heures continues. "
                  "Les stops restent surveillés sur les cotations disponibles.",
                  "- Les prix d’exécution, les frais et les règles de marché sont modélisés. Les bougies "
                  "ne permettent pas de connaître la liquidité ni l’ordre exact des mouvements dans l’heure.",
                  "", "[Bilan](bilan.csv) · [Journal](journal.csv) · [Par mois](mois.csv) · "
                  "[Valeurs horaires](valeurs.csv) · [Paramètres](parametres.json)"])
    (folder / "rapport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
