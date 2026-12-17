"""Client Responses pour un seul titre public, sans accès aux portefeuilles."""
import http.client
import json
import os
from pathlib import Path
from contextlib import closing

from .kraken import TLS


def api_key():
    path = os.getenv("OPENAI_API_KEY_FILE")
    try:
        key = (Path(path).read_text() if path else os.getenv("OPENAI_API_KEY", "")).strip()
    except (OSError, UnicodeError):
        return ""
    return key if key.isascii() and key.isprintable() and " " not in key else ""


def classify(title, model, instructions, schema):
    key = api_key()
    if not key:
        raise ValueError("Clé API OpenAI absente ou illisible")
    body = dict(model=model, instructions=instructions, store=False,
                input=json.dumps({"headline": title}), max_output_tokens=512,
                text={"format": dict(type="json_schema", name="headline",
                                     strict=True, schema=schema)})
    try:
        with closing(http.client.HTTPSConnection("api.openai.com", timeout=60, context=TLS)) as conn:
            conn.request("POST", "/v1/responses", json.dumps(body),
                         {"Content-Type": "application/json", "Authorization": "Bearer " + key})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"OpenAI · HTTP {response.status}")
            data = json.loads(response.read(1024 * 1024))
        messages = [m for m in data["output"] if m["type"] == "message"]
        if data["status"] == "completed" and len(messages) == 1:
            content = messages[0]["content"]
            if len(content) == 1 and content[0]["type"] == "output_text":
                return json.loads(content[0]["text"])
    except (OSError, http.client.HTTPException, KeyError, TypeError, json.JSONDecodeError):
        raise ValueError("OpenAI indisponible ou réponse illisible") from None
    raise ValueError("Classification OpenAI refusée ou incomplète")
