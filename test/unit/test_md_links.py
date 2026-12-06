"""Todo enlace relativo de un ``.md`` versionado lleva a un archivo o carpeta que existe."""

from __future__ import annotations

import os
import re
import subprocess

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_LINK = re.compile(r"\[(?:!\[[^\]]*\]\([^)\s]*\)|[^\]])*\]\(([^)\s]+)\)")
_FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
_CODE = re.compile(r"`[^`\n]*`")
_EXTERNAL = ("http://", "https://", "mailto:", "#")


def _tracked() -> set:
    """Archivos versionados (y sin borrar) y todas sus carpetas: lo que GitHub muestra."""
    proc = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                          cwd=_REPO, capture_output=True, text=True, encoding="utf-8", check=True)
    out = set()
    for path in proc.stdout.splitlines():
        if not os.path.isfile(os.path.join(_REPO, path)):
            continue
        out.add(path)
        while "/" in path:
            path = path.rsplit("/", 1)[0]
            out.add(path)
    return out


_TRACKED = _tracked()


def _md_files() -> list:
    return sorted(p for p in _TRACKED if p.endswith(".md"))


def _exists(base: str, path: str) -> bool:
    rel = os.path.relpath(os.path.normpath(os.path.join(base, path)), _REPO).replace(os.sep, "/")
    return rel in _TRACKED


def _broken(rel: str) -> list:
    with open(os.path.join(_REPO, rel), encoding="utf-8") as fh:
        text = _CODE.sub("", _FENCE.sub("", fh.read()))
    out = []
    base = os.path.dirname(os.path.join(_REPO, rel))
    for target in _LINK.findall(text):
        if target.startswith(_EXTERNAL):
            continue
        path = target.split("#", 1)[0]
        if path and not _exists(base, path):
            out.append(target)
    return out


def test_los_enlaces_relativos_de_los_md_existen():
    rotos = {rel: links for rel in _md_files() if (links := _broken(rel))}
    detalle = "\n".join(f"  {rel}: {', '.join(links)}" for rel, links in sorted(rotos.items()))
    assert not rotos, f"enlaces rotos en {len(rotos)} archivos:\n{detalle}"
