/**
 * DCE — *dead code elimination* sobre el HIR.
 *
 * Primera optimización del target web. Corre sobre el HIR **ya
 * deserializado y ya validado por la política**, antes del codegen, y
 * devuelve un módulo NUEVO (el de entrada no se toca: las pasadas se
 * encadenan sin que ninguna pise a la anterior).
 *
 * Elimina cuatro cosas, en orden de rentabilidad:
 *
 *  1. **declaraciones inalcanzables** — funciones, structs y enums que
 *     ningún camino desde las raíces referencia. En el web esto es lo que
 *     más pesa: una librería aporta su unidad entera y el programa usa tres
 *     funciones;
 *  2. **código tras un terminador** — lo que sigue a `return`/`break`/
 *     `continue`/`throw` dentro del mismo bloque no se ejecuta nunca;
 *  3. **expresiones-sentencia sin efectos** — `x + 1;` como sentencia;
 *  4. **variables locales nunca leídas** con inicializador puro.
 *
 * ### Qué NO hace (a propósito)
 * No pliega condiciones constantes ni propaga copias: eso es otra pasada,
 * con otras pruebas. Y sobre todo, **no adivina pureza**: toda llamada es
 * impura, y también lo es todo lo que pueda despachar un hook de usuario
 * (`v[i]` -> `__index__`, `a == b` entre nominales -> `__eq__`,
 * `cast<T>(x)` con `__cast__`). Un DCE que se equivoca no "optimiza de
 * más": borra un `print`.
 *
 * ### Punto fijo
 * Borrar una sentencia puede dejar muerta una variable, y borrar una
 * función puede dejar inalcanzable a otra. Las rondas se repiten hasta que
 * nada cambia (con tope, {@link DEFAULT_MAX_ROUNDS}); en la práctica
 * convergen en dos o tres.
 */

export { DEFAULT_MAX_ROUNDS, type DceOptions, type DceStats, type DceResult } from "./dce/options.ts";
export { isPure } from "./dce/purity.ts";
export { crossUnitRoots, eliminateDeadCode } from "./dce/pass.ts";
export { type ImageDceResult, eliminateDeadCodeInImage, formatStats } from "./dce/image.ts";
