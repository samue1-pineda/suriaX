/**
 * El estado del módulo en curso: su pool de tipos (esquema 2) o el pool que
 * se va formando (esquema 1), y las consultas que resuelven un tipo con él.
 */
import { type Type, typeKey } from "../schema.ts";
import { Reader } from "../wire.ts";
import { HIRLoadError } from "./common.ts";
import { decodeType } from "./symbols.ts";

/**
 * Pool de tipos del módulo que se está decodificando (esquema v2).
 *
 * Vive en el módulo, y no como parámetro de las ~40 funciones de decodificado,
 * a propósito: el pool es una propiedad del `Module` que se está leyendo, no
 * de cada nodo, y pasarlo a mano habría tocado toda la superficie del lector
 * para no cambiar ni una de sus formas de salida. `decodeModule` lo instala y
 * lo restaura, así que anidar decodificados es seguro.
 *
 * Lo importante: el pool NO se filtra al resto del backend. `Expr.restype`
 * sigue siendo un `Type | null` ya resuelto, así que el DCE, el lowering y los
 * emisores no saben —ni tienen por qué saber— que el HIR los pliega.
 */
export const pools: Pools = { type: [], v1: null };

/**
 * ESQUEMA 1: el pool que se va formando con los tipos inline, o `null` si el
 * módulo en curso es del 2. Mismo patrón que `pools.type` (lo instala y
 * restaura `decodeModule`).
 *
 * El modelo no expone el pool —`restype` & co. ya son `Type`—, pero
 * `EnumItem.payloadTypeIds` sí son índices. Para que un v1 se decodifique al
 * MISMO módulo que su v2, los tipos inline entran al pool en el orden del
 * emisor (`emmit_IR._type_id`): el de cada nodo antes que el de sus hijos y,
 * en una lambda, parámetros, retorno y cuerpo (ver `prescanLambdaV1`). Es la
 * misma regla que `compiler/suriax_hir/schema_v1/` y `backend/src/schema_v1.cpp`.
 */
interface Pools {
  /** El pool de tipos del módulo en curso (esquema 2). */
  type: readonly (Type | null)[];
  /** El pool del esquema 1 que se va formando, o `null` si el módulo es del 2. */
  v1: { readonly ids: Map<string, number> } | null;
}

/**
 * Primera pasada: la versión del esquema (campo 1) y el pool (campo 6).
 *
 * Hace falta porque los `items` (campo 4) van antes que el pool en el wire, y
 * un nodo no se puede resolver sin él; y porque un nodo del esquema 1 se lee
 * distinto (tipo inline). Saltar el resto es barato: de un campo delimitado
 * solo se lee la longitud y se avanza.
 */
export function scanHeader(bytes: Uint8Array): { version: number; pool: (Type | null)[] } {
  const pool: (Type | null)[] = [];
  let version = 0;
  const r = new Reader(bytes);
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 50) pool.push(r.readMessage(decodeType));
    else if (tag === 8) version = r.readUint32();
    else r.skip(tag);
  }
  return { version, pool };
}

/** Índice del pool -> tipo. 0 (o fuera de rango) = sin tipo anotado. */
export function pooledType(id: number): Type | null {
  if (pools.v1 !== null) throw mixedSchemas("un índice de tipo");
  if (id <= 0 || id >= pools.type.length) return null;
  return pools.type[id];
}

/**
 * ESQUEMA 1: un tipo INLINE. Lo registra en el pool del v1 (para numerar los
 * payloads como el emisor) y lo devuelve; el tipo vacío es "sin tipo", igual
 * que `type_id = 0` en el 2.
 */
export function inlineType(type: Type): Type | null {
  return v1TypeId(type) === 0 ? null : type;
}

/** ESQUEMA 1: el índice que el tipo tendría en el pool del 2. */
export function v1TypeId(type: Type): number {
  const pool = pools.v1!;
  const key = typeKey(type);
  if (key === "") return 0;
  let id = pool.ids.get(key);
  if (id === undefined) {
    id = pool.ids.size + 1; // 0 queda para el tipo vacío
    pool.ids.set(key, id);
  }
  return id;
}

/** Un `.phir` que mezcla los dos esquemas: mal formado, nunca "casi un v2". */
export function mixedSchemas(what: string): HIRLoadError {
  return new HIRLoadError(
    `es del esquema 1 pero trae ${what} (propio del esquema 2): el archivo ` +
      "mezcla los dos esquemas",
  );
}
