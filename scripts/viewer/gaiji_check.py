"""Measure the gaiji conversion of the import on every local original that still has its notes (read only).

usage: python scripts/viewer/gaiji_check.py <folder> [...]   (.txt and .zip, utf-8 or cp932) -> JSON on stdout
"""
import difflib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_aozora as fa  # noqa: E402

CODED = re.compile(r"U\+[0-9A-Fa-f]{4,6}|(?<![\d-])[12]-\d{1,2}-\d{1,2}(?![\d-])")


def texts(folders):
    seen = set()
    for folder in folders:
        for p in sorted(Path(folder).rglob("*")):
            if p.suffix == ".zip":
                with zipfile.ZipFile(p) as z:
                    blobs = [z.read(n) for n in z.namelist() if n.endswith(".txt")]
            elif p.suffix == ".txt":
                blobs = [p.read_bytes()]
            else:
                continue
            for b in blobs:
                for enc in ("utf-8", "cp932"):
                    try:
                        t = b.decode(enc)
                    except UnicodeDecodeError:
                        continue
                    if "※［＃" in t and t not in seen:
                        seen.add(t)
                        yield p.name, t
                    break


def check(raw):
    """Counts for one text. `other_changes`: differences from the old output other than the characters put back."""
    notes = len(re.findall(r"※［＃", raw))
    out, st = fa.decode_gaiji(raw)
    marked = fa.clean_aozora_text(fa._GAIJI_NOTE.sub(lambda m: "\ue000" + (fa._gaiji_char(m.group(0)) or fa.GETA) + "\ue001", raw))
    old, new = fa.clean_aozora_text(raw), fa.clean_aozora_text(out)
    without = re.sub("\ue000[^\ue001]*\ue001", "", marked)
    changes = []
    if without != old:
        a, b = old.split("\n"), without.split("\n")
        for tag, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag != "equal":
                for x, y in zip(a[i:j], b[k:m]):
                    changes += [[x[p:q], y[r:s]] for t, p, q, r, s in
                                difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if t != "equal"]
                if j - i != m - k:
                    changes.append(["<lines>", f"{j - i}->{m - k}"])
    return {"notes": notes, "total": st["total"], "decoded": st["decoded"], "unknown": st["unknown"],
            "coded_but_unknown": [n for n in st["unknown"] if CODED.search(n)],
            "left_in_output": new.count("［＃"), "put_back": marked.count("\ue000"),
            "same_otherwise": re.sub("[\ue000\ue001]", "", marked) == new, "other_changes": changes}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [(n, check(t)) for n, t in texts(sys.argv[1:])]
    s = {k: sum(r[k] for _, r in rows) for k in ("notes", "total", "decoded", "left_in_output", "put_back")}
    s |= {"texts": len(rows), "unknown": sum((r["unknown"] for _, r in rows), []),
          "coded_but_unknown": sum((r["coded_but_unknown"] for _, r in rows), []),
          "texts_same_otherwise": sum(not r["other_changes"] and r["same_otherwise"] for _, r in rows),
          "other_changes": [[n, r["other_changes"]] for n, r in rows if r["other_changes"] or not r["same_otherwise"]]}
    print(json.dumps(s, ensure_ascii=False, indent=1))
