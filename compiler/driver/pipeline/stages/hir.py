"""Etapas del HIR: el ``.phir`` del programa, sus vistas (texto y legible)
y las unidades ``.libsrx`` que importa."""

from __future__ import annotations

import os

from ...options import EXIT_COMPILE_ERROR
from ..library_units import emit_library_units
from ..tooling_bridge import compilerconfig


class HirStages:
    """Fase HIR, solo con el pipeline limpio: escribe el ``.phir``, sus vistas
    pedidas y un ``.phir`` por unidad ``.libsrx`` importada."""

    __slots__ = ()

    def _emit_hir(self) -> None:
        if self.emit_hir is None:
            return
        self.phase.current = "hir"
        if self.exit_code != 0 or self.lexer.errors:
            self.reporter.warn("HIR no emitido: hay errores previos")
            return
        self._load_protobuf_descriptor()
        with self._timed("hir-emit"):
            module = self._build_main_module()
            if module is not None:
                self._write_phir(module)
                self._write_hir_pretty(module)
        if self.libraries and self.exit_code == 0:
            self._emit_libraries()

    def _load_protobuf_descriptor(self) -> None:
        # el esquema se lee una vez por proceso: con su propia medida, para
        # no cobrar ese coste fijo a la emisión
        with self._timed("hir-protobuf"):
            from compiler.hir.stubs import load_hir_pb2
            load_hir_pb2()

    def _build_main_module(self):
        """El ``Module`` del programa, o ``None`` si el emisor dio errores."""
        from compiler.hir.emmit_IR import build_module  # diferido
        module, hir_errors = build_module(
            self.program, self.table, source_file=self.path,
            libraries=self.libraries, schema_version=self.options.hir_schema,
        )
        if hir_errors:
            self._publish("errores del HIR", hir_errors)
            self.exit_code = EXIT_COMPILE_ERROR
            return None
        return module

    def _write_phir(self, module) -> None:
        from compiler.hir.emmit_IR import module_to_text, serialize
        hir_bytes = serialize(module)
        # la vista de texto, solo con --hir-text o --debug
        text = module_to_text(module) if self.options.hir_text else None
        self.phir_path = compilerconfig.dump_hir(
            hir_bytes, source_path=self.path, config=self.config,
            out_path=self.emit_hir or None, text=text,
        )
        self.result.artifacts["hir"] = self.phir_path
        self.reporter.info(f"HIR ({len(hir_bytes)} bytes) generado en: "
                           f"{self.phir_path}{' (+ .txt)' if text else ''}")
        if self.report is not None:
            self.report.hir_text(text)

    def _write_hir_pretty(self, module) -> None:
        # en streaming: para un programa grande son megabytes
        if self.hir_pretty is None:
            return
        from compiler.hir.pretty import write_pretty
        from compiler.hir.schema_v1 import with_type_pool
        pretty_path = compilerconfig.hir_pretty_path(
            source_path=self.path, config=self.config,
            out_path=self.hir_pretty or None)
        with open(pretty_path, "w", encoding="utf-8") as fh:
            # con '--hir-schema 1' la vista lee la forma normalizada
            write_pretty(with_type_pool(module), fh)
        self.result.artifacts["hir_pretty"] = pretty_path
        self.reporter.info(f"HIR legible en: {pretty_path}")

    def _emit_libraries(self) -> None:
        self.phase.current = "hir de librerias"
        with self._timed("hir-libs"):
            failed = emit_library_units(
                self.libraries, self.config, self.log, self.times,
                hir_text=self.options.hir_text, reporter=self.reporter,
                destino=os.path.dirname(os.path.abspath(self.phir_path)),
                hir_schema=self.options.hir_schema)
        if failed and self.wants_run:
            self.reporter.warn(f"no se ejecuta: {failed}")
            self.wants_run = False
            self.exit_code = EXIT_COMPILE_ERROR
