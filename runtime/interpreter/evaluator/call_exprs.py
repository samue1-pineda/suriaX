"""La expresión de llamada: a funciones, métodos y valores."""

from __future__ import annotations

from typing import Any
from .. import intrinsics
from ..enviroment.environment import Frame
from ..errors import NotCallableError, NullDereferenceError, UnsupportedNodeError
from ..hook.dispatch import hook_key, ref_key
from ..memory.pointer import Cell, Pointer
from ..values import EnumValue, FunctionValue, LambdaValue, Namespace, VariantCtor, format_value
from .kinds import _PRINTABLE_PRIMITIVES, _TK_FUNCTION, _TK_META, _TK_NULLABLE, _TK_POINTER


class CallExpressionsMixin:
    __slots__ = ()

    def _expr_call(self, expr, frame: Frame) -> Any:
        node = expr.call
        callee = node.callee
        # 'hash(x)': nativo o por el '__hash__' del tipo EN EJECUCION (en un
        # generico el frontend no sabe cual es)
        if node.hook.owner_type and node.hook.kind == self._hash_kind:
            receptor = (callee.member.obj
                        if callee.WhichOneof("node") == "member" and not node.args
                        else node.args[0])
            return self._hash(self.eval_expr(receptor, frame), expr)
        # despacho de hook FIJO ya enlazado (print(x) / x.print() / len(x))
        if node.hook.owner_type:
            bound = self.image.hooks.get(ref_key(node.hook))
            if bound is not None:
                # forma 'x.hook(...)': el receptor es el PRIMER argumento y no
                # viaja en 'node.args'. Se detecta por aridad —al cuerpo le
                # falta exactamente un parámetro—, así que vale igual para
                # 'x.print()' (0 argumentos, 1 parámetro) que para un hook del
                # proyecto 'b.__gravity__(dt)' (1 y 2). Antes solo se cubría el
                # caso sin argumentos, y el primer argumento acababa ocupando
                # el sitio del receptor.
                es_miembro = callee.WhichOneof("node") == "member"
                falta_receptor = (es_miembro and
                                  len(node.args) + 1 == len(bound[1].params))
                args = []
                if falta_receptor:
                    # se evalúa ANTES que los argumentos: es el orden en que
                    # está escrito, y el receptor puede tener efectos.
                    args.append(self.eval_expr(callee.member.obj, frame))
                args.extend(self.eval_expr(a, frame) for a in node.args)
                return self.call_function(bound[0], bound[1], args,
                                          ln=expr.ln, col=expr.col)
            # método de usuario 'x.__metodo__(args)' -> dunder (owner, nombre).
            # El receptor va como PRIMER argumento: el struct se COMPARTE (sus
            # campos son celdas), así un método que muta 'x' se propaga al
            # llamante — el mismo modelo que un parámetro 'T ptr mutable'.
            if callee.WhichOneof("node") == "member":
                method = self.image.dunders.get(
                    (node.hook.owner_type, callee.member.member))
                if method is not None:
                    args = [self._receiver(method, callee.member.obj, frame)]
                    args.extend(self._arguments(node.args, frame))
                    return self.call_function(method[0], method[1], args,
                                              ln=expr.ln, col=expr.col)
            # 'len(s)' sobre un 'str': NATIVO, no lo declara ninguna libreria.
            # Llega como una HookRef con dueño 'str' (la marca el frontend),
            # así que se reconoce por TIPO y no por el nombre de la llamada —
            # una 'fn len' del usuario nunca pasa por aquí.
            # 'print(5)': un PRIMITIVO se escribe como lo escribe un f-string
            # ('{x}'), sin salto de linea, por el mismo canal que
            # '__write__'. Es lo mismo que hace 'print(x)' con 'T: Print' y
            # una instancia primitiva (ver '_call_by_runtime_type').
            if node.hook.kind == self._print_kind and \
                    node.hook.owner_type in _PRINTABLE_PRIMITIVES:
                arg = node.args[0]
                value = self.eval_expr(arg, frame)
                typ = (self.unit.module.types[arg.type_id]
                       if arg.type_id else None)
                intrinsics.REGISTRY["__write__"](self._text_of_value(value, typ,
                                                             self.unit))
                return None
            if node.hook.owner_type == "str" and \
                    node.hook.kind == self._len_kind:
                receptor = (callee.member.obj
                            if callee.WhichOneof("node") == "member"
                            else node.args[0])
                return len(self.eval_expr(receptor, frame))
            # el dueño es un PARAMETRO DE TIPO ('print(x)' o 'x.area()' con
            # 'x: T' y una cota 'T: Print' / 'T: Forma'): lo despacha el tipo
            # que 'T' tenga en esta instancia, igual que 'hash(x)'
            if node.hook.owner_type in self.image.type_params:
                return self._call_by_runtime_type(expr, node, frame)

        callee_value = self._eval_callee(node.callee, frame)
        args = self._arguments(node.args, frame)
        if isinstance(callee_value, VariantCtor):
            # 'Nodo.Literal(5)' construye el valor de la variante. El payload
            # va en celdas, como los campos de un struct: asi participa del
            # mismo modelo de memoria que todo lo demas.
            if len(args) != callee_value.arity:
                raise NotCallableError(
                    f"'{callee_value.enum_name}.{callee_value.variant}' lleva "
                    f"{callee_value.arity} valor(es), se pasaron {len(args)}",
                    ln=expr.ln, col=expr.col,
                )
            # ...y el payload se liga como un campo: una copia (ver
            # '_expr_struct_literal')
            celdas = [Cell(self._bound_value(e, v), name=f"{callee_value.variant}.{i}")
                      for i, (e, v) in enumerate(zip(node.args, args))]
            return EnumValue(callee_value.enum_name, callee_value.variant,
                             celdas)
        if isinstance(callee_value, FunctionValue):
            unit = self.image.main if callee_value.unit_alias == "" \
                else self.image.units[callee_value.unit_alias]
            return self.call_function(unit, callee_value.decl, args,
                                      ln=expr.ln, col=expr.col)
        if isinstance(callee_value, LambdaValue):
            return self.call_lambda(callee_value, args,
                                    ln=expr.ln, col=expr.col)
        if callee_value is None:
            # un '(fn(...) -> R)?' que vale null: como leer un campo por un
            # puntero nulo (la Semantica deja llamarlo, ver 'NotCallableError')
            raise NullDereferenceError(
                "llamada a una funcion que vale null (un '(fn(...) -> R)?' "
                "sin valor)", ln=expr.ln, col=expr.col)
        raise NotCallableError(
            f"'{format_value(callee_value)}' no es invocable",
            ln=expr.ln, col=expr.col,
        )

    def _call_by_runtime_type(self, expr, node, frame: Frame) -> Any:
        """Una llamada que la Semantica comprobo contra una COTA y no contra
        un tipo: ``print(x)`` con ``T: Print`` o ``x.metodo(...)`` con un
        trait de las cotas de ``T``. El cuerpo generico es uno solo para todas
        las instancias, asi que el destino sale del valor: su ``__print__`` o
        su metodo ``(tipo, nombre)``.

        Un primitivo cumple ``Print`` sin hook: se escribe como lo escribe un
        f-string (``{x}``), sin salto de linea, por el mismo canal que
        ``__write__``. Lo que no tiene destino es un error EXPLICITO: la
        Semantica no deberia dejarlo llegar, y si llega no se adivina."""
        callee = node.callee
        es_miembro = callee.WhichOneof("node") == "member"
        receptor = callee.member.obj if es_miembro else node.args[0]
        valor = self.eval_expr(receptor, frame)
        objeto = valor.deref(ln=expr.ln, col=expr.col) \
            if isinstance(valor, Pointer) else valor
        tipo = getattr(objeto, "type_name", None) \
            or getattr(objeto, "enum_name", None)
        if node.hook.kind == self._print_kind:
            if tipo:
                bound = self.image.hooks.get(hook_key(tipo, self._print_kind))
                if bound is not None:
                    return self.call_function(bound[0], bound[1], [valor],
                                              ln=expr.ln, col=expr.col)
            elif isinstance(objeto, (bool, int, float, str)):
                intrinsics.REGISTRY["__write__"](self._text_of_value(objeto, None,
                                                             self.unit))
                return None
            raise UnsupportedNodeError(
                f"'print' sobre un valor de tipo '{tipo or format_value(objeto)}' "
                f"(el '{node.hook.owner_type}' de una cota 'Print') que no "
                "define '__print__'", ln=expr.ln, col=expr.col)
        member = callee.member.member if es_miembro else ""
        method = self.image.dunders.get((tipo, member)) if tipo else None
        if method is None:
            raise UnsupportedNodeError(
                f"'{member}' sobre un valor de tipo "
                f"'{tipo or format_value(objeto)}' (el "
                f"'{node.hook.owner_type}' de una cota): el tipo no lo define",
                ln=expr.ln, col=expr.col)
        args = [valor]
        args.extend(self._arguments(node.args, frame))
        return self.call_function(method[0], method[1], args,
                                  ln=expr.ln, col=expr.col)

    def _eval_callee(self, callee, frame: Frame) -> Any:
        """El callee de una llamada: soporta 'IO.printf' (miembro de un
        namespace) ademas de cualquier expresión que produzca una fn."""
        if callee.WhichOneof("node") == "member":
            if self._is_method_value(callee):
                return self._method_value(callee)
            base = self.eval_expr(callee.member.obj, frame)
            if isinstance(base, Namespace):
                return self._namespace_member(base, callee.member.member,
                                              ln=callee.ln, col=callee.col)
        return self.eval_expr(callee, frame)

    def _is_method_value(self, expr) -> bool:
        """¿``expr`` (un MemberAccess) es ``Tipo.metodo``? Lo marca la
        Semantica: el ``obj`` lleva el tipo META (nombra un tipo, no es un
        valor que evaluar) y el acceso, un tipo FUNCTION."""
        obj = expr.member.obj
        if not expr.type_id or not obj.type_id:
            return False
        types = self.unit.module.types
        return types[expr.type_id].kind == _TK_FUNCTION \
            and types[obj.type_id].kind == _TK_META

    def _method_value(self, expr) -> FunctionValue:
        """El valor de ``Tipo.metodo``: el cuerpo del metodo de ``@impl``.

        El dueño sale del RECEPTOR, el primer parametro del tipo funcion (ya
        canonico), y no del nombre escrito, que puede ir cualificado por un
        alias del modulo que solo existe en esta unidad."""
        fn_type = self.unit.module.types[expr.type_id]
        receiver = fn_type.args[0] if fn_type.args else None
        while receiver is not None and receiver.kind in (
                _TK_POINTER, _TK_NULLABLE) and receiver.HasField("inner"):
            receiver = receiver.inner
        owner = receiver.name if receiver is not None else ""
        method = self.image.dunders.get((owner, expr.member.member))
        if method is None:
            raise NotCallableError(
                f"'{owner}' no tiene el metodo '{expr.member.member}' en "
                "ejecucion", ln=expr.ln, col=expr.col)
        unit, decl = method
        return FunctionValue(unit.alias, decl,
                             display_name=f"{owner.rsplit('.', 1)[-1]}."
                                    f"{expr.member.member}")
