// Deserializador del HIR: bytes de un `.phir` -> `Module`, con fail-fast de `schema_version`.

export { SUPPORTED_SCHEMA_VERSIONS, HIRLoadError } from "./decode/common.ts";

export { decodeModule, loadModule } from "./decode/module.ts";
