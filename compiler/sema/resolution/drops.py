"""Destrucción: qué valores tienen destructor y los drops que el compilador
 anota al cerrar un ámbito.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, unwrap
from typing import List, Optional
from .. import type_service
from ..hooks import HookKind
from ..symbol_table import SymbolKind
from .node_utils import _freed_names
from .type_utils import _is_pointer


class DropsMixin:
    __slots__ = ()

    #: aviso de un '__free__' que se olvida de un campo con recursos.
    NOTE_UNRELEASED_FIELD = "NOTE002"

    def _unreleased_fields(self, fn: ast.FunctionDecl) -> None:
        """``__free__`` que no suelta un campo que posee recursos: NOTE002.

        Un tipo que declara ``__free__`` se hace cargo de TODO lo suyo, sus
        campos incluidos: el compilador deja de bajar a ellos (ver
        ``_flatten_drops``). Es una regla razonable —quien escribe el
        destructor sabe en qué orden hay que soltar— pero silenciosa: si se
        olvida un campo, ese campo no se destruye nunca y nada lo dice.

        Se avisa, no se rechaza: el campo puede soltarse por una vía que esta
        comprobación no ve (una función auxiliar, un ``move``). Buscar un
        ``free`` que lo nombre cubre la forma en que se escribe siempre y no
        inventa un análisis de flujo que el frontend no tiene.
        """
        if fn.dunder != "free" or not fn.params:
            return
        dueno = core_nominal_name(self._canonical(fn.params[0].restype))
        if dueno is None:
            return
        simbolo = type_service.lookup_type_path(dueno, self.ctx.scope).symbol
        if simbolo is None or not simbolo.members:
            return
        soltados = _freed_names(fn.body)
        for nombre, campo in simbolo.members.items():
            if campo.kind is not SymbolKind.FIELD:
                continue
            if not type_service.owns_resources(campo.type, self.ctx.scope,
                                               self.ctx.table):
                continue
            if nombre in soltados:
                continue
            self.ctx.notes.append({
                "code": self.NOTE_UNRELEASED_FIELD,
                "message": (
                    f"'{fn.name}' de '{dueno}' no suelta el campo '{nombre}', "
                    f"que posee recursos. Al declarar '__free__' el tipo se "
                    f"hace cargo de sus campos y el compilador ya no baja a "
                    f"ellos: escribe 'free &{fn.params[0].name}.{nombre};' o "
                    f"quita el '__free__' para que se destruyan solos"),
                "file": self.ctx.source_path, "line": fn.ln, "column": fn.col,
            })

    def _annotate_drops(self, block: ast.Block) -> None:
        """Anota que valores mueren al cerrar ``block``.

        Se hace AQUI, con el scope todavia abierto, por dos razones: el scope
        ES la lista de locales del bloque en orden de declaracion, y es el
        unico momento en que un tipo declarado dentro del bloque
        (``const type T;``) todavia resuelve. Despues de esta pasada los
        scopes se descartan y la pregunta ya no se puede hacer.

        Los ``VAR`` y los PARAMETROS por valor que la funcion posee (ver
        :meth:`_owned_parameter`): pasar por valor algo con destructor exige
        ``move`` en la llamada (SEM032), asi que el parametro es el UNICO
        dueño y, si no lo transfiere antes, lo destruye al salir. Antes los
        parametros no se destruian nunca y ``consumir(move x)`` perdia el
        recurso en silencio: el llamador ya no era dueño y el llamado tampoco.
        El orden es INVERSO al de declaracion — lo ultimo que nace es lo
        primero que muere, para que un valor pueda depender de otro declarado
        antes (los parametros, declarados primero, mueren al final).

        Que la lista sea estatica no significa que el drop sea incondicional:
        el runtime la recorre y solo destruye lo que siga vivo (la celda sabe
        si fue movida o liberada). Por eso un ``move`` dentro de un ``if`` no
        necesita nada especial aqui.
        """
        ctx = self.ctx
        drops: List[ast.Drop] = []
        genericos = self._generic_params()
        for symbol in ctx.scope.values.values():
            if symbol.kind is SymbolKind.PARAM:
                if not self._owned_parameter(symbol):
                    continue
            elif symbol.kind is not SymbolKind.VAR:
                continue
            tipo = symbol.type
            if genericos and type_service.mentions_param(tipo, genericos):
                # un 'T' (o un 'Caja<T>'): si hay algo que destruir lo dice
                # la instancia, no la declaracion. Se destruye POR SU TIPO.
                # Un 'T ptr' es un prestamo, como cualquier puntero.
                if not _is_pointer(tipo):
                    drops.append(ast.Drop(path=[symbol.name], by_type=True))
                continue
            if symbol.kind is SymbolKind.VAR and type_service.es_desconocido(tipo):
                # 'catch (e)' sin tipo: lo atrapado es suyo, y de que tipo es
                # se sabe recien al ejecutar
                drops.append(ast.Drop(path=[symbol.name], by_type=True))
                continue
            if not type_service.owns_resources(tipo, ctx.scope, ctx.table):
                continue
            self._flatten_drops(tipo, [symbol.name], drops)
        drops.reverse()
        block.drops = drops

    def _flatten_drops(self, t: Optional[Type], ruta: List[str],
                       salida: List[ast.Drop]) -> None:
        """Traduce "este valor posee recursos" a las destrucciones CONCRETAS.

        Dos casos, y la regla que los separa es de quien es la
        responsabilidad:

         - el tipo declara ``__free__``  -> ESE destructor se hace cargo de
           todo lo suyo, incluidos sus campos. Se emite una sola destruccion y
           no se baja mas.
         - no lo declara -> posee solo por sus campos (regla 3 de
           ``owns_resources``), asi que se baja a ellos, en orden INVERSO al de
           declaracion. La recursion termina porque ``owns_resources`` solo es
           cierto si en algun punto del arbol POR VALOR hay un ``__free__``, y
           los punteros —por donde se cierran los tipos recursivos— no poseen.

        Aplanar aqui y no en ejecucion es lo mismo que se hizo con la lista de
        drops: que campos poseen recursos es una pregunta sobre el TIPO.
        """
        hook = self._destructor_of(t)
        if hook is not None:
            salida.append(ast.Drop(path=list(ruta), hook=hook))
            return
        simbolo = self._nominal_symbol(t)
        # Lo que no se puede aplanar aqui se destruye POR SU TIPO: un bloque
        # de un campo (sus celdas no tienen ruta), un enum (el payload depende
        # de la variante que haya al ejecutar) y un 'T' de un generico.
        genericos = self._generic_params()
        if t is not None and (
                t.kind is TypeKind.POINTER
                or (simbolo is not None and simbolo.kind is SymbolKind.ENUM)
                or (genericos and type_service.mentions_param(t, genericos))):
            salida.append(ast.Drop(path=list(ruta), by_type=True))
            return
        if simbolo is None or not simbolo.members:
            return
        # El campo de un generico se declara como 'T'; el tipo CONCRETO de
        # este valor sale de sustituir sus argumentos. Sin eso, 'Caja<R>' no
        # bajaba a su campo y el destructor de 'R' no se ejecutaba nunca —
        # una fuga silenciosa, que es justo lo que el modelo promete evitar.
        mapa = type_service.bindings(simbolo, self._nominal_of(t))
        # NO se invierte aqui: '_annotate_drops' invierte la lista COMPLETA al
        # final, asi que emitir en orden de declaracion es lo que produce el
        # orden inverso de verdad. Invertir en los dos sitios se cancelaba.
        for campo in simbolo.members.values():
            concreto = type_service.substitute(campo.type, mapa)
            # un CAMPO puntero posee si guarda el bloque de algo que posee
            # (regla 4 de 'owns_resources')
            if type_service.field_owns_resources(concreto, self.ctx.scope,
                                                 self.ctx.table):
                self._flatten_drops(concreto, ruta + [campo.name], salida)

    @staticmethod
    def _nominal_of(t: Optional[Type]) -> Optional[Type]:
        """El nominal bajo ``t``, desenvolviendo ``T?`` y ``error T``.

        Se necesita el TIPO (no su símbolo) porque los argumentos del genérico
        viven en él: ``Caja<R>`` los lleva, ``Caja`` no.
        """
        return unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR)

    def _nominal_symbol(self, t: Optional[Type]):
        """El ``Symbol`` del tipo nominal bajo ``t``, desenvolviendo ``T?`` y
        ``error T`` (envoltorios) pero nunca ``ptr`` (prestamo)."""
        t = unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR)
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            return None
        # por nombre CANONICO: un tipo de libreria viaja como 'caja.Caja'
        # aunque se haya importado como 'cj', y buscarlo como ruta no lo
        # encontraba — 'Caja<R>' de libreria no bajaba a su campo 'R' y el
        # destructor de 'R' no corria nunca.
        return type_service.resolve_canonical(t.name, self.ctx.scope)

    def _destructor_of(self, t: Optional[Type]):
        """El ``__free__`` declarado por el tipo nominal bajo ``t``, o ``None``."""
        return self._type_hook(t, HookKind.FREE)

    def _is_owned_local(self, expr, tipo: Optional[Type]) -> bool:
        """¿``expr`` es algo que un ``throw`` puede CEDER: una variable local
        (o un parametro por valor), o un campo suyo (``throw c.dentro``), con
        un tipo que tiene destructor?

        La ruta tiene que ser PROPIA de punta a punta: una global, o cualquier
        tramo a traves de un puntero (``throw p.x`` con ``p`` prestado), no se
        ceden — su dueño es otro y sigue vivo despues del ``throw``.
        """
        if not type_service.owns_resources(tipo, self.ctx.scope,
                                           self.ctx.table):
            return False
        raiz = expr
        while isinstance(raiz, ast.MemberAccess):
            raiz = raiz.obj
            if isinstance(raiz, ast.MemberAccess) and \
                    _is_pointer(getattr(raiz, "restype", None)):
                return False
        if not isinstance(raiz, ast.Identifier):
            return False
        simbolo = self.ctx.scope.resolve_value(raiz.name)
        if simbolo is None or simbolo.kind not in (SymbolKind.VAR,
                                                   SymbolKind.PARAM):
            return False
        if self.ctx.table.global_scope.values.get(raiz.name) is simbolo:
            return False
        if self._capture_of(simbolo, raiz.name, record=False) is not None:
            return False    # lo capturado es prestado: no se cede
        return raiz is expr or not _is_pointer(simbolo.type)

    @staticmethod
    def _has_owner(expr: Optional[ast.Expression]) -> None:
        """El valor de ``expr`` pasa a manos de alguien: no es un temporal."""
        if expr is not None and getattr(expr, "temp_drop", None) is not None:
            expr.temp_drop = None
        if expr is not None and getattr(expr, "temp_by_type", False):
            expr.temp_by_type = False
