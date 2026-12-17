"""Importer seulement les deux séries horaires du ZIP multipartie public Kraken."""

import csv
import io
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from cryptrading.engine import PAIRS
from cryptrading.kraken import TLS, archive, candle

BASE = "https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_Full.zip.part"


class Parts(io.RawIOBase):
    """Vue à accès aléatoire sur les cinq parties, sans stocker le ZIP complet."""

    def __init__(self):
        self.parts = []
        self.length = self.offset = 0
        for index in range(5):
            url = BASE + f"{index:02}"
            with urlopen(Request(url, method="HEAD", headers={"User-Agent": "CrypTrading/0.2"}), timeout=25, context=TLS) as resp:
                size = int(resp.headers["Content-Length"])
                self.parts.append((url, self.length, size, resp.headers.get("ETag")))
                self.length += size

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, offset, whence=0):
        pos = (0, self.offset, self.length)[whence] + offset
        if pos < 0:
            raise OSError("Position ZIP incorrecte")
        self.offset = pos
        return pos

    def readinto(self, buf):
        for url, start, size, etag in self.parts:
            i = self.offset - start
            if 0 <= i < size:
                n = min(len(buf), size - i)
                headers = {"User-Agent": "CrypTrading/0.2", "Range": f"bytes={i}-{i+n-1}"}
                with urlopen(Request(url, headers=headers), timeout=45, context=TLS) as resp:
                    if (resp.status != 206 or resp.headers.get("ETag") != etag or
                            resp.headers.get("Content-Range") != f"bytes {i}-{i+n-1}/{size}"):
                        raise OSError("Lecture partielle indisponible ou archive modifiée")
                    data = resp.read(n)
                    if len(data) != n:
                        raise OSError("Fragment incomplet")
                    buf[:n] = data
                    self.offset += n
                    return n
        return 0


def main():
    root = Path("data/archive")
    with io.BufferedReader(Parts(), buffer_size=512 * 1024) as stream, ZipFile(stream) as z:
        for pair, code in PAIRS.items():
            pattern = rf"(?:.*/)?(?:{code}|{pair.replace('/', '')})_60\.csv"
            names = [name for name in z.namelist() if re.fullmatch(pattern, name, re.I)]
            if len(names) != 1:
                examples = [x for x in z.namelist() if "ETHEUR" in x or "XBTEUR" in x]
                sys.exit(f"{pair} introuvable ou ambigu · {examples[:15]}")
            info = z.getinfo(names[0])
            if info.file_size > 64 * 1024 * 1024:
                raise ValueError("CSV trop volumineux")
            with z.open(info) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig") as file:
                rows = [candle(row, 60) for row in csv.reader(file) if row]
            now = int(time.time())
            count, gaps = archive(root, pair, 60, (r for r in rows if r["timestamp"] + 3600 <= now))
            print(f"{info.filename} · CRC {info.CRC:08x} · {count} heures · {gaps} absentes")


if __name__ == "__main__":
    main()
