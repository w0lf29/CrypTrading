"""Créer une archive des sources publiques depuis un inventaire explicite."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    ".": """.dockerignore .gitignore Dockerfile AGENTS.md compose.simple.yaml LICENSE README.md PRODUCT.md DESIGN.md pyproject.toml uv.lock
        ai.toml ai.homelab.toml config.toml compose.yaml compose.homelab.yaml
        compose.multi.yaml compose.npm.yaml compose.ollama.yaml compose.openai.yaml compose.x.yaml""",
    "cryptrading": """__init__.py __main__.py bridge.py campaign.py dashboard.py
        engine.py timeutils.py training.py experiment.py feeds.py insights.py kraken.py ml.py monitor.py
        multi.py news.py notifications.py openai_provider.py openrouter_provider.py report_language.py sources.py
        strategy.py tailnet.py universe.py""",
    "cryptrading/static": """app.css app.js apple-touch-icon.png favicon-32.png favicon.ico
        index.html newsreader-LICENSE.txt fragment-LICENSE.txt
        newsreader-latin-wght-normal.woff2 fragment-mono-latin-400-normal.woff2 inter-LICENSE.txt inter-latin-wght-normal.woff2 logo.svg""",
    "dashboard": """app.jsx Guide.jsx preferences.js en.json package.json package-lock.json
        theme.css edition.css test-insights.cjs test-navigation.cjs test-rename.cjs test-session.cjs test-notifications.cjs test-settings.cjs""",
    "docs": "guide.fr.md guide.en.md installation.md docker.md",
    "docs/images": "tableau-de-bord-ordinateur.png tableau-de-bord-mobile.png",
    "examples": "demo.jsonl",
    "scripts": "activate_feeds.py container.py initialize.py kraken_archive.py export_public.py",
    "tests": """__init__.py prudent.toml test_ai.py test_strategy.py markets.py test_bridge.py
        test_campaign.py test_dashboard.py test_engine.py test_feeds.py test_insights.py
        test_kraken.py test_multi.py test_openrouter.py test_providers.py""",
}


def export():
    output = ROOT / "dist/CrypTrading-source.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w") as archive:
        for folder, files in FILES.items():
            for name in files.split():
                path = ROOT / folder / name
                if path.resolve() != path or not path.is_file():
                    raise ValueError(f"Fichier manquant ou lien symbolique · {path}")
                entry = ZipInfo(path.relative_to(ROOT).as_posix())
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
    print(output)


if __name__ == "__main__":
    export()
