/**
 * PUREZA: qué expresión se puede quitar sin cambiar lo que el programa hace.
 */
import { type Expr, type Stmt, type Type, TypeKind } from "../../hir/schema.ts";

// --------------------------------------------------------------------------- //
// pureza
// --------------------------------------------------------------------------- //

const PRIMITIVE_KINDS: ReadonlySet<TypeKind> = new Set([
  TypeKind.VOID, TypeKind.BOOL, TypeKind.INT,
  TypeKind.FLOAT, TypeKind.CHAR, TypeKind.STR,
]);

/**
 * ¿El tipo es primitivo? Un operando nominal puede disparar un hook de
 * usuario (`__eq__`, `__cast__`), así que la operación deja de ser pura. Un
 * tipo ausente (`null`) cuenta como NO primitivo: sin información, se
 * conserva.
 */
function isPrimitive(type: Type | null): boolean {
  return type !== null && PRIMITIVE_KINDS.has(type.kind);
}

/**
 * ¿Evaluar esta expresión es observable? Conservador por construcción: solo
 * devuelve `true` para lo que con seguridad no llama a nada ni escribe nada.
 */
export function isPure(expr: Expr): boolean {
  const node = expr.node;
  switch (node.case) {
    case "literal":
    case "identifier":
      return true;
    case "member":
      return isPure(node.obj);
    case "addrOf":
      return isPure(node.operand);
    case "unary":
      return isPure(node.operand) && isPrimitive(node.operand.restype);
    case "binary":
      // '==' entre nominales despacha '__eq__': solo es puro entre primitivos.
      return (
        isPure(node.left) && isPure(node.right) &&
        isPrimitive(node.left.restype) && isPrimitive(node.right.restype)
      );
    case "interp":
      return node.parts.every(
        (p) => p.case === "text" || (isPure(p.expr) && isPrimitive(p.expr.restype)),
      );
    case "structLiteral":
      return node.values.every(isPure);
    case "cast":
      // con hook '__cast__' hay una llamada de usuario detrás.
      return node.hook === null && isPure(node.value);
    case "sizeof":
      return node.hook === null;
    case "index":      // puede despachar '__index__'
    case "call":       // cualquier efecto
    case "assignment": // escribe
    case "none":       // nodo malformado: no se toca
      return false;
  }
}

/** ¿La sentencia corta el flujo del bloque que la contiene? */
export function isTerminator(stmt: Stmt): boolean {
  switch (stmt.node.case) {
    case "return":
    case "break":
    case "continue":
    case "throw":
      return true;
    default:
      return false;
  }
}
