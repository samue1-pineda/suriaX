/**
 * Declaraciones del nivel del módulo: funciones, structs, enums, pruebas,
 * '#extern' y directivas.
 */
import type { Block, Decl, DeclNode, EnumDecl, EnumItem, ExportDirective, Expr, ExternBlock, Field, FromDirective, FunctionDecl, ImportDirective, Parameter, StructDecl, TestDecl, Type } from "../schema.ts";
import { Reader } from "../wire.ts";
import { decodeExpr } from "./expressions.ts";
import { inlineType, mixedSchemas, pooledType, pools, v1TypeId } from "./pools.ts";
import { decodeBlock, decodeStmt } from "./statements.ts";
import { decodeType } from "./symbols.ts";

// --------------------------------------------------------------------------- //
// declaraciones top-level
// --------------------------------------------------------------------------- //

export function decodeParameter(r: Reader): Parameter {
  let type: Type | null = null;
  let name = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 18: name = r.readString(); break;
      case 24: type = pooledType(r.readUint32()); break;
      // esquema 1: 'type' inline (tag 1); en el 2 no se lee
      case 10:
        if (pools.v1 !== null) type = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;
      default: r.skip(tag);
    }
  }
  return { type, name };
}

function decodeFunction(r: Reader): FunctionDecl {
  let name = "";
  const params: Parameter[] = [];
  let returnType: Type | null = null;
  let body: Block | null = null;
  let dunder = "";
  let decorator = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: params.push(r.readMessage(decodeParameter)); break;
      case 56: returnType = pooledType(r.readUint32()); break;
      // esquema 1: 'return_type' inline (tag 3); en el 2 no se lee
      case 26:
        if (pools.v1 !== null) returnType = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;
      case 34: body = r.readMessage(decodeBlock); break;
      case 42: dunder = r.readString(); break;
      case 50: decorator = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { name, params, returnType, body, dunder, decorator };
}

function decodeField(r: Reader): Field {
  let type: Type | null = null;
  let name = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 18: name = r.readString(); break;
      case 24: type = pooledType(r.readUint32()); break;
      // esquema 1: 'type' inline (tag 1); en el 2 no se lee
      case 10:
        if (pools.v1 !== null) type = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;
      default: r.skip(tag);
    }
  }
  return { type, name };
}

function decodeStruct(r: Reader): StructDecl {
  let name = "";
  const fields: Field[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: fields.push(r.readMessage(decodeField)); break;
      default: r.skip(tag);
    }
  }
  return { name, fields };
}

function decodeEnumItem(r: Reader): EnumItem {
  let name = "";
  let value: Expr | null = null;
  const payloadTypeIds: number[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: value = r.readMessage(decodeExpr); break;
      // 'repeated uint32' viaja EMPAQUETADO en proto3 (tag 26), pero un
      // escritor puede emitirlo campo a campo (tag 24): los dos son válidos y
      // los dos se leen, que es lo que exige aceptar cualquier .phir legal.
      case 24:
        if (pools.v1 !== null) throw mixedSchemas("'payload_type_ids'");
        payloadTypeIds.push(r.readUint32());
        break;
      case 26: {
        if (pools.v1 !== null) throw mixedSchemas("'payload_type_ids'");
        const packed = r.readBytes();
        const inner = new Reader(packed);
        while (!inner.eof) payloadTypeIds.push(inner.readUint32());
        break;
      }
      // esquema 1: los tipos del payload inline (tag 4, nuevo), como el índice
      // que tendrían en el pool del 2; en el 2 no se leen
      case 34:
        if (pools.v1 !== null) payloadTypeIds.push(v1TypeId(r.readMessage(decodeType)));
        else r.skip(tag);
        break;
      default: r.skip(tag);
    }
  }
  return { name, value, payloadTypeIds };
}

function decodeEnum(r: Reader): EnumDecl {
  let name = "";
  const items: EnumItem[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: items.push(r.readMessage(decodeEnumItem)); break;
      default: r.skip(tag);
    }
  }
  return { name, items };
}

function decodeTest(r: Reader): TestDecl {
  let name = "";
  let body: Block | null = null;
  let errfinally: Block | null = null;
  let finallyBlock: Block | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: body = r.readMessage(decodeBlock); break;
      case 26: errfinally = r.readMessage(decodeBlock); break;
      case 34: finallyBlock = r.readMessage(decodeBlock); break;
      default: r.skip(tag);
    }
  }
  return { name, body, errfinally, finallyBlock };
}

function decodeExternBlock(r: Reader): ExternBlock {
  let target = "";
  let raw = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: target = r.readString(); break;
      case 18: raw = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { target, raw };
}

function decodeImportDirective(r: Reader): ImportDirective {
  let lib = "";
  let alias = "";
  let unit = "";
  let binding = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: lib = r.readString(); break;
      case 18: alias = r.readString(); break;
      case 26: unit = r.readString(); break;
      case 34: binding = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { lib, alias, unit, binding };
}

function decodeExportDirective(r: Reader): ExportDirective {
  let alias = "";
  let pkg = false;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: alias = r.readString(); break;
      case 16: pkg = r.readBool(); break;
      default: r.skip(tag);
    }
  }
  return { alias, package: pkg };
}

function decodeFromDirective(r: Reader): FromDirective {
  let lib = "";
  let name = "";
  let alias = "";
  let unit = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: lib = r.readString(); break;
      case 18: name = r.readString(); break;
      case 26: alias = r.readString(); break;
      case 34: unit = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { lib, name, alias, unit };
}

export function decodeDecl(r: Reader): Decl {
  let ln = 0;
  let col = 0;
  let node: DeclNode = { case: "none" };
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 8: ln = r.readUint32(); break;
      case 16: col = r.readUint32(); break;

      case 82: node = { case: "function", fn: r.readMessage(decodeFunction) }; break;
      case 90: node = { case: "struct", struct: r.readMessage(decodeStruct) }; break;
      case 98: node = { case: "enum", enumDecl: r.readMessage(decodeEnum) }; break;
      case 106: node = { case: "externBlock", externBlock: r.readMessage(decodeExternBlock) }; break;
      case 114: node = { case: "statement", stmt: r.readMessage(decodeStmt) }; break;
      case 122: node = { case: "import", directive: r.readMessage(decodeImportDirective) }; break;
      case 130: node = { case: "export", directive: r.readMessage(decodeExportDirective) }; break;
      case 138: node = { case: "from", directive: r.readMessage(decodeFromDirective) }; break;
      case 146: node = { case: "test", test: r.readMessage(decodeTest) }; break;
      default: r.skip(tag);
    }
  }
  return { ln, col, node };
}
