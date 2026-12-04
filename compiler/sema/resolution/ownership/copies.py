"""Escribir en una copia temporal."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import core_nominal_name
from ...hooks import HookKind
from ..node_utils import _text_of
from ..type_utils import _is_pointer


class CopiesMixin:
    __slots__ = ()

    def _no_write_to_copy(self, base, accion: str, destino,
                                 llamadas: bool = True) -> None:
        """SEM041: escribir en algo que cuelga de una COPIA temporal.

        ``base`` es lo que se modifica (la base de un ``a.b = x`` / ``a[i] =
        x``, o el receptor de un método que muta). Si bajo ella hay una copia
        —un ``v[i]`` que despacha a ``__index__``, o el resultado de una
        llamada si ``llamadas``— la escritura cambiaría la copia, que muere al
        terminar la sentencia: compilaría y no haría nada.

        Antes de que devolver por valor copiara, esto "funcionaba": el valor
        devuelto seguía enlazado al guardado. Ahora hace falta pedir el
        elemento PRESTADO y mutable (``at_mut``), y el error dice cómo."""
        copia = self._temporary_copy(base, llamadas)
        if copia is None:
            return
        texto = _text_of(destino) if destino is not None else _text_of(base)
        if isinstance(copia, ast.Index):
            contenedor = _text_of(copia.obj)
            tipo_obj = getattr(copia.obj, "restype", None)
            owner = core_nominal_name(self._canonical(tipo_obj)) \
                if tipo_obj is not None else None
            if owner is not None and \
                    self.ctx.table.lookup_dunder(owner, "at_mut") is not None:
                arreglo = (f"pide el elemento prestado y mutable: "
                           f"'{contenedor}.at_mut(...)' en vez de "
                           f"'{contenedor}[...]'")
            else:
                arreglo = ("sácalo a una variable, modifícala y vuelve a "
                           f"guardarla ('{contenedor}[i] = ...')")
            que = (f"'{contenedor}[...]' es una COPIA del elemento (el "
                   "'__index__' de su tipo devuelve por valor)")
        else:
            arreglo = ("guarda el resultado en una variable, o haz que la "
                       "función devuelva un puntero ('... ptr mutable')")
            que = "el resultado de esta llamada es una COPIA (se devuelve por valor)"
        self.ctx.error(SemanticError.TemporaryMutationError(
            f"{accion} '{texto}': {que}, y el cambio se perdería al terminar "
            f"la sentencia. Para modificar lo que está guardado, {arreglo}",
            line=copia.ln, column=copia.col,
        ))

    def _temporary_copy(self, expr, llamadas: bool):
        """La sub-expresión de la ruta ``expr`` que produce una COPIA
        temporal, o ``None`` si la ruta llega a un lugar real.

        Se baja por los ``.campo``; la ruta deja de ser de una copia en cuanto
        cruza un PUNTERO (escribir a través de él llega al original). Un
        indexado CRUDO (``b[i]`` con ``b`` un bloque de ``mem``) es una celda
        real; uno que despacha a ``__index__`` es una copia. Con un tipo
        desconocido no se afirma nada (cero falsos positivos)."""
        e = expr
        while True:
            tipo = getattr(e, "restype", None)
            if tipo is None or _is_pointer(tipo):
                return None
            if isinstance(e, ast.MemberAccess):
                e = e.obj
                continue
            if isinstance(e, ast.Index):
                # la misma pregunta con que '_expr_index' decide el despacho
                # (también a través de un puntero al contenedor)
                obj_type = getattr(e.obj, "restype", None)
                owner = core_nominal_name(self._canonical(obj_type)) \
                    if obj_type is not None else None
                if owner is not None and \
                        self.ctx.table.lookup_hook(owner, HookKind.INDEX) is not None:
                    return e
                return None
            if llamadas and isinstance(e, (ast.Call, ast.StructLiteral)):
                return e
            return None
