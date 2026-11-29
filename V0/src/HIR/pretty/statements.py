"""Bloques, sentencias e if."""

from __future__ import annotations

from .types import format_type


class StatementsPrintMixin:
    __slots__ = ()

    # -- sentencias ------------------------------------------------------ #
    def block(self, b, indent: int) -> None:
        for stmt in b.statements:
            self.stmt(stmt, indent)
        # Los drops los INSERTA el compilador al cerrar el bloque: nadie los
        # escribe. Verlos es la única forma de contestar "¿qué decidió el
        # frontend que hay que destruir aquí?" sin leer el protobuf crudo —
        # y en un lenguaje cuyo modelo de memoria es la característica
        # principal, esa es justo la pregunta.
        for drop in b.drops:
            como = "  ⟨por su tipo⟩" if drop.by_type else self._hook(drop.hook)
            self.line(f"drop {'.'.join(drop.path)}{como}", indent=indent)

    def stmt(self, s, indent: int) -> None:
        which = s.WhichOneof("node")
        ln, col = s.ln, s.col
        self._cites_source(s, indent)
        marca = self.marcas.get((ln, col, which)) if self.marcas else None
        if marca:
            self.line(f"⟨azúcar: {marca}⟩", indent=indent)

        if which == "var_decl":
            v = s.var_decl
            tipo = self.type_of(v.type_id)
            cabeza = f"{v.qualifier or 'var'} {tipo + ' ' if tipo else ''}{v.name}"
            if v.HasField("value"):
                self.line(f"{cabeza} = {self.expr(v.value)}", ln=ln, col=col,
                          indent=indent)
            else:
                self.line(cabeza, ln=ln, col=col, indent=indent)
        elif which == "expr_stmt":
            self.line(self.expr(s.expr_stmt.expr), ln=ln, col=col, indent=indent)
        elif which == "return_stmt":
            valor = (f" {self.expr(s.return_stmt.value)}"
                     if s.return_stmt.HasField("value") else "")
            # 'transfers': la propiedad pasa al llamador y el ámbito que lo
            # tenía NO debe destruirlo. Es una decisión del frontend, y sin
            # verla los drops de arriba parecen incompletos.
            marca = "  ⟨transfiere⟩" if s.return_stmt.transfers else ""
            self.line(f"return{valor}{marca}", ln=ln, col=col, indent=indent)
        elif which == "if_stmt":
            self._if(s.if_stmt, indent, ln, col)
        elif which == "while_stmt":
            self.line(f"while {self.expr(s.while_stmt.condition)}", ln=ln,
                      col=col, indent=indent)
            self.block(s.while_stmt.body, indent + 1)
        elif which == "match_stmt":
            self.line(f"match {self.expr(s.match_stmt.subject)}", ln=ln,
                      col=col, indent=indent)
            for arm in s.match_stmt.cases:
                self.line(f"case {self.expr(arm.pattern)}", indent=indent + 1)
                self.stmt(arm.body, indent + 2)
        elif which == "block":
            self.line("{", ln=ln, col=col, indent=indent)
            self.block(s.block, indent + 1)
            self.line("}", indent=indent)
        elif which == "break_stmt":
            self.line("break", ln=ln, col=col, indent=indent)
        elif which == "continue_stmt":
            self.line("continue", ln=ln, col=col, indent=indent)
        elif which == "move_stmt":
            self.line(f"move {self.expr(s.move_stmt.target)}", ln=ln, col=col,
                      indent=indent)
        elif which == "free_stmt":
            self.line(f"free {self.expr(s.free_stmt.target)}"
                      f"{self._hook(s.free_stmt.hook)}", ln=ln, col=col,
                      indent=indent)
        elif which == "throw_stmt":
            self.line(f"throw {self.expr(s.throw_stmt.value)}", ln=ln, col=col,
                      indent=indent)
        elif which == "expect_stmt":
            self.line(f"expect {self.expr(s.expect_stmt.condition)}", ln=ln, col=col,
                      indent=indent)
            if s.expect_stmt.HasField("body"):
                self.block(s.expect_stmt.body, indent + 1)
        elif which == "try_stmt":
            self.line("try", ln=ln, col=col, indent=indent)
            self.block(s.try_stmt.try_block, indent + 1)
            # las ramas se prueban EN ORDEN y el filtro es opcional: una rama
            # sin 'type' atrapa cualquier valor. Imprimir el tipo importa
            # porque es lo que decide cuál rama gana.
            for rama in s.try_stmt.catches:
                filtro = (f"{format_type(rama.type, self.pb)} "
                          if rama.HasField("type") else "")
                self.line(f"catch ({filtro}{rama.name})", indent=indent)
                self.block(rama.block, indent + 1)
            if s.try_stmt.HasField("finally_block"):
                self.line("finally", indent=indent)
                self.block(s.try_stmt.finally_block, indent + 1)
        elif which == "type_decl":
            t = s.type_decl
            valor = f" = {self.expr(t.value)}" if t.HasField("value") else ""
            self.line(f"{t.qualifier or 'const'} type {t.name}{valor}", ln=ln,
                      col=col, indent=indent)
        elif which == "import_binding":
            b = s.import_binding
            miembro = f".{b.member}" if b.member else ""
            self.line(f"bind {b.name} <- {b.lib}{miembro}", ln=ln, col=col,
                      indent=indent)
        else:
            self.line(f"<{which or 'vacío'}>", ln=ln, col=col, indent=indent)

    def _if(self, node, indent: int, ln: int, col: int) -> None:
        self.line(f"if {self.expr(node.condition)}", ln=ln, col=col,
                  indent=indent)
        self.block(node.then_block, indent + 1)
        rama = node.WhichOneof("else_branch")
        if rama == "else_block":
            self.line("else", indent=indent)
            self.block(node.else_block, indent + 1)
        elif rama == "else_if":
            self.line("else if " + self.expr(node.else_if.condition),
                      indent=indent)
            self.block(node.else_if.then_block, indent + 1)
            self._if_tail(node.else_if, indent)

    def _if_tail(self, node, indent: int) -> None:
        rama = node.WhichOneof("else_branch")
        if rama == "else_block":
            self.line("else", indent=indent)
            self.block(node.else_block, indent + 1)
        elif rama == "else_if":
            self.line("else if " + self.expr(node.else_if.condition),
                      indent=indent)
            self.block(node.else_if.then_block, indent + 1)
            self._if_tail(node.else_if, indent)
