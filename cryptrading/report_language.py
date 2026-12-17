"""Localize the server-generated Markdown without changing archived values."""

import re


LABELS = {
    "référence": "reference",
    "direction": "direction",
    "coûts": "costs",
    "actualités": "news",
    "complet": "complete",
}

LINES = {
    "## Incidents et reprises": "## Incidents and recoveries",
    "Aucun changement d’alerte enregistré.": "No alert changes recorded.",
    "| Variante | Valeur € | Variation nette | Recul maximal | Positions | Dernier relevé UTC | Frais € | Achats | Ventes | Achats filtrés | Décisions |":
        "| Strategy | Value € | Net change | Max drawdown | Positions | Last reading UTC | Fees € | Buys | Sells | Blocked buys | Decisions |",
    "Les variations utilisent les dernières valorisations observées, positions ouvertes incluses. "
    "Les frais de sortie futurs sont exclus. Un tiret indique une valorisation manquante. "
    "Les contrôles sont regroupés par tranche de 15 secondes. Les périodes sans cours "
    "peuvent masquer un passage sous un stop. Aucun ordre n’est reconstitué.":
        "Changes use the last observed valuations, including open positions. Future exit fees "
        "are excluded. A dash indicates a missing valuation. Checks are grouped into 15-second "
        "intervals. Gaps in quotes may hide a stop breach. No orders are reconstructed.",
}

ISSUES = {
    "Actualités en attente de classement": "News awaiting classification",
    "Quota quotidien OpenRouter atteint": "OpenRouter daily quota reached",
    "Limitation temporaire OpenRouter": "OpenRouter temporarily rate-limited",
    "Collecte d’actualités périmée": "News collection is stale",
    "Filtre d’actualités indisponible": "News filter unavailable",
    "Cotations ou valorisations périmées": "Stale quotes or valuations",
    "Achats suspendus manuellement": "Buys paused manually",
}


def english_event(detail):
    for source, target in (("Alerte · ", "Alert · "), ("Fin d’alerte · ", "Alert cleared · ")):
        if detail.startswith(source):
            return target + english_event(detail.removeprefix(source))
    label, separator, names = detail.partition(" · ")
    if separator and label in ("Limite de risque atteinte", "Décision horaire en retard"):
        heading = "Risk limit reached" if label.startswith("Limite") else "Hourly decision overdue"
        return heading + separator + ", ".join(LABELS.get(name, name) for name in names.split(", "))
    if match := re.fullmatch(r"Interruption des contrôles pendant (\d+) s", detail):
        return f"Checks interrupted for {match[1]} s"
    return ISSUES.get(detail, detail)


def english_line(line):
    if line in LINES:
        return LINES[line]
    if line.startswith("# CrypTrading · "):
        return line.replace("Bilan final", "Final report").replace(" · provisoire", " · provisional")
    if line.startswith("| "):
        _, label, values = line.split("|", 2)
        return f"| {LABELS.get(label.strip(), label.strip())} |{values}"
    if line.startswith("- ") and " · " in line:
        timestamp, detail = line.split(" · ", 1)
        return timestamp + " · " + english_event(detail)
    if match := re.fullmatch(r"Simulation uniquement · (\S+) au (\S+) \(fin exclue\)\.", line):
        return f"Simulation only · {match[1]} to {match[2]} (end excluded)."
    if match := re.fullmatch(
        r"Contrôles effectués (\S+) · cours et valorisations frais (\S+) "
        r"· filtre d’actualités disponible (\S+)\.", line
    ):
        return (f"Checks completed {match[1]} · fresh quotes and valuations {match[2]}"
                f" · news filter available {match[3]}.")
    if match := re.fullmatch(r"(\d+) tranches? sans contrôle\.", line):
        noun = "interval" if match[1] == "1" else "intervals"
        return f"{match[1]} {noun} without checks."
    if match := re.fullmatch(
        r"Filtre d’actualités (.+) actif depuis le (\S+) UTC\. "
        r"(\d+) actifs couverts par le filtre partagé\. "
        r"Les alertes négatives durent 1, 3 ou 6 heures après publication\.", line
    ):
        return (f"News filter {match[1]} active since {match[2]} UTC. "
                f"The shared filter covers {match[3]} assets. "
                "Negative alerts last 1, 3 or 6 hours after publication.")
    return line


def english_report(markdown):
    return "\n".join(map(english_line, markdown.split("\n")))
