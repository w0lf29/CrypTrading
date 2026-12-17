"""Sources de titres partagées, modifiables sans redémarrage."""
import http.client
import json
import re
import socket
import time
from contextlib import closing
from datetime import datetime
from html.parser import HTMLParser
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from .kraken import TLS

SUGGESTIONS = [
    ("telegram", "binance_announcements", "Binance · annonces", "Maintenance et changements de cotation"),
    ("telegram", "cointelegraph", "Cointelegraph", "Actualité rapide, recoupement avec le flux RSS"),
    ("x", "krakenlistings", "Kraken Listings", "Ajouts de paires sur Kraken"),
    ("x", "krakenfx", "Kraken", "Annonces de la plateforme"),
]
TOKEN = Path("/run/secrets/x_bearer_token")


def token():
    try:
        return TOKEN.read_text().strip()
    except OSError:
        try:
            return Path("data/router/x_bearer_token").read_text().strip()
        except OSError:
            return ""


def inventory(db):
    from .feeds import SOURCES
    result = {url:dict(url=url, name=name, kind=kind, channel="rss", weight=2, enabled=True)
              for url,(name,kind) in SOURCES.items()}
    for channel, handle, name, note in SUGGESTIONS:
        url = address(channel, handle)
        result[url] = dict(url=url,name=name,kind="X" if channel=="x" else "Telegram",
                           channel=channel, weight=1, enabled=False, note=note)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='source_config'").fetchone():
        for url, raw in db.execute("SELECT url,config FROM source_config"):
            if raw:
                result[url] = json.loads(raw)
            else:
                result.pop(url,None)
    return result


def address(channel, value):
    if channel == "rss":
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.netloc != parts.hostname
                or parts.fragment or not value.isascii() or any(c.isspace() for c in value)):
            raise ValueError("Adresse HTTPS publique sans identifiants ni port attendue.")
        return value
    base = "https://x.com/" if channel=="x" else "https://t.me/s/"
    handle = value.removeprefix(base).removeprefix("https://t.me/" if channel=="telegram" else "https://twitter.com/").lstrip("@").rstrip("/")
    if not re.fullmatch(r"[a-zA-Z0-9_]{1,32}",handle) or (channel=="x" and len(handle)>15):
        raise ValueError("Nom de compte invalide.")
    return base + handle.lower()


def save(db, req):
    from .feeds import SOURCES
    url = address(req.channel, req.url.strip())
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS source_config(url TEXT PRIMARY KEY,config TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS source_changes(ts INTEGER,url TEXT,config TEXT)""")
        db.execute("BEGIN IMMEDIATE")
        all_sources = inventory(db)
        old = all_sources.get(url)
        if not old and len(all_sources)>=40:
            raise ValueError("Limite de 40 sources atteinte.")
        if old and old["channel"]!=req.channel:
            raise ValueError("Type de source incompatible.")
        if not old and req.action!="add":
            raise ValueError("Source inconnue.")
        if old and req.action=="add":
            raise ValueError("Source déjà présente.")
        item = old or dict(url=url, name=req.name.strip() or url.split("/")[-1] or urlsplit(url).hostname,
                           channel=req.channel,kind=SOURCES.get(url,("",dict(rss="RSS",telegram="Telegram",x="X")[req.channel]))[1])
        item.update(weight=req.weight, enabled=req.enabled)
        if req.channel=="x" and req.enabled and req.action!="delete" and not token():
            raise ValueError("Jeton API X absent du serveur.")
        if not any(x["enabled"] and x["weight"]>1 for key,x in all_sources.items() if key!=url) and (
                req.action=="delete" or not req.enabled or req.weight==1):
            raise ValueError("Conserve au moins une source active avec alertes.")
        raw = None if req.action=="delete" else json.dumps(item)
        db.execute("INSERT OR REPLACE INTO source_config VALUES(?,?)",(url,raw))
        db.execute("INSERT INTO source_changes VALUES(?,?,?)",(int(time.time()),url,raw))


def public_get(url, headers=None):
    """Résolution unique, IP publique vérifiée et TLS pour le nom d'origine, sans redirection."""
    parts = urlsplit(address("rss",url))
    host = parts.hostname
    ips = [x[4][0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)]
    if not ips or any(not ip_address(ip).is_global or ip_address(ip).is_multicast for ip in ips):
        raise ValueError("Adresse non publique")
    target = (parts.path or "/") + ("?"+parts.query if parts.query else "")
    with closing(http.client.HTTPSConnection(host,timeout=8,context=TLS)) as conn:
        with closing(socket.create_connection((ips[0],443),timeout=8)) as sock:
            conn.sock = TLS.wrap_socket(sock,server_hostname=host)
            conn.request("GET",target,headers={"User-Agent":"CrypTrading/0.5",**(headers or {})})
            response = conn.getresponse()
            if response.status!=200:
                raise ValueError(f"HTTP {response.status}")
            raw=response.read(8388609)
            if len(raw)>8388608:
                raise ValueError("Source trop volumineuse")
            return raw


class Telegram(HTMLParser):
    def __init__(self, handle):
        super().__init__()
        self.handle=handle
        self.items=[]
        self.link=None
        self.depth=0

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        post=attrs.get("data-post","")
        if post and re.fullmatch(re.escape(self.handle)+r"/[0-9]+",post,re.I):
            self.link="https://t.me/"+post
            self.text=[]
            self.depth=0
        if not self.link:
            return
        if tag=="div" and (self.depth or "tgme_widget_message_text" in attrs.get("class","").split()):
            self.depth+=1
        if tag=="br" and self.depth:
            self.text.append(" ")
        if tag=="time" and "datetime" in attrs:
            dt=datetime.fromisoformat(attrs["datetime"])
            title=" ".join("".join(self.text).split())[:500]
            if title and dt.tzinfo:
                self.items.append((int(dt.timestamp()),title,self.link))
            self.link=None

    def handle_data(self,data):
        if self.depth and self.link:
            self.text.append(data)

    def handle_endtag(self,tag):
        if tag=="div" and self.depth:
            self.depth-=1


def fetch(item):
    from .news import parse_feed
    url=item["url"]
    handle=url.split("/")[-1]
    if item["channel"]=="telegram":
        parser=Telegram(handle)
        parser.feed(public_get(url).decode("utf-8"))
        if not parser.items:
            raise ValueError("Chaîne publique sans messages lisibles")
        return parser.items
    if item["channel"]=="x":
        key=token()
        if not key:
            raise ValueError("Jeton X absent")
        query=urlencode({"query":f"from:{handle} -is:retweet -is:reply","tweet.fields":"created_at","max_results":10})
        data=json.loads(public_get("https://api.x.com/2/tweets/search/recent?"+query,{"Authorization":"Bearer "+key}))
        if data.get("errors"):
            raise ValueError("Lecture X impossible")
        return [(int(datetime.fromisoformat(x["created_at"]).timestamp())," ".join(x["text"].split())[:500],
                 url+"/status/"+x["id"]) for x in data.get("data",[])]
    return parse_feed(public_get(url))


def active(db, options):
    if not options.symbols:
        return {url:{"weight":2} for url in options.feeds}
    return {k:v for k,v in inventory(db).items() if v["enabled"]}


def duplicate(title, recent):
    from .feeds import normalized
    words=set(normalized(title).split())
    if len(words)<8:
        return False
    return any(len(words & other)>=.90*len(words | other) for other in recent)
