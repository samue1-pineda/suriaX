# Fallos conocidos

Una prueba por cada error abierto de [`c_errorstfix.md`](../../c_errorstfix.md)
que ya se puede comprobar solo. Cada una afirma lo **correcto** y lleva la
marca `@known_issue("<id>", motivo)` con el id de su entrada. Para la VM y
el target web, lo correcto es dar lo mismo que el intérprete.

El runner las trata así (ver `test/helpers.py::known_issue`):

| Resultado de la prueba | Cómo cuenta |
|---|---|
| Falla una aserción | **fallo conocido** (◇): ni pasada ni fallida; se lista con su id |
| Pasa | **fallida**: el error se arregló; quita la marca y cierra la entrada |
| Falla con otra excepción | **fallida**: un crash distinto no se esconde detrás de la marca |
| El id no existe en `c_errorstfix.md` | **fallida** |

```bash
python test/main.py known_issues      # corre con la suite de siempre
```

## Qué hay

| Archivo | Qué comprueba |
|---|---|
| `test_known_vm.py` | El mismo `.phir`, en la VM y en el intérprete, da la misma salida, código de salida y códigos de error |
| `test_known_web.py` | Lo mismo con el target web |
| `test_known_decisions.py` | Lo que una decisión de diseño ya fijó y el compilador todavía no hace; aquí el oráculo es la norma decidida, no el intérprete |
| `known_issues_support.py` | Compilar un programa de `programs/` y comparar los motores; generar una prueba por caso |
| `programs/` | El programa mínimo de cada entrada (también los que todavía no son prueba) |
| `run.sh` | Reproducir una entrada a mano: `bash test/known_issues/run.sh <programa> [i] [c] [w] [v1]` |
| `tools/` | Reproducir a mano las entradas del depurador (`dap.py`, `dap2.py`) y del LSP (`lsp_t.py`) |

Una entrada entra aquí solo si su defecto se ve en lo que se compara. Si no
(un mensaje que no nombra el archivo, el verificador de propiedad que no
bloquea), una comparación la daría por arreglada sin estarlo: necesita su
propia aserción, y mientras no la tenga se reproduce a mano.
