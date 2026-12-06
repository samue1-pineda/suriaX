// Lector de las expresiones.
import type { Block, Expr, ExprNode, HookRef, InterpPart, Parameter, Type } from "../schema.ts";
import { Reader } from "../wire.ts";
import { MISSING_EXPR } from "./common.ts";
import { decodeParameter } from "./declarations.ts";
import { decodeInterpPart, decodeLiteral } from "./literals.ts";
import { inlineType, pooledType, pools } from "./pools.ts";
import { decodeBlock } from "./statements.ts";
import { decodeHookRef, decodeType } from "./symbols.ts";

export function decodeExpr(r: Reader): Expr {
  let ln = 0;
  let col = 0;
  let restype: Type | null = null;
  let node: ExprNode = { case: "none" };
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 8: ln = r.readUint32(); break;
      case 16: col = r.readUint32(); break;
      case 32: restype = pooledType(r.readUint32()); break;
      // esquema 1: 'restype' inline (tag 3); en el 2 no se lee
      case 26:
        if (pools.v1 !== null) restype = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;

      case 82: node = { case: "literal", literal: r.readMessage(decodeLiteral) }; break;
      case 90: node = r.readMessage(decodeInterpolated); break;
      case 98: node = r.readMessage(decodeIdentifier); break;
      case 106: node = r.readMessage(decodeUnary); break;
      case 114: node = r.readMessage(decodeBinary); break;
      case 122: node = r.readMessage(decodeAssignment); break;
      case 138: node = r.readMessage(decodeCall); break;
      case 146: node = r.readMessage(decodeIndex); break;
      case 154: node = r.readMessage(decodeMember); break;
      case 178: node = r.readMessage(decodeSizeof); break;
      case 186: node = r.readMessage(decodeAddrOf); break;
      case 194: node = r.readMessage(decodeCast); break;
      case 202: node = r.readMessage(decodeStructLiteral); break;
      case 218:
        // esquema 1: el retorno va DESPUÉS del cuerpo en el wire, pero el
        // emisor lo registra antes; se mira primero para numerar igual
        if (pools.v1 !== null) prescanLambdaV1(r.peekBytes());
        node = r.readMessage(decodeLambda);
        break;
      case 210: node = {
        case: "moveExpr",
        operand: r.readMessage((sub) => {
          let operand = MISSING_EXPR;
          while (!sub.eof) {
            const inner = sub.readUint32();
            if (inner === 10) operand = sub.readMessage(decodeExpr);
            else sub.skip(inner);
          }
          return operand;
        }),
      }; break;
      default: r.skip(tag);
    }
  }
  return { ln, col, restype, node };
}

function decodeInterpolated(r: Reader): ExprNode {
  const parts: InterpPart[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) parts.push(r.readMessage(decodeInterpPart));
    else r.skip(tag);
  }
  return { case: "interp", parts };
}

function decodeIdentifier(r: Reader): ExprNode {
  let name = "";
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) name = r.readString();
    else r.skip(tag);
  }
  return { case: "identifier", name };
}

function decodeUnary(r: Reader): ExprNode {
  let op = "";
  let operand: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: op = r.readString(); break;
      case 18: operand = r.readMessage(decodeExpr); break;
      default: r.skip(tag);
    }
  }
  return { case: "unary", op, operand: operand ?? MISSING_EXPR };
}

function decodeBinary(r: Reader): ExprNode {
  let op = "";
  let left: Expr | null = null;
  let right: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: op = r.readString(); break;
      case 18: left = r.readMessage(decodeExpr); break;
      case 26: right = r.readMessage(decodeExpr); break;
      default: r.skip(tag);
    }
  }
  return { case: "binary", op, left: left ?? MISSING_EXPR, right: right ?? MISSING_EXPR };
}

function decodeAssignment(r: Reader): ExprNode {
  let target: Expr | null = null;
  let value: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: target = r.readMessage(decodeExpr); break;
      case 18: value = r.readMessage(decodeExpr); break;
      default: r.skip(tag);
    }
  }
  return {
    case: "assignment",
    target: target ?? MISSING_EXPR,
    value: value ?? MISSING_EXPR,
  };
}

function decodeCall(r: Reader): ExprNode {
  let callee: Expr | null = null;
  const args: Expr[] = [];
  let hook: HookRef | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: callee = r.readMessage(decodeExpr); break;
      case 18: args.push(r.readMessage(decodeExpr)); break;
      case 26: hook = r.readMessage(decodeHookRef); break;
      default: r.skip(tag);
    }
  }
  return { case: "call", callee: callee ?? MISSING_EXPR, args, hook };
}

function decodeIndex(r: Reader): ExprNode {
  let obj: Expr | null = null;
  let index: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: obj = r.readMessage(decodeExpr); break;
      case 18: index = r.readMessage(decodeExpr); break;
      default: r.skip(tag);
    }
  }
  return { case: "index", obj: obj ?? MISSING_EXPR, index: index ?? MISSING_EXPR };
}

function decodeMember(r: Reader): ExprNode {
  let obj: Expr | null = null;
  let member = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: obj = r.readMessage(decodeExpr); break;
      case 18: member = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { case: "member", obj: obj ?? MISSING_EXPR, member };
}

function decodeSizeof(r: Reader): ExprNode {
  let type: Type | null = null;
  let hook: HookRef | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: type = r.readMessage(decodeType); break;
      case 18: hook = r.readMessage(decodeHookRef); break;
      default: r.skip(tag);
    }
  }
  return { case: "sizeof", type, hook };
}

function decodeAddrOf(r: Reader): ExprNode {
  let operand: Expr | null = null;
  let mut = false;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: operand = r.readMessage(decodeExpr); break;
      case 16: mut = r.readBool(); break;
      default: r.skip(tag);
    }
  }
  return { case: "addrOf", operand: operand ?? MISSING_EXPR, mut };
}

function decodeCast(r: Reader): ExprNode {
  let type: Type | null = null;
  let value: Expr | null = null;
  let hook: HookRef | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: type = r.readMessage(decodeType); break;
      case 18: value = r.readMessage(decodeExpr); break;
      case 26: hook = r.readMessage(decodeHookRef); break;
      default: r.skip(tag);
    }
  }
  return { case: "cast", type, value: value ?? MISSING_EXPR, hook };
}

function decodeStructLiteral(r: Reader): ExprNode {
  let typeName = "";
  const fieldNames: string[] = [];
  const values: Expr[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: typeName = r.readString(); break;
      case 18: fieldNames.push(r.readString()); break;
      case 26: values.push(r.readMessage(decodeExpr)); break;
      default: r.skip(tag);
    }
  }
  return { case: "structLiteral", typeName, fieldNames, values };
}

/** `message LambdaExpr` (campo 27 del `oneof` de `Expr`). */
function decodeLambda(r: Reader): ExprNode {
  const params: Parameter[] = [];
  let returnType: Type | null = null;
  let body: Block | null = null;
  const captures: string[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: params.push(r.readMessage(decodeParameter)); break;
      case 16: returnType = pooledType(r.readUint32()); break;
      case 26: body = r.readMessage(decodeBlock); break;
      case 34: captures.push(r.readString()); break;
      // esquema 1: el retorno inline (tag 5, nuevo); en el 2 no se lee
      case 42:
        if (pools.v1 !== null) returnType = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;
      default: r.skip(tag);
    }
  }
  return { case: "lambdaExpr", params, returnType, body, captures };
}

/**
 * ESQUEMA 1: registra los tipos de los parámetros y el retorno de una lambda
 * ANTES de su cuerpo, que es el orden del emisor. Solo mira esos campos (el
 * cuerpo se salta sin bajar), así que no anida; registrar dos veces el mismo
 * tipo no cambia nada.
 */
function prescanLambdaV1(bytes: Uint8Array): void {
  const r = new Reader(bytes);
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) r.readMessage(decodeParameter);
    else if (tag === 42) inlineType(r.readMessage(decodeType));
    else r.skip(tag);
  }
}
