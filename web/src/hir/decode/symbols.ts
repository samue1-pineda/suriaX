/**
 * Tipos y símbolos: el pool de tipos, la tabla de símbolos y los hooks.
 */
import { type HookEntry, HookKind, type HookRef, type SymbolInfo, SymbolKind, type SymbolTable, type Type, TypeKind } from "../schema.ts";
import { Reader } from "../wire.ts";
import { emptySymbol } from "./common.ts";

// --------------------------------------------------------------------------- //
// tipos y símbolos
// --------------------------------------------------------------------------- //

export function decodeType(r: Reader): Type {
  let kind: TypeKind = TypeKind.TYPE_UNSPECIFIED;
  let name = "";
  let inner: Type | null = null;
  let mut = false;
  const args: Type[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 8: kind = r.readEnum() as TypeKind; break;
      case 18: name = r.readString(); break;
      case 26: inner = r.readMessage(decodeType); break;
      case 32: mut = r.readBool(); break;
      case 42: args.push(r.readMessage(decodeType)); break;
      default: r.skip(tag);
    }
  }
  return { kind, name, inner, mut, args };
}

function decodeSymbol(r: Reader): SymbolInfo {
  let name = "";
  let kind: SymbolKind = SymbolKind.SYMBOL_UNSPECIFIED;
  let ln = 0;
  let col = 0;
  let type: Type | null = null;
  let mutable = false;
  let movedAt = 0;
  let paramTypes: Type[] | null = null;
  let members: Map<string, SymbolInfo> | null = null;
  let hookKind: HookKind = HookKind.HOOK_UNSPECIFIED;
  let hookOwner = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 16: kind = r.readEnum() as SymbolKind; break;
      case 24: ln = r.readUint32(); break;
      case 32: col = r.readUint32(); break;
      case 42: type = r.readMessage(decodeType); break;
      case 48: mutable = r.readBool(); break;
      case 64: movedAt = r.readUint32(); break;
      case 74: (paramTypes ??= []).push(r.readMessage(decodeType)); break;
      case 82: r.readMessage((sub) => decodeSymbolMapEntry(sub, (members ??= new Map()))); break;
      case 88: hookKind = r.readEnum() as HookKind; break;
      case 98: hookOwner = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return {
    name, kind, ln, col, type, mutable, movedAt,
    paramTypes: paramTypes ?? [],
    members: members ?? new Map(),
    hookKind, hookOwner,
  };
}

/** Entrada de `map<string, Symbol>`: un message con `key = 1`, `value = 2`. */
function decodeSymbolMapEntry(r: Reader, into: Map<string, SymbolInfo>): void {
  let key = "";
  let value: SymbolInfo | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: key = r.readString(); break;
      case 18: value = r.readMessage(decodeSymbol); break;
      default: r.skip(tag);
    }
  }
  into.set(key, value ?? emptySymbol(key));
}

function decodeHookEntry(r: Reader): HookEntry {
  let ownerType = "";
  let kind: HookKind = HookKind.HOOK_UNSPECIFIED;
  let symbol: SymbolInfo | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: ownerType = r.readString(); break;
      case 16: kind = r.readEnum() as HookKind; break;
      case 26: symbol = r.readMessage(decodeSymbol); break;
      default: r.skip(tag);
    }
  }
  return { ownerType, kind, symbol };
}

export function decodeSymbolTable(r: Reader): SymbolTable {
  const types = new Map<string, SymbolInfo>();
  const values = new Map<string, SymbolInfo>();
  const hooks: HookEntry[] = [];
  const casts: SymbolInfo[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: r.readMessage((sub) => decodeSymbolMapEntry(sub, types)); break;
      case 18: r.readMessage((sub) => decodeSymbolMapEntry(sub, values)); break;
      case 26: hooks.push(r.readMessage(decodeHookEntry)); break;
      case 34: casts.push(r.readMessage(decodeSymbol)); break;
      default: r.skip(tag);
    }
  }
  return { types, values, hooks, casts };
}

export function decodeHookRef(r: Reader): HookRef {
  let ownerType = "";
  let kind: HookKind = HookKind.HOOK_UNSPECIFIED;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: ownerType = r.readString(); break;
      case 16: kind = r.readEnum() as HookKind; break;
      default: r.skip(tag);
    }
  }
  return { ownerType, kind };
}
