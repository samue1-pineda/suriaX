"""Expresiones, literales, hooks y temporales."""

from __future__ import annotations

from .types import format_type


class ExpressionsPrintMixin:
    __slots__ = ()

    # -- expresiones ----------------------------------------------------- #
    def expr(self, e) -> str:
        """La expresion, con su marca de AZUCAR si la vista la pide."""
        texto = self._expr(e)
        marca = self.marcas.get((e.ln, e.col, e.WhichOneof("node"))) if self.marcas else None
        return f"{texto}  ⟨azúcar: {marca}⟩" if marca else texto

    def _cites_source(self, s, indent: int) -> None:
        """Antes de una sentencia con azucar, la linea tal como se escribio."""
        if not self.marcas or s.ln in self._citadas:
            return
        if not any(ln == s.ln for (ln, _col, _n) in self.marcas):
            return
        self._citadas.add(s.ln)
        if 0 < s.ln <= len(self.lineas):
            self.line(f"// fuente {s.ln}: {self.lineas[s.ln - 1].strip()}",
                      indent=indent)

    def _expr(self, e) -> str:
        """Expresión -> una sola línea, con el tipo resuelto como sufijo.

        El sufijo ``:tipo`` solo aparece donde APORTA: en un literal el tipo
        es evidente y ensucia; en una llamada o una variable es la
        información que se vino a buscar.
        """
        which = e.WhichOneof("node")
        text = self._expr_text(e, which)
        tipo = self._type_suffix(e.type_id)
        if tipo and which not in ("literal", "struct_literal", "identifier",
                                  "lambda_expr"):
            return f"{text}:{tipo}"
        return text

    def _type_suffix(self, type_id: int) -> str:
        """El tipo como SUFIJO de una expresion. Un tipo funcion va entre
        parentesis: sin ellos, 'f:fn(int) -> int(3)' no deja ver donde
        termina el tipo y empieza la llamada."""
        typ = self.type_of(type_id)
        return f"({typ})" if typ.startswith("fn(") else typ

    def _expr_text(self, e, which: str) -> str:
        if which == "literal":
            return self._literal(e.literal)
        if which == "identifier":
            tipo = self._type_suffix(e.type_id)
            return f"{e.identifier.name}:{tipo}" if tipo else e.identifier.name
        if which == "binary":
            return (f"({self.expr(e.binary.left)} {e.binary.op} "
                    f"{self.expr(e.binary.right)})")
        if which == "unary":
            return f"({e.unary.op} {self.expr(e.unary.operand)})"
        if which == "assignment":
            return (f"{self.expr(e.assignment.target)} = "
                    f"{self.expr(e.assignment.value)}"
                    + ("  ⟨destruye el viejo⟩" if e.assignment.drops_old else ""))
        if which == "call":
            args = ", ".join(self.expr(a) for a in e.call.args)
            call = f"{self.expr(e.call.callee)}({args})"
            return call + self._hook(e.call.hook) + self._temp(e.call.temp_drop)
        if which == "index":
            return f"{self.expr(e.index.obj)}[{self.expr(e.index.index)}]"
        if which == "member":
            return f"{self.expr(e.member.obj)}.{e.member.member}"
        if which == "cast_expr":
            destino = format_type(e.cast_expr.type, self.pb)
            return (f"cast<{destino}>({self.expr(e.cast_expr.value)})"
                    f"{self._hook(e.cast_expr.hook)}")
        if which == "sizeof":
            return (f"sizeof({format_type(e.sizeof.type, self.pb)})"
                    f"{self._hook(e.sizeof.hook)}")
        if which == "move_expr":
            return f"move {self.expr(e.move_expr.operand)}"
        if which == "addr_of":
            marca = "&mut " if e.addr_of.mut else "&"
            return f"{marca}{self.expr(e.addr_of.operand)}"
        if which == "struct_literal":
            campos = ", ".join(
                f"{name}: {self.expr(value)}"
                for name, value in zip(e.struct_literal.field_names,
                                       e.struct_literal.values))
            return (f"{e.struct_literal.type_name}{{{campos}}}"
                    + self._temp(e.struct_literal.temp_drop))
        if which == "lambda_expr":
            # la FIRMA en linea (ya es su tipo); el cuerpo, debajo
            self._lambdas.append(e)
            lam = e.lambda_expr
            params = ", ".join(f"{self.type_of(p.type_id)} {p.name}"
                               for p in lam.params)
            ret = self.type_of(lam.return_type_id) or "void"
            return f"lambda({params}) -> {ret}"
        if which == "interp":
            partes = []
            for part in e.interp.parts:
                if part.WhichOneof("part") == "text":
                    partes.append(part.text)
                else:
                    formato = ("!r" if part.repr else "") + \
                        (":" + part.spec if part.spec else "")
                    partes.append("{" + self.expr(part.expr) + formato + "}")
            return 'f"' + "".join(partes) + '"'
        return f"<{which or 'vacío'}>"

    def _literal(self, lit) -> str:
        which = lit.WhichOneof("value")
        if which == "str_value":
            return f'"{lit.str_value}"' if lit.kind == "str" else f"'{lit.str_value}'"
        if which == "int_value":
            return str(lit.int_value)
        if which == "float_value":
            return repr(lit.float_value)
        if which == "bool_value":
            return "true" if lit.bool_value else "false"
        return "null"

    def _hook(self, hook) -> str:
        """Anotación del hook enlazado: la decisión que tomó la Semántica y
        que el intérprete ejecuta sin volver a decidir."""
        if not hook.owner_type:
            return ""
        nombre = hook.hook_name or self._hook_kind_name(hook.kind)
        return f"  ⟨hook {nombre} de {hook.owner_type}⟩"

    def _temp(self, hook) -> str:
        """El ``__free__`` de un valor que POSEE recursos y que nadie recibe:
        el frontend lo ata a la expresión para que muera al terminar la
        sentencia. Se marca distinto del hook disparado por la sintaxis
        porque responde a otra pregunta."""
        if not hook.owner_type:
            return ""
        nombre = hook.hook_name or self._hook_kind_name(hook.kind)
        return f"  ⟨temporal {nombre} de {hook.owner_type}⟩"

    def _hook_kind_name(self, kind: int) -> str:
        cached = self._kind_names.get(kind)
        if cached is None:
            cached = "__" + self.pb.HookKind.Name(kind).lower() + "__"
            self._kind_names[kind] = cached
        return cached
