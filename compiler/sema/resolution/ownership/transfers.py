"""Transferencias: argumentos, globales y campos con dueño."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, core_nominal_name
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import SymbolKind
from ..node_utils import _name_text, _text_of
from ..type_utils import _is_pointer


class TransfersMixin:
    __slots__ = ()

    def _transferred_argument(self, funcion: str, index: int, arg,
                               param_type: Optional[Type]) -> None:
        """Pasar por VALOR algo con destructor exige ``move`` (SEM032).

        Es la misma regla que ``var R b = a;`` (ver :meth:`_no_owner_copy`)
        aplicada a un argumento: el parametro por valor es dueño de lo que
        recibe y lo destruye al salir, asi que el llamador tiene que ceder la
        propiedad de forma VISIBLE. Pasarlo por nombre dejaria dos dueños del
        mismo recurso. Para solo leerlo, el parametro se declara ``ptr``.

        Antes esta escritura se aceptaba y significaba "el llamador sigue
        siendo dueño", mientras ``move`` significaba "nadie lo es": el recurso
        se perdia en silencio. Un literal o el retorno de una funcion no dejan
        a nadie mas con el valor y no necesitan ``move``.
        """
        if _is_pointer(param_type):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(param_type, genericos):
            # dentro de un generico: el parametro es el dueño (un temporal ya
            # tiene quien lo destruya) y si pasar por nombre COPIA un dueño lo
            # decide la instancia (SEM038)
            self._has_owner(arg)
            if self._is_place(arg):
                self._record_copy(param_type, arg)
            return
        if not type_service.owns_resources(param_type, self.ctx.scope,
                                           self.ctx.table):
            return
        # El parámetro es DUEÑO de lo que recibe: un temporal
        # ('toma(R{...})', 'toma(fabrica())') ya tiene quien lo destruya, y
        # el llamador no debe soltarlo también al terminar la sentencia.
        self._has_owner(arg)
        if not self._is_place(arg):
            return
        nombre = _text_of(arg)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"argumento {index} de '{funcion}': '{nombre}' es de tipo "
            f"'{param_type!r}', que tiene destructor, y el parametro lo recibe "
            f"por valor (se convierte en su dueño). Transfierelo con 'move' "
            f"('move {nombre}') o declara el parametro como puntero "
            f"('{param_type!r} ptr') si solo lo quieres leer",
            line=getattr(arg, "ln", 0), column=getattr(arg, "col", 0),
        ))

    def _no_owner_copy(self, node: ast.VarDecl) -> None:
        """Rechaza ``var R b = a;`` cuando ``R`` tiene dueño (SEM032).

        Un ``struct`` es un valor y ligarlo lo copia, pero copiar algo con
        obligación de destrucción no duplica el recurso: duplica al DUEÑO, y
        su destructor corre dos veces. La transferencia se escribe con
        ``move``, que es lo que la documentación del modelo usa.

        Solo se mira lo que NOMBRA a otro dueño (una variable, un campo, un
        elemento): un literal o el retorno de una función no dejan a nadie
        más con el valor, así que ahí ligar es lo correcto.

        NO se aplica al ARGUMENTO de una llamada, y no por olvido: pasar por
        nombre está decidido como "el dueño sigue siendo el llamador, que lo
        destruye una vez" (ver ``test_drop.py::test_un_valor_pasado_por_nombre
        _no_se_destruye_dos_veces``). Que la misma escritura se rechace en un
        ``var`` y se acepte en un argumento es una asimetría real del modelo;
        está anotada como pregunta de diseño, no resuelta aquí.
        """
        valor = node.value
        if not self._is_place(valor):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(node.restype, genericos) \
                and not _is_pointer(node.restype):
            self._record_copy(node.restype, valor)
            return
        if not type_service.owns_resources(node.restype, self.ctx.scope,
                                           self.ctx.table):
            return
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{node.name}' recibiría un valor de '{node.restype!r}', que "
            "tiene destructor: ligarlo dejaría DOS dueños del mismo recurso y "
            f"lo destruiría dos veces. Transfiérelo con 'move' "
            f"('var {node.restype!r} {node.name} = move ...;') o toma un "
            "puntero si solo quieres leerlo",
            line=node.ln, column=node.col,
        ))

    def _no_owned_global_copy(self, valor, tipo: Optional[Type],
                                       como: str) -> None:
        """``return g;`` (o ``return g.campo;``, o ``throw g;``) con ``g``
        GLOBAL y un tipo con destructor: SEM032.

        Devolver (o lanzar) por valor entrega una COPIA. De un local no hace
        falta —el local muere al salir, así que devolverlo lo MUEVE—, pero una
        global sigue viva y sigue siendo dueña: la copia y la global serían dos
        dueños del mismo recurso, y su destructor corría dos veces (con
        ``throw``, una al cerrar el ``catch`` y otra al terminar el programa).
        Es la misma regla que ``var R x = g;`` y el mismo código.

        Una ruta que cruza un puntero ya la rechaza ``_no_borrow_surrender``
        (SEM036), y un elemento (``g[i]``) también: aquí solo queda la ruta
        propia de punta a punta cuya raíz es una global."""
        if not isinstance(valor, (ast.Identifier, ast.MemberAccess)) \
                or not self._is_place(valor) \
                or self._borrow_of(valor) is not None:
            return
        if not type_service.owns_resources(tipo, self.ctx.scope, self.ctx.table):
            return
        global_ = self._global_of(valor)
        if global_ is None:
            return
        ruta = _text_of(valor)
        verbo = "devolverla" if como == "return" else "lanzarla"
        leer = (f"; para dejarla leer, devuelve un puntero "
                f"('{format_type(tipo)} ptr') con 'return &{ruta};'"
                if como == "return" else "")
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{como} {ruta}': '{global_}' es una variable global de tipo con "
            f"destructor ('{format_type(tipo)}'), y {verbo} por valor "
            "entregaría una COPIA: la copia y la global serían dos dueños del "
            "mismo recurso, que se destruiría dos veces. Para entregarla, "
            f"'{como} move {ruta};' (la global queda movida){leer}",
            line=valor.ln, column=valor.col,
        ))

    def _global_of(self, expr) -> Optional[str]:
        """El nombre de la variable GLOBAL en la raíz de la ruta ``expr``
        (``g`` en ``g.a.b``; ``lib.g`` si es la de una librería), o ``None``
        si la raíz es local, un parámetro o no es una variable."""
        raiz = expr
        while isinstance(raiz, ast.MemberAccess):
            base = self._import_chain_symbol(raiz.obj)
            if base is not None:
                # 'lib.g': la variable es MIEMBRO de una librería importada
                miembro = (base.members or {}).get(raiz.member)
                if miembro is not None and miembro.kind is SymbolKind.VAR:
                    return _text_of(raiz)
                return None
            raiz = raiz.obj
        if not isinstance(raiz, ast.Identifier):
            return None
        simbolo = self.ctx.scope.resolve_value(raiz.name)
        if simbolo is None or simbolo.kind is not SymbolKind.VAR:
            return None
        if self.ctx.table.global_scope.values.get(raiz.name) is not simbolo:
            return None
        return raiz.name

    def _null_coalesce_ownership(self, node: ast.BinaryOp,
                                 contenido: Type) -> None:
        """``x ?? d`` COPIA el contenido de ``x``: con destructor es SEM032
        (y en un generico, una copia de ``T`` que decide la instancia)."""
        if _is_pointer(contenido):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(contenido, genericos):
            self._record_copy(contenido, node.left)
            return
        if not type_service.owns_resources(contenido, self.ctx.scope,
                                           self.ctx.table):
            return
        escrito = _name_text(node.left) or "x"
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{escrito} ?? ...' entregaria una COPIA del "
            f"contenido, de tipo '{contenido!r}', que tiene destructor: el "
            "original y la copia serian dos dueños del mismo recurso, que se "
            "destruiria dos veces. Desenvuelvelo con 'match', que lo PRESTA "
            "('match (x) { case null { ... } case v { ... } }')",
            line=node.ln, column=node.col,
        ))

    def _owner_assignment(self, node: ast.Assignment,
                             destino: Optional[Type]) -> None:
        """``destino = valor`` sobre algo que POSEE: el valor viejo muere.

        Sin esto ``a = R{...}`` perdia el destructor del ``R`` que habia (los
        dos motores solo soltaban su memoria). Se destruye por su tipo
        concreto (``drops_old``), despues de evaluar el nuevo: ``a = f(a)``
        todavia puede leerlo. Un puntero no posee lo que apunta y no destruye
        nada al reasignarse.

        Y asignar un dueño por NOMBRE lo copia: SEM032, como ligarlo (dentro
        de un generico lo decide la instancia: SEM038).
        """
        if destino is None or _is_pointer(destino):
            return
        genericos = self._generic_params()
        generico = bool(genericos) and type_service.mentions_param(destino, genericos)
        if not generico and not type_service.owns_resources(
                destino, self.ctx.scope, self.ctx.table):
            return
        node.drops_old = True
        valor = node.value
        if not self._is_place(valor):
            return
        if generico:
            self._record_copy(destino, valor)
            return
        nombre = _text_of(valor)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"se asigna '{nombre}', de tipo '{destino!r}', que tiene "
            "destructor: asignarlo dejaría DOS dueños del mismo recurso y lo "
            f"destruiría dos veces. Transfiérelo con 'move' ('= move "
            f"{nombre}') o toma un puntero si solo quieres leerlo",
            line=node.ln, column=node.col,
        ))

    def _owner_field(self, fname: str, valor,
                        tipo: Optional[Type]) -> None:
        """``T{ campo: x }`` con ``x`` un dueño POR NOMBRE lo copia: SEM032,
        la misma regla que ligarlo (en un generico, SEM038 en la instancia)."""
        if tipo is None or _is_pointer(tipo) or not self._is_place(valor):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(tipo, genericos):
            self._record_copy(tipo, valor)
            return
        if not type_service.owns_resources(tipo, self.ctx.scope, self.ctx.table):
            return
        nombre = _text_of(valor)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"el campo '{fname}' recibiría '{nombre}', de tipo '{tipo!r}', que "
            "tiene destructor: dejaría DOS dueños del mismo recurso. "
            f"Transfiérelo con 'move' ('{fname}: move {nombre}')",
            line=getattr(valor, "ln", 0), column=getattr(valor, "col", 0),
        ))

    def _owner_of_name(self, expr) -> Optional[str]:
        """Nombre CANONICO del tipo que nombra ``expr``, sea un tipo o un valor.

        Se prueba primero el namespace de TIPOS: un nombre que es tipo no deja
        de serlo porque exista una variable homónima (misma regla que
        ``bind_sizeof``)."""
        escrito = _name_text(expr)
        if escrito is None:
            return None
        resultado = type_service.lookup_type_path(escrito, self.ctx.scope)
        if resultado.status is type_service.TypeLookup.OK:
            return type_service.canonical_name(resultado.symbol, escrito)
        valor = self.ctx.scope.resolve_value(escrito) \
            if "." not in escrito else None
        if valor is None or valor.type is None:
            return None
        return core_nominal_name(self._canonical(valor.type))
