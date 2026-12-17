"""Modèle local de hausse à 24 heures et filtre des entrées proposées."""

import json
import math
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from .backtest import stamp
from .openrouter_provider import free_model
from .engine import PAIRS
from .strategy import HOUR

ROOT = Path("data/ai")
HORIZON = 24
VERSION = "logit-24h-v1"
FEATURES = ("eth", "tendance_4h", "tendance_1h", "distance_12h",
            "distance_haut", "distance_bas", "rsi", "amplitude")


@dataclass(frozen=True)
class Options:
    recent_start: int
    recent_end: int
    margin: float
    model: str
    feeds: tuple
    poll: int
    stale: int
    window: int
    provider: str = "ollama"
    symbols: tuple = ()

    @property
    def cache_key(self):
        if self.symbols:
            from .feeds import VERSION
            return "::".join((self.provider, self.model, VERSION, ",".join(self.symbols)))
        return self.model if self.provider == "ollama" else self.provider + "::" + self.model

    def identity(self):
        # Préserver les empreintes des portefeuilles Ollama déjà en cours.
        values = asdict(self)
        if not self.symbols:
            del values["symbols"]
        if self.provider == "ollama":
            del values["provider"]
        return values

    def save(self, path):
        from datetime import UTC, datetime
        day = lambda t: datetime.fromtimestamp(t, UTC).date().isoformat()
        path.write_text(f"""recent_start = {day(self.recent_start)}
recent_end = {day(self.recent_end)}
min_edge_pct = {self.margin}
[news]
provider = "{self.provider}"
model = {json.dumps(self.model)}
feeds = {json.dumps(self.feeds)}
poll_seconds = {self.poll}
max_age_seconds = {self.stale}
window_seconds = {self.window}
""")

    @classmethod
    def load(cls, path, provider=None):
        with path.open("rb") as f:
            cfg = tomllib.load(f)
        news = cfg["news"]
        provider = provider or news.get("provider", "ollama")
        models = news.get("models", {news.get("provider", "ollama"): news.get("model")})
        if provider not in ("ollama", "openai", "openrouter") or not models.get(provider):
            raise ValueError("Fournisseur ou modèle IA non configuré")
        opt = cls(stamp(cfg["recent_start"]), stamp(cfg["recent_end"]),
                  float(cfg["min_edge_pct"]), models[provider], tuple(news["feeds"]),
                  news["poll_seconds"], news["max_age_seconds"], news["window_seconds"], provider)
        if not (opt.recent_start < opt.recent_end and 0 <= opt.margin <= 100
                and all(type(v) is int for v in (opt.poll, opt.stale, opt.window))
                and 60 <= opt.poll < opt.stale <= opt.window <= 86400
                and opt.feeds and len(set(opt.feeds)) == len(opt.feeds)
                and all(urlsplit(s).scheme == "https" and urlsplit(s).hostname for s in opt.feeds)
                and isinstance(opt.model, str) and opt.model.strip() and "::" not in opt.model
                and (provider != "openrouter" or free_model(opt.model))
                and (provider != "ollama" or "cloud" not in opt.model.lower())):
            raise ValueError("Configuration IA incohérente")
        return opt


def vector(pair, f):
    return [float(pair.split("/")[0] == "ETH"), float(f.fast4 / f.slow4 - 1),
            float(f.fast / f.slow - 1), float(f.close / f.fast - 1),
            float(f.close / f.ceiling - 1), float(f.close / f.floor - 1),
            float(f.rsi / 100), float((f.ceiling - f.floor) / f.close)]


def samples(data, cutoff):
    """Les bougies de la cible doivent être complètes, contiguës et antérieures à la borne."""
    x, y = [], []
    for i in range(len(data) - HORIZON + 1):
        first = data[i]
        if first.ts + HORIZON * HOUR > cutoff:
            break
        if not first.features:
            continue
        path = data[i:i+HORIZON]
        if any(f.ts != first.ts + j * HOUR or len(f.bars) != len(PAIRS)
               for j, f in enumerate(path)):
            continue
        for pair in PAIRS:
            x.append(vector(pair, first.features[pair]))
            y.append(float(100 * (path[-1].bars[pair]["close"] / first.bars[pair]["open"] - 1)))
    if not x:
        raise ValueError("Pas de cible complète à 24 h")
    return np.asarray(x), np.asarray(y)


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


@dataclass(frozen=True)
class Model:
    version: str
    features: list
    start: int
    cutoff: int
    count: int
    center: list
    scale: list
    coef: list
    prior: float
    gain: float
    loss: float

    @classmethod
    def fit(cls, data, cutoff):
        x, returns = samples(data, cutoff)
        return cls.fit_arrays(x, returns, data[0].ts, cutoff)

    @classmethod
    def fit_arrays(cls, x, returns, start, cutoff):
        y = (returns > 0).astype(float)
        if len(y) < 500 or min(y.mean(), 1-y.mean()) < .01:
            raise ValueError("Échantillon insuffisant ou déséquilibré")
        center = x.mean(axis=0)
        scale = np.maximum(x.std(axis=0), 1e-8)
        design = np.column_stack((np.ones(len(x)), (x-center)/scale))
        weights = np.zeros(design.shape[1])
        # Newton régularisé L2, avec constante non pénalisée.
        penalty = np.eye(len(weights)) * 10
        penalty[0, 0] = 0
        for _ in range(30):
            p = sigmoid(design @ weights)
            gradient = design.T @ (p-y) + penalty @ weights
            hessian = design.T @ (design * (p*(1-p))[:, None]) + penalty
            delta = np.linalg.solve(hessian, gradient)
            weights -= delta
            if np.max(np.abs(delta)) < 1e-8:
                break
        else:
            raise ValueError("Pas de convergence de la régression")
        return cls(VERSION, list(FEATURES), start, cutoff, len(y),
                   center.tolist(), scale.tolist(), weights.tolist(), float(y.mean()),
                   float(returns[y == 1].mean()), float(returns[y == 0].mean()))

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, allow_nan=False))
        tmp.replace(path)

    @classmethod
    def load(cls, path):
        model = cls(**json.loads(path.read_text()))
        n = len(FEATURES)
        if not (model.version == VERSION and model.features == list(FEATURES)
                and len(model.coef) == n+1 and len(model.center) == len(model.scale) == n
                and all(math.isfinite(x) for x in [*model.coef, *model.center, *model.scale,
                                                   model.prior, model.gain, model.loss])
                and min(model.scale) > 0 and model.gain > 0 >= model.loss
                and 0 < model.prior < 1 and model.start < model.cutoff):
            raise ValueError("Modèle absent ou incompatible, relancer ai-train")
        return model

    def predict(self, x):
        z = (np.asarray(x) - self.center) / self.scale
        return sigmoid(self.coef[0] + z @ self.coef[1:])

    def score(self, data, end):
        if data[0].ts < self.cutoff:
            raise ValueError("Évaluation dans la fenêtre d'entraînement")
        x, returns = samples(data, end)
        y = (returns > 0).astype(float)
        return dict(n=len(y), brier=float(np.mean((self.predict(x)-y)**2)),
                    constant=float(np.mean((self.prior-y)**2)))


@dataclass(frozen=True)
class Decision:
    probability: float
    edge_pct: float
    allow: bool

    def accepts(self, variant):
        if variant == "direction":
            return self.probability > .5
        if variant in ("coûts", "complet"):
            return self.allow
        if variant in ("référence", "actualités"):
            return True
        raise ValueError(f"Variante inconnue · {variant}")


def decide(model, pair, features, hour, quote, config, margin):
    """Le modèle peut seulement refuser une entrée. Coûts calculés sur l'aller-retour."""
    if hour < model.cutoff:
        raise ValueError("Signal antérieur à la fin de l'entraînement")
    p = float(model.predict(vector(pair, features)))
    gross = p * model.gain + (1 - p) * model.loss
    fee, slip = config.fee_pct / 100, config.slippage_pct / 100
    retained = quote.bid * (1-slip) * (1-fee) / (quote.ask * (1+slip) * (1+fee))
    net = (100 + gross) * float(retained) - 100
    return Decision(p, net, net > margin)
