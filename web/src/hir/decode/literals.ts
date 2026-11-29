/**
 * Literales y partes de una cadena interpolada.
 */
import type { InterpPart, Literal } from "../schema.ts";
import { Reader } from "../wire.ts";
import { decodeExpr } from "./expressions.ts";

// --------------------------------------------------------------------------- //
// expresiones
// --------------------------------------------------------------------------- //

export function decodeLiteral(r: Reader): Literal {
  let kind = "";
  let intValue = 0n;
  let floatValue = 0;
  let strValue = "";
  let boolValue = false;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: kind = r.readString(); break;
      case 16: intValue = r.readInt64(); break;
      case 25: floatValue = r.readDouble(); break;
      case 34: strValue = r.readString(); break;
      case 40: boolValue = r.readBool(); break;
      default: r.skip(tag);
    }
  }
  switch (kind) {
    case "int": return { kind: "int", value: intValue };
    case "float": return { kind: "float", value: floatValue };
    case "str": return { kind: "str", value: strValue };
    case "char": return { kind: "char", value: strValue };
    case "bool": return { kind: "bool", value: boolValue };
    case "null": return { kind: "null" };
    default: return { kind: "unknown", raw: kind };
  }
}

export function decodeInterpPart(r: Reader): InterpPart {
  let part: InterpPart = { case: "text", text: "" };
  let repr = false;
  let spec = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: part = { case: "text", text: r.readString() }; break;
      case 18: part = { case: "expr", expr: r.readMessage(decodeExpr) }; break;
      case 24: repr = r.readUint32() !== 0; break;
      case 34: spec = r.readString(); break;
      default: r.skip(tag);
    }
  }
  if (part.case === "expr" && (repr || spec !== "")) {
    return { case: "expr", expr: part.expr, repr, spec };
  }
  return part;
}
