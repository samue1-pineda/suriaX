/**
 * Deserializador del HIR: bytes de un `.phir` -> {@link Module}.
 *
 * Es la contraparte exacta de `compiler/suriax_hir/emmit_IR/` y el equivalente web
 * de `runtime/interpreter/loader/`. Mismo contrato que el loader del
 * intérprete:
 *
 *  1. parsear los bytes como `Module`;
 *  2. **fail-fast de esquema**: una `schema_version` que este lector no
 *     conoce se rechaza ANTES de mirar el contenido — nunca interpretar
 *     bytes con un layout desconocido;
 *  3. dejar el árbol listo para indexar (`link.ts`), sin ejecutar nada.
 *
 * Estructura: **un decoder explícito por message**, con `switch` sobre el
 * *tag* completo (`(campo << 3) | wire`). Es la misma decisión que tomó el
 * emisor Python al descartar la reflexión: el mapeo tiene casos especiales
 * (`oneof`, `map`, presencia) que un decoder genérico complica más de lo
 * que ahorra, y aquí además el `switch` compila a una tabla de saltos.
 *
 * Ningún campo del esquema es "packed": todos los `repeated` del HIR son de
 * `message` o de `string`, que nunca se empaquetan. Por eso basta con
 * despachar el tag completo; cualquier tag que no esté en la tabla se salta
 * (compatibilidad hacia adelante dentro de una misma `schema_version`).
 */

export { SUPPORTED_SCHEMA_VERSIONS, HIRLoadError } from "./decode/common.ts";

export { decodeModule, loadModule } from "./decode/module.ts";
