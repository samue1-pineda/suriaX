// La clase Lowering: baja el cuerpo de UNA funcion del HIR a bloques del MIR. Cada familia de construcciones esta en su .cpp (ver backend/README.md).
#pragma once

#include "suriax/hir/view.hpp"
#include "suriax/mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>
#include "abi.hpp"

namespace suriax::mir::lowering {

// Una region con 'finally' (el cuerpo de un 'try' o uno de sus 'catch'): una
// salida anticipada que la atraviesa corre su 'finally'.
struct Finalizer {
    const pb::Block* lower_block = nullptr;
    std::size_t ambitos = 0;   // el ambito del try/catch es este indice
    int fuera = -1;            // el manejador de AFUERA del 'try'
    // donde se cita un RT022: la primera sentencia del 'finally' (un bloque
    // no tiene posicion propia) o, si esta vacio, el 'try'
    std::uint32_t line = 0;
    std::uint32_t col = 0;
};
// Baja el cuerpo de UNA funcion. Vive en una clase porque el lowering lleva
// estado —el bloque en curso, el siguiente registro, los bucles abiertos— y
// pasarlo por parametro a cada metodo seria escribirlo quince veces.
class Lowering {
public:
    Lowering(const pb::Module& module, const hir::Program& resolved,
             Function& fn, Program& program, const hir::Image& image,
             std::string unidad, Shapes& formas, Instances& instancias,
             const Substitution* sustitucion = nullptr)
        : module_(module), resolved_(resolved), fn_(fn), program_(program),
          image_(image), fallos_(program.unsupported),
          formas_(formas), instancias_(instancias), sustitucion_(sustitucion),
          unidad_(std::move(unidad)) {
        if (const hir::Unit* u = unit_of(unidad_)) {
            enlaces_ = hir::bindings_of(*u);
        }
    }

    // Devuelve false si algo no se pudo bajar: la funcion queda sin bloques
    // en vez de a medias, que es lo unico honesto — un cuerpo incompleto se
    // ejecutaria y daria otro programa.
    bool run(const pb::FunctionDecl& decl,
             const std::vector<hir::Slot>& slots,
             std::uint32_t ln, std::uint32_t col,
             const std::vector<std::string>& direcciones = {});

    // El DESENROLLADO: una excepcion que sale de la funcion sin que nadie la
    // atrape tiene que destruir lo que la funcion deja vivo, igual que el
    // interprete (cuyos bloques destruyen en un 'finally'). Sin esto la VM
    // saltaba al 'catch' del llamador con los locales de aqui sin destruir:
    // el orden de salida difería y, si nadie atrapaba, no se destruian nunca.
    //
    // Es UN bloque por funcion: destruye (con sus banderas, en orden inverso
    // de declaracion) todo slot destruible que siga vivo y relanza. Todo
    // bloque que no este dentro de un 'try' manda sus excepciones aqui.
    bool function_cleanup();

    // Termina el bloque en curso relanzando lo que esta en <lanzado> con la
    // etiqueta que trae (-1 = la de <etiqueta>).
    void rethrow_in_flight();

    // Destruye el slot 'indice' (si su bandera dice que sigue vivo) con las
    // destrucciones que el frontend anoto para su NOMBRE. El nombre se liga
    // a ESE slot mientras tanto: dos locales homonimas tienen slots distintos.
    bool destroy_slot(std::uint32_t indice);

    // Las destrucciones de cada nombre en todos los bloques de la funcion.
    void collect_drops(const pb::Block& b);

    // Las sentencias de nivel de MODULO de una unidad, acumuladas en la
    // funcion de inicializacion. Se llama una vez por unidad, asi que el
    // bloque en curso se conserva entre llamadas.
    bool module_level(const pb::Module& modulo);

    // Cierra la funcion de inicializacion, una vez recorridas TODAS las
    // unidades. Cerrarla por unidad dejaba las globales de la segunda detras
    // de un 'return', o sea sin ejecutar.
    void close_init();

private:
    BlockId new_block();

    Reg new_reg() { return fn_.regs++; }

    Block& current_block() { return fn_.blocks[actual_]; }

    // ¿Este bloque ya termino? Entonces lo que sigue es inalcanzable y no se
    // emite: un 'return' a mitad de un bloque lo cierra.
    bool closed() const { return fn_.blocks[actual_].term != Term::Unreachable; }

    void emit(Inst inst);

    // ¿Puede esta instruccion lanzar una excepcion que el programa atrapa?
    // (Un RT no: termina el programa y no hay nada que liberar.)
    static bool can_throw(Op op);

    // Un temporal recien hecho vive en un REGISTRO, y el desenrollado solo
    // sabe liberar SLOTS. Si algo puede lanzar mientras un temporal espera a
    // su dueño ('usa(C{...}, falla())', 'File{ contenido: leer(r) }'), el
    // temporal pasa a un slot con bandera: asi lo libera el 'catch' de su
    // 'try' o la limpieza de la funcion. En el caso comun —nadie lanza en
    // medio— no cuesta nada.
    //
    // El guardado se escribe DONDE NACIO el temporal, no donde se descubre
    // que hacia falta: entre los dos puede haber ramas (las de un 'match'
    // sobre el temporal, el lado derecho de un 'and'), y guardarlo en una
    // sola dejaba la bandera apagada en las demas —y el temporal sin liberar—.
    void save_fresh();

    void fail(const std::string& que, std::uint32_t ln, std::uint32_t col) {
        fallos_.push_back(Unsupported{que, ln, col});
        ok_ = false;
    }

    void jump(BlockId destino);

    void branch(Reg cond, BlockId si, BlockId no);

    // ------------------------------------------------------------------ //
    // sentencias
    // ------------------------------------------------------------------ //
    bool lower_block(const pb::Block& b);

    // Los locales que ALGUN bloque de la funcion destruye, por su nombre
    // base. Hace falta antes de bajar nada: son los que necesitan bandera.
    void collect_destructibles(const pb::Block& b,
                             std::vector<std::string>& salida) const;

    // ------------------------------------------------------------------ //
    // excepciones
    // ------------------------------------------------------------------ //
    // La identidad de un tipo, deduplicada. Es la MISMA clave estructural que
    // usa el despacho de hooks ('type_key'), no su notacion: dos escrituras
    // del mismo tipo tienen que atrapar lo mismo.
    int tag_of(const pb::Type& tipo);

    int tag_of_id(std::uint32_t id) {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return -1;
        return tag_of(concrete(module_.types(static_cast<int>(id))));
    }

    // ------------------------------------------------------------------ //
    // FINALLY. En un grafo sin subrutinas, el bloque 'finally' se EMITE en
    // cada salida del 'try': al final del try y de cada catch, en cada
    // 'return'/'break'/'continue' que lo atraviesa y en el camino de la
    // excepcion que sigue de largo. Cada copia lleva el manejador que le toca:
    // en una salida normal, el de afuera (lo que lance el 'finally' sube);
    // con una excepcion EN VUELO, uno que termina el programa (RT022).
    //
    // Las copias no pueden compartir los slots de las variables del 'finally'
    // (cada declaracion del HIR tiene UNO): cada copia recibe slots nuevos, y
    // los originales se consumen al terminar el 'try' sin emitir nada.
    // ------------------------------------------------------------------ //
    // Las declaraciones de un bloque en el ORDEN en que 'resolve' les dio
    // slot (collect_slots_block).
    static void declarations_in(const pb::Block& b, std::vector<const pb::VarDecl*>& out);

    // Slots NUEVOS para las declaraciones de 'b', puestos al frente de sus
    // colas: la proxima bajada de 'b' los usa a ellos.
    void inject_slots(const pb::Block& b);

    // Consume los slots ORIGINALES de las declaraciones de 'b' (nunca se
    // usan: cada copia del 'finally' tiene los suyos).
    void consume_slots(const pb::Block& b);

    // Una copia del 'finally' de 'r'. 'en_vuelo': hay una excepcion saliendo
    // (esta en <lanzado>/<etiqueta>); se guarda aparte —un 'try' dentro del
    // 'finally' los pisaria— y lo que lance el 'finally' es RT022.
    bool emit_finally(const Finalizer& r, bool en_vuelo);

    void copy_slot(std::uint32_t desde, std::uint32_t hacia);

    bool lower_throw(const pb::Stmt& s);

    // Un slot del marco creado por el MIR y no por el frontend (el aterrizaje
    // de una excepcion, el binding de un 'catch'). Se anade al final: los
    // indices ya emitidos no se mueven.
    std::uint32_t new_slot(Type tipo, const std::string& nombre);

    bool lower_try(const pb::Stmt& s);

    // ------------------------------------------------------------------ //
    // destrucciones
    // ------------------------------------------------------------------ //
    // Las destrucciones de UN ambito, cada una guardada por su bandera de
    // vivo.
    //
    // La lista es estatica pero el drop NO es incondicional: un valor movido
    // o liberado ya no se destruye. El interprete lo sabe porque su celda
    // lleva el estado; aqui ese estado es una BANDERA por local —un slot de
    // 0/1 que se pone al inicializar y se quita al mover o liberar—, que es
    // como lo resuelve cualquier IR de registros: la alternativa seria
    // etiquetar cada valor en ejecucion para responder algo que el flujo ya
    // decide.
    bool destroy(const pb::Block& b);

    bool destruction(const pb::Drop& d);

    // ¿Un drop POR TIPO tiene algo que destruir? Un 'catch (e)' sin tipo, si
    // (lo decide su etiqueta al ejecutar); un campo puntero, si (lo decide si
    // es un bloque); un local, si su tipo concreto es un objeto propio —un
    // 'T' instanciado con 'int' no tiene nada—.
    bool destructible_by_type(const pb::Drop& d, std::uint32_t slot) const;

    void emit_destroy(Reg r, Reg tag_of = kNoReg, bool solo_bloque = false);

    // ------------------------------------------------------------------ //
    // LIBERAR MEMORIA. Cada objeto tiene un dueño y muere con el:
    //   - un slot propio (local, parametro, binding de 'catch') al cerrar su
    //     ambito o al salir de la funcion, si su bandera dice que sigue vivo;
    //   - un objeto RECIEN HECHO que nadie toma ('f().x', 'crear();') al
    //     cerrar su expresion completa;
    //   - el valor viejo de un lugar al asignarle otro.
    // 'Free' es profundo (se lleva los objetos propios de sus campos), asi
    // que liberar la raiz basta.
    // ------------------------------------------------------------------ //
    bool is_owned_slot(std::uint32_t slot) const {
        return slot_propio_.count(slot) != 0;
    }

    void emit_free(Reg r);

    // if (vivo) { Free(slot); vivo = 0; } — 'Destruir' si se destruye POR SU
    // TIPO (el valor viejo de una asignacion que lo pide, un temporal que el
    // camino de una excepcion suelta).
    void release_if_alive(std::uint32_t slot, bool por_tipo = false);

    // Los slots propios que declaro el ambito 'nivel', del ultimo al primero.
    void release_owned(std::size_t nivel);

    // Los parametros propios, al salir de la funcion.
    void release_params() {
        for (std::uint32_t i = fn_.params; i > 0; --i) release_if_alive(i - 1);
    }

    // ¿'e' nombra un local (o parametro) cuyo valor es un objeto propio?
    bool is_owned_local(const pb::Expr& e) const;

    // ¿El valor de 'e' es un objeto propio?
    bool is_owned_value(const pb::Expr& e) const {
        pb::Type t;
        return concrete_type_of(e, t) && formas_.is_owned(t);
    }

    // --- CELDAS ---------------------------------------------------------- //
    // Un escalar que tiene que vivir en el MONTON es un objeto de UN campo:
    // el de un local al que se le toma la direccion ('&n', y 'p[0]' lo lee)
    // y el valor de un 'T?' de un escalar (-1 sigue siendo null).
    Reg const_int(std::int64_t v, std::uint32_t ln, std::uint32_t col);

    Reg load_slot(std::uint32_t slot, std::uint32_t ln, std::uint32_t col);

    void store_in_slot(std::uint32_t slot, Reg v, std::uint32_t ln, std::uint32_t col);

    Reg cell_with(Reg valor, std::uint32_t ln, std::uint32_t col,
                  std::int32_t layout = -1);

    Reg read_cell(Reg celda, std::uint32_t ln, std::uint32_t col);

    void write_cell(Reg celda, Reg valor, std::uint32_t ln, std::uint32_t col);

    bool is_cell(std::uint32_t slot) const { return celdas_.count(slot) != 0; }

    // ¿El campo 'indice' del objeto de 'acceso' guarda una celda?
    bool is_cell_field(const pb::Expr& acceso, int indice) const;

    // Un escalar que entra donde se espera un 'T?' de un escalar se ENCAJA
    // en una celda nueva, que queda fresca: quien la toma la consume. El
    // literal 'null' ya es -1 y un 'T?' ya es una celda.
    void box_scalar(const pb::Type& destino, const pb::Expr& origen, Reg& r);

    // El tipo concreto de un id del pool de esta unidad.
    bool type_by_id(std::uint32_t id, pb::Type& out) const;

    // Un objeto recien hecho: si nadie lo toma antes de que termine su
    // expresion completa, muere ahi (como un temporal de C++).
    void fresh(Reg r);

    // Alguien se quedo con 'r' (un binding, una asignacion, un parametro por
    // valor, un 'return', un campo): ya no es un temporal.
    void consume(Reg r);

    // Libera un temporal: por su registro, o por su slot si tuvo que
    // guardarse (con su bandera, que un camino de excepcion ya pudo apagar).
    void drop_fresh(Reg r);

    void drop_fresh_values(std::size_t marca);

    // Una salida anticipada suelta los frescos vivos sin desapilarlos: el
    // camino que no salta todavia los tiene.
    void drop_fresh_on_exit(std::size_t desde);

    // ------------------------------------------------------------------ //
    // TEMPORALES: un valor que posee recursos y que nadie recibe
    // ('recibe(R{...})' no le da dueño a nadie) muere al terminar la
    // SENTENCIA que lo produjo, tambien si sale por una excepcion. Es la
    // regla del interprete ('exec_stmt' con su 'finally').
    //
    // Cada temporal es un slot sintetico con su BANDERA, igual que una
    // local: asi el desenrollado (la limpieza de la funcion y los pads de
    // 'try') lo destruye con la misma maquinaria, sin un camino aparte.
    // ------------------------------------------------------------------ //
    void register_temporary(Reg valor, const pb::HookRef& hook);

    // Un temporal que se destruye POR SU TIPO ('temp_by_type'): posee sin
    // declarar '__free__', o es un 'T'. Mismo slot con bandera que uno con
    // hook; al morir, 'Destruir'.
    void register_temporary_by_type(Reg valor);

    // Destruye los temporales apilados desde 'marca', del ultimo al primero.
    bool drop_temporaries(std::size_t marca);

    // if (vivo) { __free__(temporal); vivo = 0; }
    bool destroy_temporary(std::uint32_t slot);

    // Las destrucciones de los ambitos abiertos, de dentro hacia fuera, hasta
    // 'hasta' sin incluirlo. Es lo que corre una salida ANTICIPADA.
    bool destroy_until(std::size_t hasta);

    void clear_flag(std::uint32_t slot);

    void set_flag(std::uint32_t slot);

    // La funcion que implementa un hook, por indice en el programa.
    //
    // El simbolo del hook da el NOMBRE; la unidad la decide el tipo dueno,
    // porque dos tipos pueden declarar cada uno su '__free__' y el nombre
    // suelto no distingue.
    bool hook_function(const pb::HookRef& ref, int& indice) const;

    // Los temporales que produzca la sentencia mueren al terminarla.
    bool lower_statement(const pb::Stmt& s);

    // Una salida ANTICIPADA ('return', 'break') suelta los temporales que
    // siguen vivos desde 'desde' sin desapilarlos: el camino que NO salta
    // todavia los tiene y los suelta al cerrar su sentencia (la bandera
    // impide que mueran dos veces).
    bool drop_temporaries_on_exit(std::size_t desde);

    bool lower_single_statement(const pb::Stmt& s);

    bool lower_var_decl(const pb::Stmt& s);

    // 'move x': el valor cambia de dueno, asi que este ambito deja de
    // destruirlo. En ejecucion no mueve NADA —el valor ya esta donde esta—;
    // lo unico que ocurre es que la bandera se apaga. Que la lectura ilegal
    // posterior sea un error lo decide el frontend, no la VM.
    bool lower_move(const pb::Expr& objetivo, bool libera = false);

    // 'free p': llama al destructor AHORA y apaga la bandera, para que el
    // cierre del ambito no lo destruya otra vez.
    bool lower_free(const pb::Stmt& s);

    bool lower_return(const pb::Stmt& s);

    bool yield_on_return(const pb::Expr& valor);

    bool lower_if(const pb::IfStmt& nodo);

    bool lower_loop(const pb::Stmt& s);

    // 'match' -> el sujeto en un slot y una cadena de comparaciones.
    //
    // No una tabla de saltos: 'br_table' es DENSA (una entrada por cada valor
    // entre el minimo y el maximo) y un enum con valores explicitos
    // ('OK = 200, ROTO = 500') generaria trescientas entradas para dos casos.
    // La cadena no tiene ese problema y sale del 'Branch' que ya existe.
    //
    // El sujeto se evalua UNA vez: 'match (next_pending())' no puede llamar a
    // 'siguiente' una vez por caso.
    bool lower_match(const pb::Stmt& s);

    bool lower_loop_jump(const pb::Stmt& s);

    // ------------------------------------------------------------------ //
    // expresiones
    // ------------------------------------------------------------------ //
    bool lower_expression(const pb::Expr& e, Reg& dst, bool descartar);

    bool lower_literal(const pb::Expr& e, Reg& dst);

    // ¿Es de coma flotante? Se decide por el tipo ESTATICO que el HIR anota,
    // no por la forma del nodo: '1 + x' con x float es una suma de floats.
    bool is_float(const pb::Expr& e) const;

    bool lower_binary(const pb::Expr& e, Reg& dst);

    // 'a and b' -> "si a, vale b; si no, 0". El lado derecho SOLO se evalua
    // si hace falta, que es lo que significa cortocircuitar.
    bool lower_logical(const pb::Expr& e, Reg& dst);

    void emit_store(std::uint32_t slot, Reg valor, const pb::Expr& e);

    // valor & 0xFF: un 'byte' son los 8 bits de abajo
    Reg mask_byte(Reg valor, const pb::Expr& e);

    bool lower_unary(const pb::Expr& e, Reg& dst);

    bool lower_assignment(const pb::Expr& e, Reg& dst);

    // ------------------------------------------------------------------ //
    // nombres, conversiones y agregados
    // ------------------------------------------------------------------ //
    bool lower_identifier(const pb::Expr& e, Reg& dst);

    // 'cast<T>(x)' entre numericos: en una maquina no es la misma operacion
    // en los dos sentidos, asi que el par viaja en la instruccion.
    bool lower_conversion(const pb::Expr& e, Reg& dst);

    // 'hecho' = true si el '==' / '!=' lo resolvio un '__eq__'.
    bool hook_equality(const pb::Expr& e, Reg izq, Reg der, Reg& dst,
                           bool& hecho);

    // 'cast<T>(x)' con un nominal en el par. En orden:
    //   1) un ENUM sin payload como destino: el valor ya ES el entero;
    //   2) el '__cast__' que la imagen registra para (origen, destino): si
    //      tiene cuerpo, una llamada; si es PROTOTIPO, lo pone la maquina
    //      (ancho fijo) o no hace nada (vuelta a un primitivo, que ya cabe);
    //   3) si no hay ninguno, falla con su nombre: el frontend no deberia
    //      dejarlo pasar, y un valor sin convertir seria otro programa.
    bool table_conversion(const pb::Expr& e, Reg& dst);

    // ¿'nombre' es un enum SIN payload de esta unidad? Lo dice la tabla de
    // simbolos que viaja en el HIR, igual que en el interprete.
    bool is_simple_enum(const std::string& nombre) const;

    // La funcion de la imagen que implementa ese '__cast__'. Los overloads
    // comparten nombre, asi que se distinguen por la FIRMA (origen, destino),
    // leida en el pool de la unidad que declara cada uno. No sirve buscar la
    // unidad duena del simbolo: un paquete que re-exporta ('d_types') lleva
    // COPIAS de los simbolos de su submodulo, y la tabla de la imagen puede
    // apuntar a la copia.
    int cast_function(const pb::Symbol& simbolo) const;

    // El tipo escrito como se lee, para un diagnostico. Un mensaje que solo
    // diga "un tipo que no represento" no le sirve a quien tiene que decidir
    // si eso importa.
    // VM001: ¿el tipo 'type_id' del pool de esta unidad es, o contiene, un
    // tipo funcion ('fn(A) -> R', tambien dentro de un '?' o de los
    // argumentos de un generico)? Entonces se rechaza con su posicion: las
    // funciones como valores solo las ejecuta el interprete. Se mira AQUI, al
    // bajar cada funcion, y no al cargar la imagen: una libreria puede
    // declarar 'sort_by(fn(T ptr, T ptr) -> int cmp)' y un programa que no la
    // usa tiene que seguir corriendo en la VM.
    bool reject_function_value(std::uint32_t type_id, std::uint32_t ln,
                               std::uint32_t col);

    // El primer tipo funcion dentro del tipo 'type_id' del pool, o nullptr.
    const pb::Type* function_type_of(std::uint32_t type_id) const;

    // El cuerpo de una funcion de LIBRERIA que recibe o devuelve un valor
    // funcion: los mismos parametros (para que la llamada cuadre) y una
    // sola instruccion que falla con VM001 en su posicion. Explicito al
    // EJECUTARLA, nunca otro comportamiento; y si nadie la llama, no cuesta
    // nada.
    void trap_function_value(const pb::FunctionDecl& decl,
                             const std::vector<hir::Slot>& slots,
                             const pb::Type& found, std::uint32_t ln, std::uint32_t col);

    std::string notation(std::uint32_t id) const;

    // Por que ese tipo no baja, cuando hay algo que explicar.
    std::string why_not(std::uint32_t id) const;

    // El tipo de una expresion.
    //
    // Un IDENTIFICADOR no lleva 'type_id' en el HIR (el emisor solo anota las
    // expresiones DERIVADAS), asi que su tipo es el que se declaro al abrir
    // el slot o la global. Sin esto 'p.x' no sabia sobre que struct estaba.
    // El 'type_id' de un tipo ESCRITO (el de una rama 'catch'), buscandolo
    // por su clave en el pool de la unidad; 0 si el pool no lo tiene.
    std::uint32_t written_type_id(const pb::Type& tipo) const;

    std::uint32_t type_id_of(const pb::Expr& e) const;

    // El tipo declarado de una global: se busca en las sentencias de nivel de
    // modulo de la imagen entera, porque una global puede venir de otra unidad.
    std::uint32_t global_type_id(const std::string& nombre) const;

    // El tipo con NOMBRE al que se llega desde 'id', atravesando los punteros
    // que haya por medio. 'nullptr' si no se llega a ninguno.
    const pb::Type* nominal_of(std::uint32_t id) const {
        return nominal_of(module_, id);
    }

    static const pb::Type* nominal_of(const pb::Module& modulo, std::uint32_t id) {
        if (id >= static_cast<std::uint32_t>(modulo.types_size())) {
            return nullptr;
        }
        const pb::Type* tipo = &modulo.types(static_cast<int>(id));
        for (int i = 0; i < 8 && tipo != nullptr &&
                        (tipo->kind() == pb::POINTER ||
                         tipo->kind() == pb::NULLABLE); ++i) {
            tipo = tipo->has_inner() ? &tipo->inner() : nullptr;
        }
        if (tipo == nullptr || tipo->kind() != pb::NOMINAL) return nullptr;
        return tipo;
    }

    // La variante que nombra el callee de un patron ('Fig.Circulo' o
    // 'fig.Figura.Circulo'): por el ultimo tramo.
    static const pb::EnumItem* sum_item(const pb::EnumDecl& en,
                                            const pb::Expr& callee);

    // La unidad cuyo modulo declara 'en' (por su direccion), o nullptr.
    const pb::Module* module_with_enum(const pb::EnumDecl* en) const;

    // El codigo de 'ToStr' de una expresion: por su 'type_id' y, si el pool
    // de la unidad no lo tiene, por el tipo ESCRITO del binding.
    int as_text_of(const pb::Expr& e) const;

    // --- SEMANTICA DE VALOR -------------------------------------------- //
    // Un struct es un VALOR: guardarlo en otro dueno (ligar, asignar, pasar
    // por valor, meterlo en un campo) lo COPIA, y la copia es profunda en sus
    // objetos propios. Es la regla del interprete ('copy_on_bind'). Solo se
    // copia lo que sale de un LUGAR —una variable, un campo, una celda—: un
    // valor recien hecho ('C{...}', 'f()', 'move x') ya no es de nadie y se
    // entrega tal cual.

    // El tipo concreto de un tipo del pool de esta unidad (con la
    // sustitucion de la instancia, si la hay).
    pb::Type concrete(const pb::Type& t) const {
        return sustitucion_ == nullptr ? t : substitute(t, *sustitucion_);
    }

    // El tipo concreto de una expresion, o false si no se sabe.
    //
    // El HIR no anota el tipo del DESTINO de una asignacion ('e.dentro = c'):
    // entonces se deduce de lo que lo contiene —el campo de su struct, la
    // celda de su puntero—, que es lo que hace falta para liberar lo que
    // habia ahi.
    bool concrete_type_of(const pb::Expr& e, pb::Type& out) const;

    // El tipo concreto del campo 'orden' del struct que construye 'e'.
    bool field_type(const pb::Expr& e, int orden, pb::Type& out) const;

    // El tipo concreto del campo 'k' del payload de la variante 'item' del
    // enum que construye 'e'.
    bool payload_type(const pb::Expr& e, const std::string& item, int k,
                         pb::Type& out) const;

    // El tipo concreto del parametro 'i' de la funcion que llama 'inst' (con
    // la sustitucion de su instancia, si es una).
    bool param_type(const Inst& inst, std::size_t i, pb::Type& out) const;

    static bool is_place(const pb::Expr& e);

    // Si 'e' es un lugar de un tipo con objeto propio, 'r' pasa a ser una
    // copia nueva de lo que habia ahi.
    void copy_if_place(const pb::Expr& e, Reg& r);

    // La forma de los objetos del tipo de 'e' (-1 si no son objetos).
    std::int32_t shape_of(const pb::Expr& e);

    // 'move c.dentro' (y el 'throw c.dentro' que el frontend convierte en
    // eso): el CAMPO cede su valor, no la variable entera. Se marca el campo
    // con -1 ("sin valor": ningun handle vale -1) y su destruccion lo salta.
    // Sin esto, al destruir 'c' se destruia tambien lo que ya se habia
    // cedido, antes de que el nuevo dueño lo usara.
    bool move_field(const pb::Expr& objetivo);

    // El nominal del tipo ESCRITO de un binding de 'catch' (atravesando
    // punteros y nullables), o nullptr.
    const pb::Type* written_nominal(const pb::Expr& e) const;

    // El indice del campo que nombra un 'MemberAccess', segun el struct que
    // declara el tipo del objeto.
    bool field_of(const pb::Expr& acceso, int& indice);

    // El ORDEN de un campo dentro de su struct. Es el orden de declaracion:
    // el mismo que ve el interprete y el que vera el layout nativo.
    int field_order(const std::string& tipo, const std::string& campo) const;

    //: ¿el alias de una unidad ('array.vector') nombra la unidad 'prefijo'
    //: ('vector')? Se compara el ultimo tramo: la identidad de un tipo la
    //: pone el '#export' de su archivo, sin el paquete que lo contiene.
    static bool unit_is(const std::string& alias,
                          const std::string& prefijo);

    bool lower_member(const pb::Expr& e, Reg& dst);

    // '&lvalue'.
    //
    // El valor de un tipo con NOMBRE ya es el handle de su objeto en el
    // monton, asi que su direccion es ese mismo handle: pasarlo a una funcion
    // le da acceso al MISMO objeto, que es exactamente el aliasing que hace
    // el interprete con sus celdas. No hace falta representar la referencia
    // aparte.
    //
    // Sobre un ESCALAR no vale el truco —el valor esta en el registro, no en
    // el monton— y por eso se rechaza aqui en vez de bajarse mal. Hoy el
    // frontend no deja hacer casi nada con un 'ptr int' (ni desreferenciarlo
    // ni operarlo), asi que lo que no baja tampoco se puede escribir.
    bool lower_address(const pb::Expr& e, Reg& dst);

    bool lower_struct_literal(const pb::Expr& e, Reg& dst);

    // El 'enum' que se llama asi, SI alguna de sus variantes lleva payload.
    //
    // La distincion importa porque los dos se representan distinto y no es
    // un capricho: un enum de variantes unidad ES un entero (y por eso
    // 'cast<int>' funciona sobre el), mientras que uno con payload lleva
    // valores dentro y tiene que ser un objeto. Mezclarlos obligaria a que el
    // enum mas simple del lenguaje pagara una asignacion de monton.
    const pb::EnumDecl* sum_enum_of(const std::string& nombre) const;

    // El enum SUMA (con alguna variante con payload) 'nombre' de 'm'.
    static const pb::EnumDecl* sum_enum_in(const pb::Module& m,
                                            const std::string& nombre);

    // La ETIQUETA de una variante: su posicion de declaracion. Es lo que
    // compara un 'match', y basta con que sea estable dentro del enum.
    int variant_index(const pb::EnumDecl& en,
                           const std::string& item) const;

    // 'E.X' de un enum suma: un objeto de un campo con la etiqueta. Una
    // variante SIN payload sigue siendo un objeto, porque el 'match' lee
    // siempre el campo 0 y no puede depender de con cual se construyo.
    bool lower_variant(const pb::EnumDecl& en, const std::string& item,
                  const std::vector<Reg>& payload, const pb::Expr& e,
                  Reg& dst);

    // El enum y la variante que nombra 'E.X', si es de un enum suma.
    const pb::EnumDecl* sum_of_member(const pb::Expr& acceso,
                                        std::string& item) const;

    // ¿'nombre' es un item de enum de alguna unidad? Devuelve su entero.
    bool enum_item(const std::string& nombre, std::int64_t& valor) const {
        return find_item("", nombre, valor);
    }

    bool enum_item_of(const std::string& enum_nombre,
                         const std::string& item, std::int64_t& valor) const {
        return find_item(enum_nombre, item, valor);
    }

    bool find_item(const std::string& enum_nombre, const std::string& item,
                    std::int64_t& valor) const;

    static bool find_item_in(const pb::Module& modulo, const std::string& enum_nombre,
                              const std::string& item, std::int64_t& valor);

    bool lower_call(const pb::Expr& e, Reg& dst, bool descartar);

    // La instancia de un HOOK para el tipo concreto de su receptor (el
    // primer argumento) y, si se sabe, de su resultado.
    int hook_instance(int destino, const pb::Expr& receptor, const pb::Expr* lower_call) {
        pb::Type r;
        if (!concrete_type_of(receptor, r)) return destino;
        pb::Type resultado;
        const bool con = lower_call != nullptr && concrete_type_of(*lower_call, resultado);
        return instancias_.instance_for(destino, {&r}, con ? &resultado : nullptr);
    }

    // La instancia de un hook cuyo receptor es un tipo ya conocido (un
    // destructor al cerrar un ambito).
    int hook_instance(int destino, const pb::Type& receptor) {
        return instancias_.instance_for(destino, {&receptor}, nullptr);
    }

    // ¿El parametro 'i' de la funcion que llama 'inst' es un puntero? Un
    // puntero es un prestamo: pasarle un lugar no copia nada.
    bool param_is_pointer(const Inst& inst, std::size_t i) const;

    // El codigo de 'ToStr' que le toca a un tipo (ver 'Shapes::text_mode'),
    // o -1 si no se sabe escribir.
    int as_text(std::uint32_t id) const {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return -1;
        return as_text(concrete(module_.types(static_cast<int>(id))));
    }

    int as_text(const pb::Type& t) const { return formas_.text_mode(t); }

    // f"a{x}b": los trozos se van pegando de izquierda a derecha. El primero
    // no concatena con nada — arrancar de la cadena vacia costaria una
    // instruccion y una entrada de tabla por cada f-string.
    // El indice de un formato en 'Program::formatos' (deduplicado). El
    // especificador ya lo valido el frontend: '[0][ancho][.precision][tipo]'.
    std::int64_t format_index(int modo, bool repr, const std::string& spec);

    bool lower_interpolated(const pb::Expr& e, Reg& dst);

    // 'sizeof(T)': lo contesta el '__sizeof__' del tipo, que es una funcion
    // como cualquier otra. Sin hook no hay respuesta que dar — el interprete
    // tampoco la tiene.
    bool lower_sizeof(const pb::Expr& e, Reg& dst);

    // 'len(s)' y compania: los primitivos no tienen hooks que llamar, asi
    // que su operacion ES una instruccion.
    bool lower_native(const pb::Expr& e, Reg& dst);

    // 'hash(x)' con el tipo CONCRETO de 'x': en una instancia de un generico
    // ('Dictionary<str, V>') es donde por fin se sabe.
    bool hash_of(const pb::Expr& e, Reg& dst);

    // 's[i]'. Sobre una cadena es nativo; sobre un tipo con nombre lo cumple
    // su '__index__', que es una funcion como cualquier otra.
    bool lower_index(const pb::Expr& e, Reg& dst);

    bool is_pointer(std::uint32_t id) const {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return false;
        return module_.types(static_cast<int>(id)).kind() == pb::POINTER;
    }

    // 'v[i] = x'. Sobre un tipo con nombre lo cumple su '__index_set__';
    // sobre un puntero es la escritura cruda en el bloque.
    bool lower_index_assignment(const pb::Expr& e, Reg& dst);

    // El sitio de llamada que 'resolve' anoto para esta posicion. La posicion
    // es la clave porque es lo unico que comparten los dos recorridos, y dos
    // llamadas no pueden empezar en la misma linea y columna.
    // La llamada que 'resolve' registro en (ln, col). Una posicion solo
    // identifica una llamada DENTRO DE SU ARCHIVO: sin filtrar por la unidad,
    // '__write__(s)' en stdp.libsrx:30:5 se confundia con un 'stdp.println'
    // del programa en la misma linea y columna, y println se llamaba a si
    // mismo hasta reventar la pila.
    struct Loop {
        BlockId cabecera;
        BlockId salida;
        //: cuantos ambitos habia abiertos al entrar: los de mas adentro son
        //: los que un 'break' o un 'continue' tiene que destruir
        std::size_t ambitos = 0;
        //: cuantos temporales habia vivos al entrar (idem)
        std::size_t temporales = 0;
    };

    // --- constantes y tablas del PROGRAMA ------------------------------ //
    // Las cadenas se internan por TEXTO: dos literales iguales comparten
    // indice, y eso es lo que hace que comparar dos 'str' constantes con
    // '==' de la respuesta correcta comparando enteros.
    std::int64_t intern(const std::string& texto);

    int host(const hir::Function& f);

    Firma signature_of(const hir::Function& f) const { return prototype_signature(image_, f); }

    // Una global de ESTA unidad por su nombre suelto. Una de otra unidad se
    // nombra por su ruta ('constants.PI', ver 'route_to_other_unit'): buscarla
    // por el nombre solo confundia dos globales homonimas de dos librerias.
    int global_index(const std::string& nombre) const {
        return global_of(unidad_, nombre);
    }

    bool global_in_cell(int g) const {
        return g >= 0 && program_.globals[static_cast<std::size_t>(g)].celda;
    }

    int global_of(const std::string& unidad, const std::string& nombre) const;

    // La unidad de la imagen con ese alias ('' = el main), o nullptr.
    const hir::Unit* unit_of(const std::string& alias) const;

    // 'a.b.c' si 'e' es una cadena de accesos sobre un nombre; si no, false.
    static bool path_of(const pb::Expr& e, std::vector<std::string>& tramos);

    enum class Route { NoEsRuta, Resuelta, Fallo };

    // 'alias.NOMBRE' (una global de esa unidad) o 'alias.Enum.ITEM' (un item
    // de un enum sin payload de esa unidad). El primer tramo tiene que ser
    // un import de ESTA unidad y no una variable que lo tape. Con un paquete
    // importado entero la unidad son VARIOS tramos ('math.constants.PI' con
    // '#import math'): se busca la unidad mas larga que nombre un prefijo.
    Route route_to_other_unit(const pb::Expr& e, Reg& dst);

    const pb::Module& module_;
    const hir::Program& resolved_;
    Function& fn_;
    Program& program_;
    const hir::Image& image_;
    std::vector<Unsupported>& fallos_;
    // los slots de escalares que viven en una CELDA ('&n')
    std::unordered_set<std::uint32_t> celdas_;
    // el tipo de retorno concreto: un 'return 5' en un '-> int?' se encaja
    pb::Type retorno_;
    //: el catalogo de formas de la imagen y, en una instancia de un
    //: generico, que tipo concreto es cada parametro
    Shapes& formas_;
    Instances& instancias_;
    const Substitution* sustitucion_ = nullptr;
    //: la unidad de lo que se baja ('' = el main) y sus imports
    std::string unidad_;
    hir::Bindings enlaces_;
    std::unordered_map<std::string, std::uint32_t> nombres_;
    //: los bloques HIR abiertos, para saber que muere en una salida anticipada
    std::vector<const pb::Block*> ambitos_;
    //: el pad de aterrizaje activo (-1 = fuera de todo 'try')
    int protegido_ = -1;
    //: la bandera de vivo de cada slot que alguien destruye (por SLOT: dos
    //: locales homonimas tienen cada una la suya)
    std::unordered_map<std::uint32_t, std::uint32_t> banderas_;
    //: los slots cuyo valor es un OBJETO PROPIO (hay que liberarlo al morir)
    std::unordered_set<std::uint32_t> slot_propio_;
    //: por ambito abierto (alineado con 'ambitos_'), los slots propios que
    //: declaro, en orden
    std::vector<std::vector<std::uint32_t>> propios_;
    //: registros con un objeto RECIEN HECHO que todavia nadie tomo; lo que
    //: quede al cerrar la expresion completa se libera (ver 'fresco')
    std::vector<Reg> frescos_;
    //: slots que, al morir, se destruyen POR SU TIPO ('Destruir') y no solo
    //: se liberan: los temporales guardados por si algo lanzaba
    std::set<std::uint32_t> por_tipo_;
    // los temporales que tuvieron que guardarse en un slot (ver 'save_fresh')
    std::unordered_map<Reg, std::uint32_t> fresco_slot_;
    // donde nacio cada temporal: el bloque, la instruccion siguiente y
    // cuantos 'try' estaban abiertos
    struct Origin {
        BlockId lower_block = 0;
        std::size_t pos = 0;
        std::size_t en_try = 0;
    };
    std::unordered_map<Reg, Origin> origen_fresco_;
    //: las regiones con 'finally' abiertas (del 'try' y de sus 'catch'): una
    //: salida anticipada que las atraviesa corre su 'finally'
    std::vector<Finalizer> finales_;
    //: slots propios que el PROXIMO bloque recibe ya vivos
    std::vector<std::uint32_t> propios_al_entrar_;
    //: binding de 'catch (e)' sin tipo -> el slot con la etiqueta con que llego
    std::unordered_map<std::uint32_t, std::uint32_t> etiqueta_de_slot_;
    //: los temporales vivos de las sentencias abiertas (slots), en orden
    std::vector<std::uint32_t> temporales_;
    //: slot de temporal -> la funcion que lo destruye
    std::unordered_map<std::uint32_t, int> temporal_hook_;
    //: los slots de las locales que todavia no se declararon, por nombre y en
    //: el orden en que aparecen
    struct Pending { std::uint32_t slot; std::uint32_t tipo; };
    std::unordered_map<std::string, std::deque<Pending>> pendientes_;
    //: por bloque abierto: que nombre tapo cada declaracion, para devolverlo
    struct Restoration {
        std::string nombre;
        bool habia = false;
        std::uint32_t slot = 0;
        std::uint32_t tipo = 0;
    };
    std::vector<std::vector<Restoration>> restauraciones_;
    //: el 'type_id' de cada slot declarado (por indice)
    std::unordered_map<std::uint32_t, std::uint32_t> tipo_slot_;
    //: las destrucciones que el frontend anoto para cada nombre
    std::unordered_map<std::string, std::vector<const pb::Drop*>> drops_por_nombre_;
    //: por 'try' abierto: los slots declarados dentro de su bloque protegido
    std::vector<std::vector<std::uint32_t>> en_try_;
    //: bindings de 'catch' SIN tipo -> el slot con la etiqueta con que llego
    std::unordered_map<std::string, std::uint32_t> etiqueta_de_binding_;
    //: el tipo ESCRITO de los bindings de 'catch' vigentes
    std::unordered_map<std::string, const pb::Type*> escritos_;
    //: el tipo DECLARADO de cada slot, que el identificador no lleva encima
    std::unordered_map<std::string, std::uint32_t> tipos_;
    std::vector<Loop> bucles_;
    BlockId actual_ = 0;
    bool ok_ = true;
};

}  // namespace suriax::mir::lowering
