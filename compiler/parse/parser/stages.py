"""La directiva #test <fase> y --emit-stage: correr una fase y volcarla."""

from __future__ import annotations

import sys
from compiler.syntax.t_types import TokenType
from typing import Optional
from ..typed_ast import resolve_types


class StagesMixin:
    """La tabla ``_TEST_TARGETS`` de fases volcables y cómo se piden."""

    __slots__ = ()

    def consume_test_directive(self) -> Optional[str]:
        """Consume ``#test <objetivo>`` al inicio del flujo y devuelve el objetivo.

        Solo consume, sin volcar nada: así quien solo quiere analizar el
        archivo (el canal de diagnósticos) salta la directiva. Devuelve el
        objetivo tal cual se escribió, o ``None``.
        """
        tok = self.cursor.peek()
        if tok.type is not TokenType.DIRECTIVE or tok.value != "test":
            return None

        # sin objetivo, '#test' no es una directiva de prueba: el flujo queda
        # intacto para que el parser lo reporte
        target = self.cursor.peek(1)
        if target.type is not TokenType.IDENTIFIER:
            return None

        self.cursor.advance()  # '#test'
        self.cursor.advance()  # el objetivo
        return target.lexeme

    def run_test_directive(self, *, source_path: Optional[str] = None) -> Optional[str]:
        """Detecta y ejecuta ``#test <objetivo>`` al inicio del flujo.

        Devuelve el objetivo ejecutado, ``"unknown"`` si no existe, o ``None``
        si el flujo no empieza por ``#test``. ``source_path`` ancla la
        resolución de librerías.
        """
        target = self.consume_test_directive()
        if target is None:
            return None

        # sin distinguir mayúsculas; cada fase corre sus prerrequisitos. Un
        # objetivo desconocido se reporta con la lista, no como un PAR003
        handler = self._TEST_TARGETS.get(target.lower())
        if handler is None:
            available = ", ".join(sorted(self._TEST_TARGETS))
            print(f"=== #test {target} — objetivo desconocido ===",
                  file=sys.stderr)
            print(f"  fases disponibles: {available}", file=sys.stderr)
            return "unknown"
        return handler(self, source_path)

    def _run_test_lexer(self, source_path: Optional[str]) -> str:
        self._dump_tokens()
        return "lexer"

    def _run_test_parser(self, source_path: Optional[str]) -> str:
        self._dump_json("parser", self.parse())
        return "parser"

    def _run_test_ast(self, source_path: Optional[str]) -> str:
        program = self.parse()
        resolve_types(program)
        self._dump_json("ast", program)
        return "ast"

    def _run_test_sem(self, source_path: Optional[str]) -> str:
        program = self.parse()
        resolve_types(program)
        from compiler.sema import analyze  # diferido: el parser no depende de sema al cargar
        table, sem_errors = analyze(program, source_path=source_path)
        self._dump_sem(table, sem_errors)
        return "sem"

    def _run_test_hir(self, source_path: Optional[str]) -> str:
        program = self.parse()
        resolve_types(program)
        from compiler.sema import analyze  # import diferido, ver docstring del modulo
        table, sem_errors = analyze(program, source_path=source_path)
        self._dump_hir(program, table, sem_errors, source_path=source_path)
        return "hir"

    def _run_test_desugar(self, source_path: Optional[str]) -> str:
        """El HIR legible con cada construcción que salió de un azúcar marcada y su línea de fuente."""
        program = self.parse()
        resolve_types(program)
        from compiler.sema import analyze  # import diferido, ver docstring del modulo
        table, sem_errors = analyze(program, source_path=source_path)
        if self.ctx.errors or sem_errors:
            print("=== #test desugar — NO emitido: hay errores previos ===")
            for err in (*self.ctx.errors, *sem_errors):
                print(f"  {err.code}: {err.message}  ({err.loc})")
            return "desugar"
        fuente = self.fuente
        if fuente is None and source_path:
            try:
                with open(source_path, encoding="utf-8") as fh:
                    fuente = fh.read()
            except OSError:
                fuente = None
        from compiler.hir.desugar import render  # import diferido (protobuf)
        texto, errores = render(program, table, source_file=source_path or "",
                               source=fuente)
        if texto is None:
            print(f"=== #test desugar — NO emitido ({len(errores)} errores) ===")
            for err in errores:
                print(f"  {err.code}: {err.message}  ({err.loc})")
            return "desugar"
        print(texto)
        return "desugar"

    def run_stage(self, name: str, *, source_path: Optional[str] = None) -> Optional[str]:
        """Ejecuta el volcado de una fase pedida desde fuera (``--emit-stage``); ``None`` si no existe."""
        handler = self._TEST_TARGETS.get(name.lower())
        if handler is None:
            return None
        return handler(self, source_path)

    @classmethod
    def available_stages(cls) -> list:
        """Nombres de fase que ``run_stage`` acepta, en orden de pipeline."""
        return list(cls._TEST_TARGETS)

    _TEST_TARGETS = {
        "lexer": _run_test_lexer,
        "parser": _run_test_parser,
        "ast": _run_test_ast,
        "sem": _run_test_sem,
        "hir": _run_test_hir,
        "desugar": _run_test_desugar,
    }
