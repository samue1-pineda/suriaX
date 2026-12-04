"""Volcados opcionales del frontend: AST-tipado (JSON) y tabla de símbolos
(UML/Mermaid)."""

from __future__ import annotations

import os

from ..tooling_bridge import compilerconfig


class DumpStages:
    """Lo que se escribe a disco solo si se pide, sin cambiar la compilación."""

    __slots__ = ()

    def _dump_frontend(self) -> None:
        self.phase.current = "volcados"
        self._dump_ast_json()
        self._dump_symbols()

    def _dump_ast_json(self) -> None:
        # volcado opcional del AST-tipado (ya anotado) a JSON
        # NOTE: el wASM no deberia usar el JSON del AST normal al menos que
        # explicitamente se indique "--use-ntypeAST"(boton) en la version web
        # no requiere implementacion extra en el compilador
        requested = self.options.emit_ast_json
        if requested is None:
            return
        out = compilerconfig.dump_ast_json(
            self.program, source_path=self.path, config=self.config,
            out_path=requested or None,
        )
        self.result.artifacts["ast"] = out
        self.reporter.info(f"AST-tipado volcado en: {out}")

    def _dump_symbols(self) -> None:
        # volcado opcional de la tabla de simbolos como UML/Mermaid
        requested = self.options.dump_symbols
        if requested is None:
            return
        from compiler.syntax.symbols_uml import symbol_table_to_mermaid
        out_path = requested or os.path.join(
            compilerconfig.dumps_dir(self.config),
            os.path.basename(self.path) + ".symbols.mmd")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(symbol_table_to_mermaid(self.table))
        self.result.artifacts["symbols"] = out_path
        self.reporter.info(f"tabla de simbolos (UML/Mermaid) volcada en: {out_path}")
