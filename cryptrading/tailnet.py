"""Accès privé du tableau de bord depuis les appareils du même compte."""

import json
import os
import subprocess
import time
from ipaddress import ip_address, ip_network
from pathlib import Path
from threading import Lock


MAC_CLI = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
TAILSCALE_IPV4 = ip_network("100.64.0.0/10")


def status():
    cli = MAC_CLI if MAC_CLI.is_file() else "tailscale"
    try:
        # L'application macOS doit aussi fonctionner en mode CLI sous launchd.
        result = subprocess.run([cli, "status", "--json"], capture_output=True,
                                env={**os.environ, "TAILSCALE_BE_CLI": "1"},
                                check=True, timeout=5)
        info = json.loads(result.stdout)
        node = info["Self"]
        if info["BackendState"] != "Running" or not node["UserID"] or node.get("Tags"):
            raise ValueError
        return info
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Tailscale indisponible ou appareil sans compte utilisateur. {exc}") from exc


class Tailnet:
    def __init__(self, port):
        node = status()["Self"]
        self.owner = node["UserID"]
        self.ip = next((addr for addr in node["TailscaleIPs"]
                        if ip_address(addr) in TAILSCALE_IPV4), None)
        if not self.ip:
            raise ValueError("Adresse IPv4 Tailscale introuvable.")
        self.hosts = {f"{self.ip}:{port}"}
        name = node["DNSName"].rstrip(".").lower()
        if name:
            self.hosts.update({f"{name}:{port}", f"{name.split('.')[0]}:{port}"})
        self.lock = Lock()
        self.expires = 0
        self.clients = set()

    def devices(self):
        info = status()
        node = info["Self"]
        if node["UserID"] != self.owner or self.ip not in node["TailscaleIPs"]:
            return set()
        return {self.ip} | {ip for device in info["Peer"].values()
                            if device.get("UserID") == self.owner and not device.get("Tags")
                            for ip in device["TailscaleIPs"]}

    def allows(self, client):
        # Le navigateur interroge plusieurs API à la fois. Ne pas lancer un
        # processus par requête, ni réutiliser une liste expirée en cas d'erreur.
        with self.lock:
            if time.monotonic() >= self.expires:
                try:
                    self.clients = self.devices()
                except (ValueError, KeyError, TypeError, AttributeError):
                    self.clients = set()
                self.expires = time.monotonic() + (30 if self.clients else 5)
            return client in self.clients
