"""Initialiser un volume Docker neuf sans recopier de portefeuille ni de clé."""
import os
import shutil
import sys
from pathlib import Path

data = Path("/app/data")
for relative in ("ai/model.json", "history/XBTEUR_60.parquet", "history/ETHEUR_60.parquet"):
    src, dest = Path("/seed") / relative, data / relative
    if src.is_file() and not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(f".{os.getpid()}.tmp")
        shutil.copyfile(src, tmp)
        try:
            os.link(tmp, dest)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
os.execvp(sys.argv[1], sys.argv[1:])
