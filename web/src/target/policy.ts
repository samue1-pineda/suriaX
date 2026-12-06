// Política del target web: qué no puede ejecutar, como datos; la hace cumplir `restrictions.ts`.

/**
 * Capacidades del lenguaje que el target web contiene. El valor es el que
 * aparece en los mensajes y en los reportes.
 */
export const Capability = {
  /** `#extern cpp { ... }`: exigiría un toolchain C++ en el navegador. */
  EXTERN_CPP: "extern-cpp",
  /** Tipos puntero (`ptr T`, `ptr mutable T`) en firmas, campos y bindings. */
  POINTERS: "pointers",
  /** `&x`: JS no expone direcciones. */
  ADDRESS_OF: "address-of",
  /** `free x;`: no hay liberación manual sobre el GC de JS. */
  MANUAL_FREE: "manual-free",
  /** Hooks del modelo de memoria: `__free__` y `__sizeof__`. */
  MEMORY_HOOKS: "memory-hooks",
  /** `move x;` y la invalidación del origen en runtime. */
  MOVE: "move",
  /** `sizeof(T)`: depende del layout nativo, que el web no fija. */
  SIZEOF: "sizeof",
} as const;
export type Capability = (typeof Capability)[keyof typeof Capability];

/** Explicación estable de por qué una capacidad está contenida. */
export const CAPABILITY_REASON: ReadonlyMap<Capability, string> = new Map([
  [Capability.EXTERN_CPP,
   "el target web no compila C++: '#extern cpp' viaja en el HIR pero no tiene " +
   "traducción a JS/WASM en esta versión"],
  [Capability.POINTERS,
   "el target web no representa punteros todavía: JS no tiene direcciones y la " +
   "emulación con celdas cambiaría la semántica de 'ptr mutable'"],
  [Capability.ADDRESS_OF,
   "'&x' produce un puntero, y el target web aún no representa punteros"],
  [Capability.MANUAL_FREE,
   "'free' libera memoria manualmente; en el target web la memoria la gestiona " +
   "el runtime de JS"],
  [Capability.MEMORY_HOOKS,
   "los hooks del modelo de memoria (__free__/__sizeof__) dependen del " +
   "runtime nativo (ownership + pybind11), que no viaja al web"],
  [Capability.MOVE,
   "move-semantics exige invalidar el origen en runtime; el target web aún no " +
   "lo hace cumplir y ejecutarlo daría un programa con otra semántica"],
  [Capability.SIZEOF,
   "'sizeof' depende del layout nativo del tipo, que el target web no fija"],
]);

/**
 * Unidad permitida y **confiable**: su implementación la aporta el host, así
 * que no se traduce ni se revisa por dentro.
 */
export interface TrustedUnit {
  /** Alias de la unidad, tal como lo resuelve el linker (`IO.stdp`). */
  readonly alias: string;
  /** Prototipos que el host implementa (`__write__`). */
  readonly hostPrimitives: readonly string[];
}

/** Política completa del target. */
export interface Policy {
  readonly name: string;
  /** Capacidades HABILITADAS. Todo lo que no esté aquí, se rechaza. */
  readonly allowed: ReadonlySet<Capability>;
  /** Unidades importables, en minúsculas (la comparación ignora mayúsculas). */
  readonly allowedUnits: ReadonlySet<string>;
  /**
   * `true` = cualquier librería puede importarse y `allowedUnits` se ignora.
   * Una lista vacía significa *ninguna* librería, no todas.
   */
  readonly allowAllUnits: boolean;
  /** Unidades cuya implementación aporta el host (no se traducen ni se revisan). */
  readonly trustedUnits: ReadonlyMap<string, TrustedUnit>;
  /**
   * Por qué se deniega un PAQUETE (clave: su nombre en minúsculas, `sistema`
   * para `sistema.archivos`): "todavía no" o "nunca". Opcional.
   */
  readonly deniedReasons?: ReadonlyMap<string, string>;
}

/** Clave de comparación de una unidad/librería (los alias no distinguen caja). */
export function unitKey(name: string): string {
  return name.trim().toLowerCase();
}

/** Las unidades del paquete `IO`: las implementa el host con `__write__`. */
const IO_UNITS: readonly TrustedUnit[] = [
  { alias: "IO", hostPrimitives: [] },
  { alias: "IO.stdp", hostPrimitives: ["__write__"] },
  { alias: "IO.stdpf", hostPrimitives: ["__write__"] },
];

/**
 * **Perfil del target web v1.** Ninguna capacidad habilitada y cualquier
 * librería importable: decide la capacidad, no la identidad de la unidad.
 * `IO` es confiable.
 */
export const WEB_V1_POLICY: Policy = {
  name: "web-v1",
  allowed: new Set<Capability>(),
  allowedUnits: new Set(IO_UNITS.map((u) => unitKey(u.alias))),
  allowAllUnits: true,
  trustedUnits: new Map(IO_UNITS.map((u) => [unitKey(u.alias), u])),
};

/** Librerías que el playground deja importar, unidad a unidad y sin comodines. */
const PLAYGROUND_UNITS: readonly string[] = [
  "IO", "IO.stdp", "IO.stdpf",
  "math", "math.basic", "math.constants",
  "excepciones",
];

const POINTERS_PENDING =
  "su implementación usa punteros, que el target web todavía no representa; " +
  "entrará cuando el target los soporte";

/**
 * **Perfil del playground.** El de `web-v1` más una lista blanca de
 * librerías; `deniedReasons` distingue "nunca" (`sistema`) de "todavía no".
 */
export const PLAYGROUND_POLICY: Policy = {
  name: "playground",
  allowed: new Set<Capability>(),
  allowedUnits: new Set(PLAYGROUND_UNITS.map(unitKey)),
  allowAllUnits: false,
  trustedUnits: new Map(IO_UNITS.map((u) => [unitKey(u.alias), u])),
  deniedReasons: new Map([
    ["sistema",
     "el playground no tiene archivos, procesos ni rutas: el programa no se " +
     "ejecuta en una máquina con sistema de archivos"],
    ["mem", "la memoria manual depende del runtime nativo, que no viaja al web"],
    ["text", POINTERS_PENDING],
    ["array", POINTERS_PENDING],
    ["collections", POINTERS_PENDING],
    ["d_types",
     "sus tipos declaran '__sizeof__', que depende del layout nativo"],
  ]),
};

/** Perfil sin contención: todo permitido. Para pruebas, no para producción. */
export const UNRESTRICTED_POLICY: Policy = {
  name: "unrestricted",
  allowed: new Set(Object.values(Capability)),
  allowedUnits: new Set(),
  allowAllUnits: true,
  trustedUnits: new Map(),
};

/** Los perfiles que se pueden pedir por nombre (`--policy <nombre>`). */
export const POLICIES: ReadonlyMap<string, Policy> = new Map(
  [WEB_V1_POLICY, PLAYGROUND_POLICY, UNRESTRICTED_POLICY].map((p) => [p.name, p]),
);

/** Por qué la política deniega esta unidad, si lo dice. */
export function unitDeniedReason(policy: Policy, name: string): string | null {
  const paquete = unitKey(name).split(".", 1)[0] ?? "";
  return policy.deniedReasons?.get(paquete) ?? null;
}

/** Deriva una política con más capacidades habilitadas, sin editar la base. */
export function withCapabilities(
  base: Policy,
  granted: readonly Capability[],
  name = `${base.name}+`,
): Policy {
  return {
    name,
    allowed: new Set([...base.allowed, ...granted]),
    allowedUnits: base.allowedUnits,
    allowAllUnits: base.allowAllUnits,
    trustedUnits: base.trustedUnits,
    ...(base.deniedReasons === undefined ? {} : { deniedReasons: base.deniedReasons }),
  };
}

/** Deriva una política con unidades adicionales permitidas (y confiables). */
export function withUnits(
  base: Policy,
  units: readonly TrustedUnit[],
  name = `${base.name}+units`,
): Policy {
  const trusted = new Map(base.trustedUnits);
  for (const unit of units) trusted.set(unitKey(unit.alias), unit);
  return {
    name,
    allowed: base.allowed,
    allowedUnits: new Set([...base.allowedUnits, ...units.map((u) => unitKey(u.alias))]),
    allowAllUnits: base.allowAllUnits,
    trustedUnits: trusted,
    ...(base.deniedReasons === undefined ? {} : { deniedReasons: base.deniedReasons }),
  };
}

/** ¿La unidad puede importarse bajo esta política? */
export function unitAllowed(policy: Policy, name: string): boolean {
  return policy.allowAllUnits || policy.allowedUnits.has(unitKey(name));
}

/** ¿La implementación de esta unidad la aporta el host? */
export function unitTrusted(policy: Policy, alias: string): boolean {
  return policy.trustedUnits.has(unitKey(alias));
}
