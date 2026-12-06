"""Logs del compilador en ``./log``: uno legible por fuente y los JSONL globales.

``log/<fuente>.log`` se sobrescribe en cada compilación y lleva todo lo que
produjo (también los errores de sus ``.libsrx``). ``notes.jsonl`` y
``errors.jsonl`` se acumulan, con la ``unit`` de cada evento. Un solo
flush por compilación.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, List, Optional

from .yaml_config import resolve_path

NOTES_FILE = "notes.jsonl"
ERRORS_FILE = "errors.jsonl"

#: Sufijo del log legible (``test.srcx`` -> ``test.srcx.log``): conserva la
#: extensión para que ``a.srcx`` y ``a.libsrx`` no compartan log.
HUMAN_SUFFIX = ".log"


def human_log_path(config: Optional[dict], source_path: str) -> str:
    """Ruta del log legible de ``source_path``: ``<log_dir>/<fuente>.log``."""
    logging_cfg = (config or {}).get("logging") or {}
    log_dir = resolve_path(config, logging_cfg.get("dir", "./log"))
    return os.path.join(log_dir, os.path.basename(source_path) + HUMAN_SUFFIX)


class CompilerLog:
    """Acumulador de eventos de una compilación; un flush al final.

    ``source_path`` da nombre al log legible y etiqueta los eventos del JSONL;
    sin él solo se emite el JSONL.
    """

    __slots__ = ("log_dir", "enabled", "unit", "_notes", "_errors", "_human")

    def __init__(self, config: Optional[dict] = None, *,
                 source_path: Optional[str] = None) -> None:
        logging_cfg = (config or {}).get("logging") or {}
        self.enabled = bool(logging_cfg.get("enabled", True))
        self.log_dir = resolve_path(config, logging_cfg.get("dir", "./log"))
        self.unit = os.path.basename(source_path) if source_path else None
        self._notes: List[dict] = []
        self._errors: List[dict] = []
        self._human: List[str] = []

    # ------------------------------------------------------------------ #
    # registro de eventos
    # ------------------------------------------------------------------ #
    def note(self, code: str, message: str, *, file: Optional[str] = None,
             line: Optional[int] = None, column: Optional[int] = None,
             **extra: Any) -> None:
        """Registra una NOTA (aviso no-error con recomendación)."""
        event = self._event("note", code, message, file, line, column, extra)
        self._notes.append(event)
        self._human.append(self._human_line("NOTA", event))

    def error(self, err: Any, *, source_file: Optional[str] = None) -> None:
        """Registra un ``CompilerError`` (usa ``to_dict()`` si lo expone)."""
        if hasattr(err, "to_dict"):
            payload = err.to_dict()
        else:  # pragma: no cover - error ajeno a la jerarquía propia
            payload = {"code": "ERR???", "message": str(err)}
        event = self._event(
            "error", payload.get("code", "ERR???"), payload.get("message", ""),
            payload.get("file") or source_file,
            payload.get("line"), payload.get("column"),
            {"phase": payload.get("phase")},
        )
        self._errors.append(event)
        self._human.append(self._human_line("ERROR", event))

    def error_batch(self, errors, *, source_file: Optional[str] = None) -> None:
        for err in errors:
            self.error(err, source_file=source_file)

    # ------------------------------------------------------------------ #
    # volcado (un solo flush por compilación)
    # ------------------------------------------------------------------ #
    def flush(self) -> Optional[str]:
        """Escribe lo acumulado: sobrescribe el log legible y añade a los JSONL.

        Devuelve la ruta del log legible (o el directorio, si no hay unidad), o
        ``None`` si el logging está deshabilitado o no hay nada que escribir.
        """
        if not self.enabled or not (self._notes or self._errors):
            return None
        os.makedirs(self.log_dir, exist_ok=True)

        if self._notes:
            self._append_jsonl(os.path.join(self.log_dir, NOTES_FILE), self._notes)
        if self._errors:
            self._append_jsonl(os.path.join(self.log_dir, ERRORS_FILE), self._errors)

        written = self.log_dir
        if self.unit is not None:
            written = os.path.join(self.log_dir, self.unit + HUMAN_SUFFIX)
            # 'w': el log es el de esta compilación
            with open(written, "w", encoding="utf-8") as fh:
                fh.write(self._header())
                fh.write("\n".join(self._human))
                fh.write("\n")

        self._notes.clear()
        self._errors.clear()
        self._human.clear()
        return written

    def _header(self) -> str:
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return (f"=== suriaX — {self.unit} — {ts} "
                f"({len(self._errors)} errores, {len(self._notes)} notas) ===\n")

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _event(self, kind: str, code: str, message: str, file, line, column,
               extra) -> dict:
        event = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            # la compilación que produjo el evento ('file' puede ser una librería)
            "unit": self.unit,
            "kind": kind,
            "code": code,
            "message": message,
            "file": file,
            "line": line,
            "column": column,
        }
        if extra:
            event.update({k: v for k, v in extra.items() if v is not None})
        return event

    @staticmethod
    def _human_line(tag: str, event: dict) -> str:
        loc = ""
        if event.get("file"):
            loc = f"  ({event['file']}"
            if event.get("line") is not None:
                loc += f":{event['line']}:{event.get('column') or 0}"
            loc += ")"
        return f"[{event['ts']}] {tag} {event['code']}: {event['message']}{loc}"

    @staticmethod
    def _append_jsonl(path: str, events: List[dict]) -> None:
        with open(path, "a", encoding="utf-8") as fh:
            for event in events:
                fh.write(json.dumps(event, ensure_ascii=False) + "\n")


__all__ = [
    "CompilerLog", "human_log_path", "NOTES_FILE", "ERRORS_FILE", "HUMAN_SUFFIX",
]
