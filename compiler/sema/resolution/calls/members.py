"""Llamadas a métodos y a campos: x.m(), sobre primitivos y sobre un T sin cota."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ... import type_service
from ...bounds import bounds_text
from ...extensions import format_type
from ...hooks import CALL_HOOKS, HookKind
from ...symbol_table import SymbolKind
from ..constants import _FROM_RECEIVER, _LENGTH_NAMES, _NOT_BOUND, _PRINTABLE_PRIMITIVES
from ..node_utils import _text_of
from ..type_utils import _core, _is_bare_param, _is_pointer


class CallMembersMixin:
    __slots__ = ()

    def _member_on_primitive(self, member: ast.MemberAccess,
                             obj_type: Optional[Type], called: bool) -> None:
        """SEM042: un metodo o un campo sobre un PRIMITIVO (``s.len()``,
        ``n.abs()``, ``s.length``), con la forma de suriaX como pista.

        Un primitivo no tiene metodos ni campos y no puede tenerlos (SEM006
        prohibe colgarle un hook). Antes compilaba y era RT011 al ejecutar,
        con un mensaje que nombraba el VALOR y no el tipo (H04). Es el error
        mas comun de quien viene de Python, JS o Rust. A traves de un
        puntero (``str ptr``) es lo mismo."""
        core = _core(obj_type)
        if core is None or core.kind not in _PRINTABLE_PRIMITIVES:
            return
        written = format_type(core)
        receiver = _text_of(member.obj)
        if obj_type is not None and obj_type.kind is TypeKind.POINTER:
            # la pista habla del valor apuntado: 'len(p[0])', no 'len(p)'
            receiver = f"{receiver}[0]"
        name = member.member
        what = (f"'{receiver}.{name}(...)'" if called
                else f"'{receiver}.{name}'")
        if name in ("print", "len", "hash"):
            hint = f"es una funcion nativa: '{name}({receiver})'"
        elif core.kind is TypeKind.STR:
            hint = (f"su longitud es 'len({receiver})', y las operaciones de "
                    "texto son funciones de la libreria 'text' que reciben la "
                    f"cadena ('#import text' y 'text.upper({receiver})')"
                    if name not in _LENGTH_NAMES
                    else f"su longitud es 'len({receiver})'")
        elif core.kind is TypeKind.FLOAT:
            hint = ("las operaciones son funciones que reciben el valor "
                    f"('#import math' y 'math.abs({receiver})')")
        else:
            hint = ("se opera con operadores y funciones que reciben el "
                    f"valor; para escribirlo, 'print({receiver})' o un f-string")
        self.ctx.error(SemanticError.NotCallableError(
            f"{what}: '{written}' es un tipo primitivo y no tiene "
            f"{'metodos' if called else 'campos'}; {hint}",
            line=member.ln, column=member.col,
        ))

    def _unbounded_member(self, typ: Optional[Type], what: str, node) -> None:
        """``SEM043``: pedirle algo por su NOMBRE a un ``T`` sin cota."""
        param = _core(typ)
        name = param.name if param is not None else "T"
        prometido = bounds_text(sorted(self._bound_env.get(name, ()),
                                       key=lambda r: r.name))
        tiene = (f"las cotas de '{name}' ('{name}: {prometido}') no lo prometen"
                 if prometido else f"'{name}' es un parametro de tipo SIN cota")
        self.ctx.error(SemanticError.UnboundedGenericMemberError(
            f"{what} sobre un valor de tipo '{format_type(typ)}': "
            f"{tiene}, y un parametro de tipo solo ofrece lo que prometen sus "
            "cotas (cada instancia fallaria a su manera, o haria otra cosa). "
            "Para un metodo, declara una cota con un trait que lo pida "
            f"('<{name}: Contrato>') o recibe una funcion "
            f"('fn({name}) -> ...'); un campo o un '[]' no los promete "
            "ninguna cota",
            line=node.ln, column=node.col,
        ))

    def _call_member(self, node: ast.Call, callee: ast.MemberAccess) -> Optional[Type]:
        obj = callee.obj
        # cadena de imports de cualquier profundidad: 'IO.printf(...)',
        # 'io.string.printf(...)' — la base (import o submodulo) valida
        # existencia del miembro y aridad.
        base = self._import_chain_symbol(obj)
        if base is not None:
            member = self._resolve_import_member(base, callee)
            arg_types = [self.visit_expr(arg) for arg in node.args]
            if member is not None:
                escrito = f"{_text_of(obj)}.{callee.member}"
                if member.kind in (SymbolKind.VAR, SymbolKind.PARAM):
                    # una GLOBAL de la libreria que guarda una funcion
                    callee.restype = member.type
                    return self._call_through_value(node, member.type, escrito,
                                             arg_types)
                if member.kind is SymbolKind.IMPORT:
                    self._not_callable(node, escrito, "es un modulo")
                    return None
                return self._check_call(member, node, arg_types)
            # si la base es opaca (members None) ya se reporto al importar;
            # si el miembro falta, _resolve_import_member ya reporto SEM011.
            return None
        # 'Nodo.Literal(5)': el callee nombra una VARIANTE de un enum, no un
        # metodo de un valor. Se resuelve antes de visitar 'obj' porque un
        # nombre de tipo no es un valor y visitarlo daria SEM001.
        variante = self._named_variant(callee)
        if variante is not None:
            return self._construct_variant(node, variante)
        # 'Punto.distancia(&p)': el objeto nombra un TIPO, no un valor. Es el
        # metodo usado como funcion (el receptor va explicito), asi que se
        # llama a ese valor como a cualquier otro.
        if self._type_with_method(obj, callee.member) is not None:
            typ = self.visit_expr(callee)
            arg_types = [self.visit_expr(arg) for arg in node.args]
            if typ is None:
                return None     # ya se dijo por que (SEM044, metodo inexistente)
            return self._call_through_value(node, typ, _text_of(callee), arg_types)

        # no es una libreria: 'x.__next__()' despacha a un DUNDER del usuario
        # (indexado por (tipo, nombre)); 'x.print()' a un hook del set fijo.
        obj_type = self.visit_expr(obj)
        arg_types = [self.visit_expr(arg) for arg in node.args]
        if _is_bare_param(_core(obj_type), self._generic_params()):
            # 'f.aplica(x)' con 'f: F': el cuerpo no sabe con que se
            # instanciara. Antes se dejaba pasar y era RT011 al ejecutar. Con
            # una cota que lo promete ('F: Aplicable'), si se puede.
            bounded = self._call_on_bounded_param(node, callee, obj_type,
                                                  arg_types)
            if bounded is not _NOT_BOUND:
                return bounded
            self._unbounded_member(obj_type, f"'.{callee.member}(...)'", node)
            return None
        # canonicaliza el owner ('vec.Vector' -> 'Vector'): los dunders/hooks se
        # registran bajo el nombre con el que la librería declaró el tipo, pero
        # un valor puede venir anotado con el nombre CUALIFICADO (p. ej. un campo
        # 'vec.Vector buf', que no se canonicaliza en su sitio como sí lo hace
        # una variable). Sin esto, 'self.buf.push(x)' no encontraría el método.
        owner = core_nominal_name(self._canonical(obj_type)) if obj_type is not None \
            else None
        # dunder del usuario: 'x.__metodo__()' -> el dunder (owner, member).
        # Anota el nodo (viaja al HIR); la EJECUCION real de dunders del
        # usuario esta diferida al runtime, no al MIR.
        dunder = self.ctx.table.lookup_dunder(owner, callee.member)
        if dunder is not None:
            node.hook = dunder
            mapa = self._type_map_of(dunder, obj_type)
            name = f"{owner}.{callee.member}"
            origins = {p: _FROM_RECEIVER for p in mapa}
            if not self._bind_method_params(dunder, node, mapa, origins,
                                            arg_types, name):
                return None
            self._check_bounds(dunder, mapa, node, name, origins)
            self._record_instance(dunder, mapa, node)
            receptor = (dunder.param_types or (None,))[0]
            if _is_pointer(receptor) and receptor.mut:
                # 'v[i].push(x)': el metodo modifica su receptor, y el
                # receptor es la COPIA que entrego '__index__'. El resultado
                # de una llamada SI se acepta ('abrir(...).write(...)'): es un
                # valor nuevo, no la copia de algo guardado.
                self._no_write_to_copy(
                    obj, f"llamar a '{callee.member}' (modifica su receptor) "
                         "sobre", None, llamadas=False)
                # ...y no se modifica lo que no es mutable: 'k.sube()' con 'k'
                # 'const', 'p.sube()' con 'p' un 'C ptr', 'v.push(3)' con 'v'
                # un 'Vector<int> ptr'. Antes solo 'p.n = 7' era un error.
                self._check_writable(
                    obj, f"llamar a '{_text_of(obj)}.{callee.member}(...)', que "
                         "modifica su receptor (lo declara "
                         f"'{format_type(receptor)}'),", node)
            declarados = tuple(dunder.param_types or ())[1:]
            self._mark_function_args(node, declarados,
                                     "host" if dunder.prototype else "")
            self._check_method_args(f"{owner}.{callee.member}", node, dunder,
                                    declarados, mapa, arg_types)
            for index, (arg, declarado) in enumerate(
                    zip(node.args, declarados), start=2):
                # sustituido: 'v.push(r)' con 'Vector<R>' es un 'T' que se
                # instancia como 'R', y ahi tambien hay que ceder con 'move'.
                instanciado = type_service.substitute(declarado, mapa)                     if mapa else declarado
                self._transferred_argument(
                    f"{owner}.{callee.member}", index, arg, instanciado)
            if type_service.mentions_param(
                    dunder.type, frozenset(p for p in dunder.type_params
                                           if p not in mapa)):
                return None     # un parametro propio sin deducir (AST007)
            return type_service.substitute(dunder.type, mapa)
        # hook DECLARADO POR EL PROYECTO (HTIMS): se invoca como un método,
        # por su nombre. No hay sintaxis dedicada que lo dispare —el
        # compilador no sabe qué significa '__gravity__'—, así que la llamada
        # explícita es su disparador hasta que la VM+JIT lo ligue a su lógica
        # nativa. Ver compiler/htims/readme.md y semantic/extensions.py.
        if owner is not None:
            extendido = self.ctx.table.lookup_hook(
                owner, HookKind.EXTENDED, name=callee.member)
            if extendido is not None:
                node.hook = extendido
                return extendido.type
        hook_kind = CALL_HOOKS.get(callee.member)
        if hook_kind is not None and owner is not None:
            hook = self.ctx.table.lookup_hook(owner, hook_kind)
            if hook is not None:
                node.hook = hook
                return hook.type
        return self._call_field(node, callee, obj_type, owner, arg_types)

    def _call_field(self, node: ast.Call, callee: ast.MemberAccess,
                      obj_type: Optional[Type], owner: Optional[str],
                      arg_types: list) -> Optional[Type]:
        """``s.op(3)`` sin un metodo ``op``: un CAMPO que guarda una funcion.

        Los metodos ganan (se miraron antes); si no hay ninguno, el nombre
        puede ser un campo de tipo ``fn(...) -> R``, y entonces se llama a su
        valor. Si el tipo es CONOCIDO y no tiene ni metodo ni campo con ese
        nombre, la llamada no puede funcionar: antes pasaba en silencio y era
        ``RT011`` al ejecutar.
        """
        text = f"{_text_of(callee.obj)}.{callee.member}"
        core = _core(obj_type)
        if core is not None and core.kind is TypeKind.FUNCTION:
            self._not_callable(node, text, "un valor funcion no tiene "
                               "metodos; se llama con '(...)'")
            return None
        if owner is None:
            # un PRIMITIVO no tiene metodos (H04); un tipo desconocido se
            # deja pasar (otro error ya lo dijo)
            self._member_on_primitive(callee, obj_type, called=True)
            return None
        sym = type_service.resolve_canonical(owner, self.ctx.scope)
        if sym is None or sym.kind not in (SymbolKind.STRUCT,
                                                   SymbolKind.ENUM):
            return None     # opaco o de una libreria que no cargo
        field_sym = (sym.members or {}).get(callee.member) \
            if sym.kind is SymbolKind.STRUCT else None
        if field_sym is not None:
            typ = type_service.substitute(
                field_sym.type, type_service.bindings(sym, core))
            callee.restype = typ
            return self._call_through_value(node, typ, text, arg_types)
        hook_kind = CALL_HOOKS.get(callee.member)
        detail = (f" ni declara '__{callee.member}__'"
                   if hook_kind is not None else "")
        self._not_callable(
            node, text, f"'{owner}' no tiene un metodo ni un campo "
            f"'{callee.member}'{detail}")
        return None
