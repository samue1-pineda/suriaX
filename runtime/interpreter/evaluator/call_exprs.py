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
        # 'hash(x)' por el tipo en ejecución: en un genérico el frontend no lo sabe
        if node.hook.owner_type and node.hook.kind == self._hash_kind:
            receptor = (callee.member.obj
                        if callee.WhichOneof("node") == "member" and not node.args
                        else node.args[0])
            return self._hash(self.eval_expr(receptor, frame), expr)
        # hook ya enlazado (print(x) / x.print() / len(x))
        if node.hook.owner_type:
            bound = self.image.hooks.get(ref_key(node.hook))
            if bound is not None:
                # forma 'x.hook(...)': el receptor no viaja en 'node.args'; se
                # detecta porque al cuerpo le falta exactamente un parámetro
                es_miembro = callee.WhichOneof("node") == "member"
                falta_receptor = (es_miembro and
                                  len(node.args) + 1 == len(bound[1].params))
                args = []
                if falta_receptor:
                    # antes que los argumentos: es el orden escrito
                    args.append(self.eval_expr(callee.member.obj, frame))
                args.extend(self.eval_expr(a, frame) for a in node.args)
                return self.call_function(bound[0], bound[1], args,
                                          ln=expr.ln, col=expr.col)
            # método de usuario: el receptor va compartido como primer
            # argumento, como un 'T ptr mutable'
            if callee.WhichOneof("node") == "member":
                method = self.image.dunders.get(
                    (node.hook.owner_type, callee.member.member))
                if method is not None:
                    args = [self._receiver(method, callee.member.obj, frame)]
                    args.extend(self._arguments(node.args, frame))
                    return self.call_function(method[0], method[1], args,
                                              ln=expr.ln, col=expr.col)
            # 'len(s)' de un 'str' y 'print' de un primitivo son nativos: llegan
            # como HookRef con dueño primitivo, nunca por el nombre de la llamada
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
            # el dueño es un parámetro de tipo con cota: despacha el tipo del valor
            if node.hook.owner_type in self.image.type_params:
                return self._call_by_runtime_type(expr, node, frame)

        callee_value = self._eval_callee(node.callee, frame)
        args = self._arguments(node.args, frame)
        if isinstance(callee_value, VariantCtor):
            # 'Nodo.Literal(5)': el payload va en celdas, como los campos de un struct
            if len(args) != callee_value.arity:
                raise NotCallableError(
                    f"'{callee_value.enum_name}.{callee_value.variant}' lleva "
                    f"{callee_value.arity} valor(es), se pasaron {len(args)}",
                    ln=expr.ln, col=expr.col,
                )
            # el payload se liga como un campo: una copia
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
            # un '(fn(...) -> R)?' que vale null: como un puntero nulo
            raise NullDereferenceError(
                "llamada a una funcion que vale null (un '(fn(...) -> R)?' "
                "sin valor)", ln=expr.ln, col=expr.col)
        raise NotCallableError(
            f"'{format_value(callee_value)}' no es invocable",
            ln=expr.ln, col=expr.col,
        )

    def _call_by_runtime_type(self, expr, node, frame: Frame) -> Any:
        """Una llamada comprobada contra una cota (``print(x)`` con ``T: Print``): el destino sale del valor.

        Un primitivo cumple ``Print`` sin hook y se escribe como en un
        f-string. Sin destino es un error explícito: no se adivina.
        """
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
        """El callee de una llamada: un miembro de un namespace (``IO.printf``) o cualquier expresión."""
        if callee.WhichOneof("node") == "member":
            if self._is_method_value(callee):
                return self._method_value(callee)
            base = self.eval_expr(callee.member.obj, frame)
            if isinstance(base, Namespace):
                return self._namespace_member(base, callee.member.member,
                                              ln=callee.ln, col=callee.col)
        return self.eval_expr(callee, frame)

    def _is_method_value(self, expr) -> bool:
        """¿``expr`` es ``Tipo.metodo``? (el ``obj`` es de tipo META y el acceso FUNCTION)"""
        obj = expr.member.obj
        if not expr.type_id or not obj.type_id:
            return False
        types = self.unit.module.types
        return types[expr.type_id].kind == _TK_FUNCTION \
            and types[obj.type_id].kind == _TK_META

    def _method_value(self, expr) -> FunctionValue:
        """El valor de ``Tipo.metodo``; el dueño sale del receptor (canónico), no del nombre escrito."""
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
