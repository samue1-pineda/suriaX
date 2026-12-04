// MIR: IR de registros virtuales con CFG explicito que el backend verifica y
// ejecuta. El porque de su forma: docs/source/internals/vm.md.
#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <unordered_map>
#include <vector>

#include "suriax/hir/resolve.hpp"

namespace suriax::mir {

namespace pb = ::suriax::hir::pb;

// Registro virtual. 'kNoReg' = la instruccion no produce valor.
using Reg = std::uint32_t;
inline constexpr Reg kNoReg = 0xFFFFFFFFu;

// Indice de bloque dentro de una funcion.
using BlockId = std::uint32_t;

// Tipo de maquina de un valor: bool, char, enum, handle e indice de cadena
// son 'I64'.
enum class Type : std::uint8_t { I64, F64, Void };

const char* to_string(Type type);

enum class Op : std::uint8_t {
    ConstI,      // dst <- imm
    ConstF,      // dst <- fimm
    ConstStr,    // dst <- indice de la constante 'imm' en Program::strings
    Move,        // dst <- a
    LoadLocal,   // dst <- marco[slot]
    StoreLocal,  // marco[slot] <- a
    LoadGlobal,  // dst <- globales[slot]
    StoreGlobal, // globales[slot] <- a

    AddI, SubI, MulI, DivI, RemI,
    AddF, SubF, MulF, DivF,
    RemF,        // fmod: el signo es el del dividendo, como C (y NaN si b es 0)

    EqI, NeI, LtI, LeI, GtI, GeI,
    EqF, NeF, LtF, LeF, GtF, GeF,

    NegI, NegF, Not,

    // Bits, con signo. '<<' envuelve y '>>' es aritmetico; un desplazamiento
    // fuera de [0, 64) es EXC005.
    AndI, OrI, XorI, ShlI, ShrI, NotI,

    // Conversiones entre anchos ('cast<float>(x)').
    IntToFloat,
    FloatToInt,
    // Cuerpo de los '__cast__' prototipo de 'dt_variables' ('cast<dt.int8>').
    NarrowI,     // dst <- a truncado a 'imm' bits CON SIGNO (8/16/32), como C
    NarrowF,     // dst <- a redondeado a IEEE-754 de 'imm' bits (16/32)

    // Agregados: el valor de un struct o de un bloque es su handle.
    Alloc,       // dst <- objeto de 'imm' campos
    // Indexado de un bloque: el indice es un valor, no una constante.
    GetIndex,    // dst <- bloque(a)[b]
    SetIndex,    // bloque(a)[b] <- c
    GetField,    // dst <- objeto(a).campo[imm]
    SetField,    // objeto(a).campo[imm] <- b
    Copy,        // dst <- copia de objeto(a), profunda en sus campos propios
    // Libera objeto(a) y, en profundidad, sus objetos propios (y las celdas
    // de un bloque de objetos). Un handle que no es un objeto vivo (-1, 0) no
    // hace nada.
    Free,
    // Libera lo atrapado por un 'catch (e)' sin tipo solo si la etiqueta 'b'
    // es la de un tipo objeto o la de una excepcion del runtime (EXCxxx).
    FreeLanzado,
    // Destruye objeto(a) segun su forma (su '__free__', o sus campos propios
    // y bloques del ultimo al primero) y lo libera como 'Free'.
    //   'b' (si hay): etiqueta de un 'catch (e)' sin tipo, como 'FreeLanzado'.
    //   'imm' = 1: solo si objeto(a) es un BLOQUE (un campo puntero puede
    //       apuntar a un valor ajeno, y ese no se toca).
    Destruir,
    // Error fatal con el texto de la cadena 'imm' (RT022: un 'finally' que
    // lanza mientras viajaba otra excepcion).
    Fallar,

    // Nativos de un primitivo (SEM006: un primitivo no tiene hooks).
    LenStr,      // dst <- longitud de la cadena(a), en caracteres
    IndexStr,    // dst <- cadena(a)[b], como char
    ConcatStr,   // dst <- cadena(a) ++ cadena(b)
    // Comparan el texto, no el indice.
    EqStr, NeStr,
    // 'hash(x)', igual que el interprete: 'imm' 0 = entero (splitmix64),
    // 1 = cadena (FNV-1a de 64 bits sobre su UTF-8), 2 = char (el FNV-1a de
    // su texto, como un 'str' de un caracter).
    Hash,
    // Por punto de codigo: comparar los bytes UTF-8 sin signo.
    LtStr, LeStr, GtStr, GeStr,
    ToStr,       // dst <- 'a' como texto segun 'imm' (ver 'modo_de_texto'):
                 //        bits 0-2: 0 int | 1 float | 2 bool | 3 char |
                 //        4 cadena | 5 enum suma | 6 enum sin payload |
                 //        7 struct; bit 3: puede ser null (-1; un escalar
                 //        viene en su caja); bits 4+: tabla en 'Program::enums'
    // 'a == b' entre dos cajas de 'T?' escalar (-1 = null). 'imm' = 1 si el
    // escalar es float (0.0 == -0.0, NaN != NaN).
    EqCaja,
    // dst <- 'a' escrito con el formato 'Program::formatos[imm]'.
    Formatear,

    // 'move x' / 'free x': solo deja la huella de la transferencia para la
    // verificacion. 'imm' = slot de la bandera de vivo que se apaga, o -1 si
    // el tipo no se destruye.
    MarkMoved,

    // '&x': no calcula nada; deja la marca del prestamo para la verificacion.
    Borrow,      // dst <- marco[slot], anotado como prestamo

    Call,        // dst <- funcs[func](args...)
    CallHost,    // dst <- host[func](args...): un prototipo, lo cumple el host
};

const char* to_string(Op op);

// Una instruccion. 'args' solo lo usa 'Call'.
struct Inst {
    Op op = Op::Move;
    Reg dst = kNoReg;
    Reg a = kNoReg;
    Reg b = kNoReg;
    // Tercer operando, solo de 'SetIndex' (bloque, indice y valor).
    Reg c = kNoReg;
    std::int64_t imm = 0;
    double fimm = 0.0;
    std::uint32_t slot = 0;
    int func = -1;                 // indice en Program::functions
    std::vector<Reg> args;
    // Posicion en el fuente, para los errores en ejecucion.
    std::uint32_t line = 0;
    std::uint32_t col = 0;
    // La puso el lowering (un drop, una bandera), no el programa: la
    // verificacion de propiedad no la mira, o cada drop se denunciaria a si
    // mismo.
    bool synthetic = false;
    // 'Call' a un '__free__': si lanza, el programa termina (RT021).
    bool destructor = false;
    // 'MarkMoved' de un 'free': el slot queda liberado (RT003), no movido
    // (RT001).
    bool libera = false;
    // 'Alloc': forma del objeto (indice en Program::layouts, -1 = sin campos
    // propios). 'CallHost' a '__reserve__': forma de sus celdas (-1 =
    // escalares).
    std::int32_t layout = -1;
};

// Como termina un bloque: todo bloque termina en exactamente uno.
enum class Term : std::uint8_t {
    Jump,        // -> target
    Branch,      // cond ? target : otherwise
    Return,      // devuelve 'value' (o nada si '!has_value')
    Throw,       // lanza 'value', etiquetado con el tipo 'tag'
    Unreachable, // el lowering no supo cerrar: es un error, no un caso
};

const char* to_string(Term term);

struct Block {
    std::vector<Inst> insts;
    Term term = Term::Unreachable;
    Reg cond = kNoReg;
    BlockId target = 0;
    BlockId otherwise = 0;
    Reg value = kNoReg;
    bool has_value = false;
    // Bloque al que va el control si algo lanza aqui dentro (el terminador o
    // una llamada); -1 = la excepcion sale de la funcion.
    int handler = -1;
    // Etiqueta del tipo lanzado (Program::tags), solo con 'term == Throw';
    // -1 = se relanza lo que ya viajaba.
    int tag = -1;
};

struct Function {
    std::string unit;              // "" = unidad principal
    std::string name;
    std::vector<Type> slots;       // parametros primero, como en 'resolve'
    // Nombres para leer el MIR; los slots que inventa el lowering van entre
    // '<>'.
    std::vector<std::string> slot_names;
    std::uint32_t params = 0;
    Type result = Type::Void;
    std::vector<Block> blocks;
    std::uint32_t regs = 0;        // cuantos registros virtuales usa
    bool prototype = false;        // sin cuerpo: lo aporta el host
    // Donde aterriza una excepcion atrapada: su valor y la etiqueta de su
    // tipo.
    int throw_slot = -1;
    int tag_slot = -1;
    // Hay algun 'move'/'free' de un local: la VM lleva un byte de estado por
    // slot para dar RT001/RT002/RT003.
    bool vigila_estado = false;
};

// Algo que el lowering no supo bajar, con su posicion.
struct Unsupported {
    std::string what;
    std::uint32_t line = 0;
    std::uint32_t col = 0;
};

// Una variable de nivel de modulo.
struct Global {
    std::string name;
    Type type = Type::I64;
    // La unidad que la declara ('' = el main).
    std::string unit;
    // Su valor es un objeto propio: la VM lo libera cuando 'main' vuelve, sin
    // su '__free__'.
    bool propia = false;
    // Un escalar al que se le toma la direccion: guarda el handle de su celda.
    bool celda = false;
};

// La forma de un objeto del monton: que campos son objetos propios (se
// copian y se liberan con el) y cuales son punteros ('bloques', propios solo
// si en ejecucion guardan un bloque de 'mem'). Un struct tiene una lista; un
// enum suma, una por variante (el campo 0 es la etiqueta).
struct Layout {
    std::string nombre;             // el tipo, para leer el MIR
    bool suma = false;
    std::vector<std::vector<std::uint32_t>> propios;
    std::vector<std::vector<std::uint32_t>> bloques;
    // Solo de un enum suma: nombre de cada variante y, por variante, el modo
    // de 'ToStr' de cada campo del payload (-1 = no se sabe escribir).
    std::vector<std::string> variantes;
    std::vector<std::vector<std::int32_t>> textos;
    // Solo de un struct: nombre de cada campo; sus modos van en 'textos[0]'.
    std::vector<std::string> campos;
    // El '__free__' de este tipo concreto (Program::functions), o -1.
    std::int32_t destructor = -1;
};

// Como cruza un valor a C++ en un '#extern cpp' (la misma tabla que
// 'runtime/extern_cpp/').
enum class Abi : std::uint8_t {
    Nada,              // 'void' (solo de retorno)
    Entero,
    Flotante,
    Logico,
    Caracter,
    Cadena,            // solo de parametro
    Bloque,            // 'int ptr' / 'float ptr' (o 'bool ptr'): el buffer real
    BloqueSinMaquina,  // un puntero a algo sin representacion de maquina: RT018 al llamar
    Byte,              // 'byte': un uint8_t
    BloqueDeBytes,     // 'byte ptr': el buffer compacto de la VM, un uint8_t*
};

// Los nombres de un enum sin payload, para escribirlo: en ejecucion es solo
// un entero.
struct NombresEnum {
    std::string nombre;
    std::vector<std::pair<std::int64_t, std::string>> items;
};

// Un '{x!r:08b}' de un f-string, ya partido.
struct Formato {
    std::int64_t modo = 0;       // el de 'ToStr'
    bool repr = false;           // '!r'
    bool cero = false;           // '0': rellenar con ceros un numero
    std::int32_t ancho = 0;      // 0 = sin ancho
    std::int32_t precision = -1; // solo con 'f'; -1 = la de siempre (6)
    char clase = 0;              // 'd' 'x' 'X' 'b' 'o' 'f', o 0
};

// El modo de 'ToStr' a partir de sus tres piezas.
constexpr std::int64_t kTextoNulable = 8;
inline std::int64_t modo_de_texto(std::int64_t base, bool nulable, std::int64_t tabla = 0) {
    return base | (nulable ? kTextoNulable : 0) | (tabla << 4);
}

// La firma de una primitiva vista desde C++.
struct Firma {
    std::vector<Abi> params;
    Abi retorno = Abi::Nada;
    // Por que no cruza la frontera ("" = cruza).
    std::string sin_abi;
};

struct Program {
    std::vector<Function> functions;
    std::vector<Layout> layouts;
    // Nombres de cada enum sin payload que se escribe ('ToStr').
    std::vector<NombresEnum> enums;
    // Formatos de los f-strings ('Op::Formatear'), deduplicados.
    std::vector<Formato> formatos;
    std::unordered_map<std::string, std::size_t> index;
    // Tabla inicial de cadenas, deduplicada: una 'str' es su indice aqui. En
    // ejecucion la tabla crece.
    std::vector<std::string> strings;
    // Prototipos sin cuerpo que cumple quien ejecuta ('__write__').
    std::vector<std::string> hosts;
    // Paralelo a 'hosts': como cruza cada uno a C++.
    std::vector<Firma> firmas_host;
    std::vector<Global> globals;
    // Tipos que se lanzan y se atrapan: lo lanzado viaja con el indice aqui.
    std::vector<std::string> tags;
    // Paralelo a 'tags': 1 si sus valores son objetos propios.
    std::vector<std::uint8_t> tags_objeto;
    // Paralelo a 'tags': modo de 'ToStr' (-1 = no se sabe escribir).
    std::vector<std::int64_t> tags_texto;
    // Funcion que inicializa las globales, o -1.
    int init = -1;
    int entry = -1;
    std::vector<Unsupported> unsupported;
};

// HIR resuelto -> MIR. No lanza: lo que no baja queda en 'unsupported' con su
// posicion y esa funcion se queda sin bloques.
Program lower(const hir::Image& image, const hir::Program& resolved);

// El MIR en texto: una linea por instruccion, agrupadas por bloque.
void write_mir(const Program& program, std::ostream& out);

}  // namespace suriax::mir
