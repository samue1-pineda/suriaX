# Guía de desarrollo

Cómo se cambia el código de suriaX sin romperlo. Todo lo que dice esta guía
se puede **comprobar**: con una prueba, con un linter o con una herramienta.
Si algo no se puede comprobar, no es una regla de esta guía.

Calidad, aquí, significa una sola cosa: el código está verificado por una
prueba, por un linter o por un verificador, y nada falla en silencio.

## 1. Antes de un commit

Un solo comando corre todo lo que hay instalado y dice qué no pudo correr:

```bash
python utils/check.py            # todo
python utils/check.py --rapido   # sin bootstrap, diferencial ni documentación
```

| Qué | Cómo | Falla si… |
|---|---|---|
| La suite | `python test/main.py --todo` | una prueba falla, o un fallo conocido pasa con su marca puesta |
| Python | `python utils/lint_budget.py --only ruff,mypy` (configurados en `pyproject.toml`) | un archivo tiene más hallazgos que los anotados en `utils/lint_budget.json` |
| Esquema del HIR | `python utils/lint_budget.py --only buf` (`buf lint`, configurado en `buf.yaml`) | una regla de buf tiene más hallazgos que los anotados |
| Motores | `python utils/differential.py`: todo el corpus en el intérprete, la VM y el target web | un motor da otra cosa que el intérprete y la divergencia no está en `utils/differential_known.json` con su id de `c_errorstfix.md`, o una divergencia anotada ya no ocurre |
| C++ | build con `-Werror`/`/WX`; `clang-tidy`; ASan y UBSan si cambió C++ | un aviso del compilador, un hallazgo de clang-tidy o de un sanitizador |
| TypeScript | `tsc --noEmit` y `node --test test/web/*.test.ts` | un error de tipos o una prueba |
| Generados | `python utils/gen_hir_cpp.py --check` y `python tooling/vscode/generar.py --check` | lo generado no es lo que el generador produce hoy |
| Documentación | `sphinx-build -W` | un aviso de Sphinx (enlace roto, referencia que no existe) |

La deuda de ruff, mypy y buf anterior a esta guía se tolera, pero no puede crecer:
`utils/lint_budget.json` anota cuántos hallazgos tiene hoy cada archivo, y
un archivo nuevo empieza en cero. Cuando un archivo mejora,
`python utils/lint_budget.py --update` baja su número (y se niega a subir
ninguno).

Un cambio que solo debería tocar comentarios se comprueba con
`python utils/same_code.py --changed`: compara el AST de Python y los
tokens de C++, TypeScript y suriaX contra `HEAD`.

Lo que no se pudo correr (falta la herramienta, falta el binario de la VM)
se dice en el resumen, con el motivo. Una verificación omitida no cuenta
como pasada.

## 2. Ningún error en silencio

Recuperarse de un error está bien; esconderlo, no. Los linters vigilan lo
que pueden (ruff: `BLE001`, `S110`, `SIM105`; mypy: `warn_return_any`) y las
pruebas, el resto:

- Sin `except: pass`, ni `except Exception` que descarte la causa.
- Sin valores por defecto que tapen un fallo (`None`, `0`, `""`, una
  configuración por defecto) sin un diagnóstico que diga qué falló.
- Un *fallback* (de un motor a otro, de la memoria nativa a Python) deja
  constancia de por qué se tomó.
- Un `default:`/`else` que no sabe manejar un caso lo rechaza con un
  código; no sigue como si nada. En TypeScript, el `switch` sobre una unión
  termina en una comprobación `never` que `tsc` verifica.
- El compilador acumula diagnósticos con código y posición; un error
  interno es `ICE000`, nunca un traceback suelto.

## 3. Las pruebas

- **Toda corrección trae su prueba de regresión**, y toda función nueva, la
  suya.
- **Una prueba afirma lo correcto**, nunca lo de hoy por ser lo de hoy. Si el
  compilador todavía falla, la prueba lleva `@known_issue("<id>", motivo)`
  con el id de su entrada en `c_errorstfix.md`. El runner la cuenta como
  "fallo conocido", y la corrida falla el día que pase con la marca puesta.
- **Una prueba que no se ejecutó no pasa:** se omite con
  `helpers.omitir(motivo)`, nunca con `return`.
- **Un esperado no sale de la salida de hoy.** Un golden que falta es un
  fallo; regenerarlo (`SURIAX_UPDATE_GOLDEN=1`) cuenta como omitida y el
  diff se revisa a mano.
- **Una aserción acepta un solo resultado.** `assert "SEM011" in err or
  "AST005" in err` acepta un error cualquiera.
- **Una prueba que podría no comprobar nada falla en ese caso**: si recorre
  una lista, comprueba que la lista no está vacía.
- **Lo correcto, entre motores, es el intérprete.** La VM y el target web se
  prueban comparando el mismo `.phir` con él (salida, código de salida y
  códigos de error).

## 4. Cambiar código sin romperlo

- **Un refactor no cambia el comportamiento**, y se demuestra:
  - mover código: el AST (Python) o los tokens (C++, TS) son los mismos
    antes y después, salvo los nombres y los comentarios que se movieron;
  - partir un módulo: la suite del área da lo mismo; un generador produce
    el mismo archivo byte a byte;
  - código de la VM: las pruebas `backend` contra la VM de antes y la de
    después, en Release, ASan y UBSan, con el mismo resultado.
- **Lo que mide rendimiento se mide**: `python utils/bench/bench_vm.py`,
  con corridas alternadas entre la versión vieja y la nueva y el ruido de la
  máquina medido (el mismo binario contra una copia de sí mismo). Una
  diferencia dentro del ruido no es una diferencia.
- **Pasos chicos y verificados.** Cada paso pasa la verificación antes del
  siguiente; si un paso rompe algo, se arregla en ese paso.
- **Un cambio de contrato** (el HIR, la CLI, el formato de configuración, la
  gramática) actualiza en el mismo commit a todos sus consumidores: la V0,
  el intérprete, la VM, el target web y la V1, o los hace rechazarlo con su
  código.

## 5. Comentarios

Como en LLVM: el código se explica con nombres claros; el comentario dice lo
que el código no puede decir.

- **Cada archivo empieza con una línea** que dice qué hace.
- **La API pública lleva su docstring** (Python), `///` (C++) o `/** */`
  (TypeScript): qué hace, qué recibe, qué devuelve, qué errores da.
- **Un comentario en línea** explica un invariante, un caso límite o por qué
  no se hizo lo evidente. Nunca repite lo que el código ya dice.
- **Nada de historia en el código**: ni "antes…", ni "lote 7", ni quién
  decidió qué. Eso está en git y en el CHANGELOG.
- **El porqué de diseño** (por qué esta representación, qué se descartó y a
  qué costo) vive en la documentación interna del componente,
  `docs/internals/<componente>.md`. Es la mitad de la lección en un
  compilador para aprender, y ahí se lee de corrido.

## 6. Nombres e idioma

- Identificadores nuevos en inglés; documentación y comentarios en español.
- `c_errorstfix.md` cita funciones y archivos, nunca números de línea: las
  líneas cambian con cada edición.

## 7. Herramientas

`requirements.txt` fija las versiones exactas de lo que usa la verificación;
Dependabot propone los cambios. Una herramienta nueva se audita antes de
usarla: quién la publica, sus dependencias, sus scripts de instalación y el
hash del paquete.
