# `runtime/interpreter` — intérprete tree-walk sobre el HIR

Ejecuta el HIR (`.phir`) de un programa: es el target `interp`, el oráculo
de las pruebas diferenciales contra la VM y la base del depurador.

```
python compiler/main.py programa.srcx --run interpreter
python runtime/interpreter/main.py dumps/programa.srcx.phir --exec
```

Diseño y decisiones: [`docs/source/internals/interpreter.md`](../../docs/source/internals/interpreter.md).
