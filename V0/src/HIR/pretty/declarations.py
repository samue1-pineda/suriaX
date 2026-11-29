"""Declaraciones y funciones."""

from __future__ import annotations



class DeclarationsPrintMixin:
    __slots__ = ()

    # -- declaraciones --------------------------------------------------- #
    def decl(self, d) -> None:
        which = d.WhichOneof("node")
        if which == "function":
            self._function(d.function, d.ln, d.col)
        elif which == "struct_decl":
            campos = ", ".join(f"{self.type_of(f.type_id)} {f.name}"
                               for f in d.struct_decl.fields)
            self.line(f"struct {d.struct_decl.name} {{ {campos} }}", ln=d.ln,
                      col=d.col)
            self.out.write("\n")
        elif which == "enum_decl":
            # Una variante con PAYLOAD no es un entero sino un constructor que
            # se invoca. Escribir sus tipos es lo que distingue 'Numero(int)'
            # de un 'Numero' auto-numerado — sin ellos las dos formas del enum
            # se leen igual, que es justo lo que el esquema evita.
            items = ", ".join(
                item.name
                + ("(" + ", ".join(self.type_of(t) for t in item.payload_type_ids) + ")"
                   if item.payload_type_ids
                   else (f" = {self.expr(item.value)}"
                         if item.HasField("value") else ""))
                for item in d.enum_decl.items)
            self.line(f"enum {d.enum_decl.name} {{ {items} }}", ln=d.ln, col=d.col)
            self.out.write("\n")
        elif which == "import_directive":
            i = d.import_directive
            alias = f" as {i.alias}" if i.alias else ""
            self.line(f"import {i.lib}{alias}   -> unidad '{i.unit}', liga "
                      f"'{i.binding}'", ln=d.ln, col=d.col)
        elif which == "from_directive":
            f = d.from_directive
            alias = f" as {f.alias}" if f.alias else ""
            self.line(f"from {f.lib} import {f.name}{alias}   -> unidad "
                      f"'{f.unit}'", ln=d.ln, col=d.col)
        elif which == "export_directive":
            e = d.export_directive
            paquete = "package " if e.package else ""
            self.line(f"export {paquete}as {e.alias}", ln=d.ln, col=d.col)
        elif which == "extern_block":
            lineas = d.extern_block.raw.count("\n") + 1
            self.line(f"extern {d.extern_block.target} {{ … {lineas} líneas }}",
                      ln=d.ln, col=d.col)
        elif which == "test_decl":
            self.line(f'test "{d.test_decl.name}"', ln=d.ln, col=d.col)
            self.block(d.test_decl.body, 1)
            if d.test_decl.HasField("errfinally"):
                self.line("errfinally")
                self.block(d.test_decl.errfinally, 1)
            if d.test_decl.HasField("finally_block"):
                self.line("finally")
                self.block(d.test_decl.finally_block, 1)
            self.out.write("\n")
        elif which == "statement":
            self.stmt(d.statement, 0)
        else:
            self.line(f"<{which or 'vacío'}>", ln=d.ln, col=d.col)

    def _function(self, fn, ln: int, col: int) -> None:
        params = ", ".join(f"{self.type_of(p.type_id)} {p.name}"
                           for p in fn.params)
        retorno = self.type_of(fn.return_type_id) or "void"
        marca = ""
        if fn.decorator:
            marca += f"@{fn.decorator} "
        if fn.dunder:
            marca += "dunder "
        if not fn.HasField("body"):
            self.line(f"{marca}fn {fn.name}({params}) -> {retorno};   "
                      f"(prototipo: lo aporta el host)", ln=ln, col=col)
            self.out.write("\n")
            return
        self.line(f"{marca}fn {fn.name}({params}) -> {retorno}", ln=ln, col=col)
        self.block(fn.body, 1)
        self.out.write("\n")
