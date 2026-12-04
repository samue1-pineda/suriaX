// La clase Lowering: baja el cuerpo de una funcion del HIR a bloques del MIR.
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
    // Donde se cita un RT022: la primera sentencia del 'finally' o, si esta
    // vacio, el 'try'.
    std::uint32_t line = 0;
    std::uint32_t col = 0;
};
// Baja el cuerpo de una funcion; la clase guarda el estado del recorrido
// (bloque en curso, siguiente registro, bucles y ambitos abiertos).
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

    // Devuelve false si algo no se pudo bajar: la funcion queda sin bloques,
    // nunca a medias.
    bool run(const pb::FunctionDecl& decl,
             const std::vector<hir::Slot>& slots,
             std::uint32_t ln, std::uint32_t col,
             const std::vector<std::string>& direcciones = {});

    // El bloque de desenrollado de la funcion: destruye, con sus banderas y
    // en orden inverso de declaracion, todo slot destruible que siga vivo y
    // relanza. Todo bloque fuera de un 'try' manda aqui sus excepciones.
    bool function_cleanup();

    // Termina el bloque en curso relanzando lo que esta en <lanzado> con la
    // etiqueta que trae (-1 = la de <etiqueta>).
    void rethrow_in_flight();

    // Destruye el slot 'indice' (si su bandera dice que sigue vivo) con las
    // destrucciones anotadas para su nombre, ligado a ESE slot: dos locales
    // homonimas tienen slots distintos.
    bool destroy_slot(std::uint32_t indice);

    // Las destrucciones de cada nombre en todos los bloques de la funcion.
    void collect_drops(const pb::Block& b);

    // Acumula las sentencias de nivel de modulo de una unidad en la funcion
    // de inicializacion. Se llama una vez por unidad: el bloque en curso se
    // conserva entre llamadas.
    bool module_level(const pb::Module& modulo);

    // Cierra la funcion de inicializacion despues de TODAS las unidades (por
    // unidad, las globales de la siguiente quedarian detras de un 'return').
    void close_init();

private:
    BlockId new_block();

    Reg new_reg() { return fn_.regs++; }

    Block& current_block() { return fn_.blocks[actual_]; }

    // El bloque ya termino: lo que sigue es inalcanzable y no se emite.
    bool closed() const { return fn_.blocks[actual_].term != Term::Unreachable; }

    void emit(Inst inst);

    // Puede lanzar una excepcion que el programa atrapa (un RT no: termina).
    static bool can_throw(Op op);

    // Pasa a un slot con bandera los temporales que esperan dueño cuando algo
    // puede lanzar, para que el desenrollado los libere. El guardado se
    // escribe donde nacio el temporal, que domina todos sus usos (tambien
    // las ramas de un 'match' o de un 'and').
    void save_fresh();

    void fail(const std::string& que, std::uint32_t ln, std::uint32_t col) {
        fallos_.push_back(Unsupported{que, ln, col});
        ok_ = false;
    }

    void jump(BlockId destino);

    void branch(Reg cond, BlockId si, BlockId no);

    // --- sentencias ---------------------------------------------------- //
    bool lower_block(const pb::Block& b);

    // Los locales que algun bloque de la funcion destruye, por su nombre
    // base: son los que necesitan bandera.
    void collect_destructibles(const pb::Block& b,
                             std::vector<std::string>& salida) const;

    // --- excepciones --------------------------------------------------- //
    // Etiqueta de un tipo, deduplicada por la misma clave estructural del
    // despacho de hooks ('type_key'): dos escrituras del mismo tipo atrapan
    // lo mismo.
    int tag_of(const pb::Type& tipo);

    int tag_of_id(std::uint32_t id) {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return -1;
        return tag_of(concrete(module_.types(static_cast<int>(id))));
    }

    // --- finally ------------------------------------------------------- //
    // El 'finally' se emite copiado en cada salida del 'try', cada copia con
    // slots propios (ver docs/source/internals/vm.md).
    // Las declaraciones de un bloque en el orden en que 'resolve' les dio
    // slot (collect_slots_block).
    static void declarations_in(const pb::Block& b, std::vector<const pb::VarDecl*>& out);

    // Slots nuevos para las declaraciones de 'b', al frente de sus colas: la
    // proxima bajada de 'b' los usa.
    void inject_slots(const pb::Block& b);

    // Consume los slots originales de las declaraciones de 'b'.
    void consume_slots(const pb::Block& b);

    // Una copia del 'finally' de 'r'. 'en_vuelo': hay una excepcion saliendo
    // (en <lanzado>/<etiqueta>); se guarda aparte porque un 'try' dentro del
    // 'finally' los pisaria, y lo que lance el 'finally' es RT022.
    bool emit_finally(const Finalizer& r, bool en_vuelo);

    void copy_slot(std::uint32_t desde, std::uint32_t hacia);

    bool lower_throw(const pb::Stmt& s);

    // Un slot creado por el MIR (el aterrizaje de una excepcion, el binding
    // de un 'catch'). Va al final: los indices ya emitidos no se mueven.
    std::uint32_t new_slot(Type tipo, const std::string& nombre);

    bool lower_try(const pb::Stmt& s);

    // --- destrucciones ------------------------------------------------- //
    // Las destrucciones de un ambito, cada una guardada por su bandera de
    // vivo (un valor movido o liberado ya no se destruye).
    bool destroy(const pb::Block& b);

    bool destruction(const pb::Drop& d);

    // Si un drop por tipo tiene algo que destruir: un 'catch (e)' sin tipo o
    // un campo puntero (se decide al ejecutar), o un local cuyo tipo concreto
    // es un objeto propio (un 'T' instanciado con 'int' no tiene nada).
    bool destructible_by_type(const pb::Drop& d, std::uint32_t slot) const;

    void emit_destroy(Reg r, Reg tag_of = kNoReg, bool solo_bloque = false);

    // --- liberar memoria ----------------------------------------------- //
    // Cada objeto muere con su dueño; 'Free' es profundo, asi que liberar la
    // raiz basta.
    bool is_owned_slot(std::uint32_t slot) const {
        return slot_propio_.count(slot) != 0;
    }

    void emit_free(Reg r);

    // if (vivo) { Free(slot); vivo = 0; }; con 'por_tipo', 'Destruir'.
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

    // --- celdas -------------------------------------------------------- //
    // Un escalar que tiene que vivir en el monton es un objeto de un campo:
    // un local con '&n' o el valor de un 'T?' escalar (-1 sigue siendo null).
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

    // Encaja en una celda nueva (fresca) un escalar que entra donde se espera
    // un 'T?' escalar. El literal 'null' ya es -1 y un 'T?' ya es una celda.
    void box_scalar(const pb::Type& destino, const pb::Expr& origen, Reg& r);

    // El tipo concreto de un id del pool de esta unidad.
    bool type_by_id(std::uint32_t id, pb::Type& out) const;

    // Un objeto recien hecho: si nadie lo toma antes de que termine su
    // expresion completa, muere ahi.
    void fresh(Reg r);

    // Alguien se quedo con 'r': ya no es un temporal.
    void consume(Reg r);

    // Libera un temporal: por su registro, o por su slot si tuvo que
    // guardarse (con su bandera).
    void drop_fresh(Reg r);

    void drop_fresh_values(std::size_t marca);

    // Una salida anticipada suelta los frescos vivos sin desapilarlos: el
    // camino que no salta todavia los tiene.
    void drop_fresh_on_exit(std::size_t desde);

    // --- temporales ---------------------------------------------------- //
    // Un temporal que posee recursos y que nadie recibe muere al terminar su
    // sentencia, tambien si sale por una excepcion: es un slot sintetico con
    // bandera, como una local.
    void register_temporary(Reg valor, const pb::HookRef& hook);

    // Un temporal que se destruye por su tipo ('temp_by_type'): posee sin
    // declarar '__free__', o es un 'T'.
    void register_temporary_by_type(Reg valor);

    // Destruye los temporales apilados desde 'marca', del ultimo al primero.
    bool drop_temporaries(std::size_t marca);

    // if (vivo) { __free__(temporal); vivo = 0; }
    bool destroy_temporary(std::uint32_t slot);

    // Las destrucciones de los ambitos abiertos, de dentro hacia fuera, hasta
    // 'hasta' sin incluirlo: lo que corre una salida anticipada.
    bool destroy_until(std::size_t hasta);

    void clear_flag(std::uint32_t slot);

    void set_flag(std::uint32_t slot);

    // La funcion que implementa un hook. El simbolo da el nombre y el tipo
    // dueño la unidad: dos tipos pueden declarar cada uno su '__free__'.
    bool hook_function(const pb::HookRef& ref, int& indice) const;

    // Los temporales que produzca la sentencia mueren al terminarla.
    bool lower_statement(const pb::Stmt& s);

    // Una salida anticipada suelta los temporales vivos desde 'desde' sin
    // desapilarlos; la bandera impide que el otro camino los suelte otra vez.
    bool drop_temporaries_on_exit(std::size_t desde);

    bool lower_single_statement(const pb::Stmt& s);

    bool lower_var_decl(const pb::Stmt& s);

    // 'move x': solo apaga la bandera; la lectura posterior la rechaza el
    // frontend.
    bool lower_move(const pb::Expr& objetivo, bool libera = false);

    // 'free p': llama al destructor ahora y apaga la bandera.
    bool lower_free(const pb::Stmt& s);

    bool lower_return(const pb::Stmt& s);

    bool yield_on_return(const pb::Expr& valor);

    bool lower_if(const pb::IfStmt& nodo);

    bool lower_loop(const pb::Stmt& s);

    // 'match': el sujeto en un slot (se evalua una vez) y una cadena de
    // comparaciones, no una tabla de saltos.
    bool lower_match(const pb::Stmt& s);

    bool lower_loop_jump(const pb::Stmt& s);

    // --- expresiones --------------------------------------------------- //
    bool lower_expression(const pb::Expr& e, Reg& dst, bool descartar);

    bool lower_literal(const pb::Expr& e, Reg& dst);

    // Por el tipo estatico que anota el HIR, no por la forma del nodo.
    bool is_float(const pb::Expr& e) const;

    bool lower_binary(const pb::Expr& e, Reg& dst);

    // 'a and b' -> "si a, vale b; si no, 0", con cortocircuito.
    bool lower_logical(const pb::Expr& e, Reg& dst);

    void emit_store(std::uint32_t slot, Reg valor, const pb::Expr& e);

    // valor & 0xFF: un 'byte' son los 8 bits de abajo.
    Reg mask_byte(Reg valor, const pb::Expr& e);

    bool lower_unary(const pb::Expr& e, Reg& dst);

    bool lower_assignment(const pb::Expr& e, Reg& dst);

    // --- nombres, conversiones y agregados ----------------------------- //
    bool lower_identifier(const pb::Expr& e, Reg& dst);

    // 'cast<T>(x)' entre numericos.
    bool lower_conversion(const pb::Expr& e, Reg& dst);

    // 'hecho' = true si el '==' / '!=' lo resolvio un '__eq__'.
    bool hook_equality(const pb::Expr& e, Reg izq, Reg der, Reg& dst,
                           bool& hecho);

    // 'cast<T>(x)' con un nominal en el par. En orden:
    //   1) un enum sin payload como destino: el valor ya es el entero;
    //   2) el '__cast__' registrado para (origen, destino): una llamada, o si
    //      es prototipo, la maquina (ancho fijo) o nada (vuelta a primitivo);
    //   3) si no hay ninguno, falla con su nombre.
    bool table_conversion(const pb::Expr& e, Reg& dst);

    // 'nombre' es un enum sin payload de esta unidad (segun la tabla de
    // simbolos del HIR).
    bool is_simple_enum(const std::string& nombre) const;

    // La funcion de la imagen que implementa ese '__cast__', distinguida por
    // su firma (origen, destino): los overloads comparten nombre, y un paquete
    // que re-exporta lleva copias de los simbolos de su submodulo.
    int cast_function(const pb::Symbol& simbolo) const;

    // VM001: el tipo 'type_id' es, o contiene, un tipo funcion. Se mira al
    // bajar cada funcion y no al cargar la imagen, para que un programa que
    // no usa 'sort_by' siga corriendo en la VM.
    bool reject_function_value(std::uint32_t type_id, std::uint32_t ln,
                               std::uint32_t col);

    // El primer tipo funcion dentro del tipo 'type_id' del pool, o nullptr.
    const pb::Type* function_type_of(std::uint32_t type_id) const;

    // Cuerpo de una funcion de libreria que recibe o devuelve un valor
    // funcion: los mismos parametros y una instruccion que falla con VM001.
    void trap_function_value(const pb::FunctionDecl& decl,
                             const std::vector<hir::Slot>& slots,
                             const pb::Type& found, std::uint32_t ln, std::uint32_t col);

    // El tipo escrito como se lee, para un diagnostico.
    std::string notation(std::uint32_t id) const;

    // Por que ese tipo no baja, cuando hay algo que explicar.
    std::string why_not(std::uint32_t id) const;

    // El 'type_id' de un tipo escrito (el de una rama 'catch'), por su clave
    // en el pool de la unidad; 0 si no lo tiene.
    std::uint32_t written_type_id(const pb::Type& tipo) const;

    // El tipo de una expresion. Un identificador no lleva 'type_id' en el
    // HIR: su tipo es el declarado al abrir el slot o la global.
    std::uint32_t type_id_of(const pb::Expr& e) const;

    // El tipo declarado de una global, en las sentencias de nivel de modulo
    // de toda la imagen.
    std::uint32_t global_type_id(const std::string& nombre) const;

    // El tipo con nombre al que se llega desde 'id' atravesando punteros, o
    // nullptr.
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

    // --- semantica de valor -------------------------------------------- //
    // Guardar un struct en otro dueño lo copia (profundo) si sale de un
    // lugar; un valor recien hecho se entrega tal cual ('copy_on_bind').

    // El tipo concreto de un tipo del pool de esta unidad (con la
    // sustitucion de la instancia, si la hay).
    pb::Type concrete(const pb::Type& t) const {
        return sustitucion_ == nullptr ? t : substitute(t, *sustitucion_);
    }

    // El tipo concreto de una expresion, o false si no se sabe. El destino de
    // una asignacion no lleva tipo en el HIR: se deduce de lo que lo contiene.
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
    // eso): el campo cede su valor, se marca con -1 y su destruccion lo salta.
    bool move_field(const pb::Expr& objetivo);

    // El nominal del tipo ESCRITO de un binding de 'catch' (atravesando
    // punteros y nullables), o nullptr.
    const pb::Type* written_nominal(const pb::Expr& e) const;

    // El indice del campo que nombra un 'MemberAccess', segun el struct que
    // declara el tipo del objeto.
    bool field_of(const pb::Expr& acceso, int& indice);

    // El orden de declaracion de un campo: el mismo que ve el interprete.
    int field_order(const std::string& tipo, const std::string& campo) const;

    // El alias de una unidad ('array.vector') nombra la unidad 'prefijo'
    // ('vector'): se compara el ultimo tramo.
    static bool unit_is(const std::string& alias,
                          const std::string& prefijo);

    bool lower_member(const pb::Expr& e, Reg& dst);

    // '&lvalue'. Sobre un tipo con nombre es el mismo handle; sobre un escalar
    // hace falta una celda.
    bool lower_address(const pb::Expr& e, Reg& dst);

    bool lower_struct_literal(const pb::Expr& e, Reg& dst);

    // El enum que se llama asi, si alguna de sus variantes lleva payload (un
    // enum de variantes unidad es un entero; uno con payload, un objeto).
    const pb::EnumDecl* sum_enum_of(const std::string& nombre) const;

    // El enum SUMA (con alguna variante con payload) 'nombre' de 'm'.
    static const pb::EnumDecl* sum_enum_in(const pb::Module& m,
                                            const std::string& nombre);

    // La etiqueta de una variante: su posicion de declaracion.
    int variant_index(const pb::EnumDecl& en,
                           const std::string& item) const;

    // 'E.X' de un enum suma: un objeto con la etiqueta en el campo 0, tambien
    // sin payload, porque el 'match' siempre lee el campo 0.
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

    // El parametro 'i' de la funcion que llama 'inst' es un puntero (un
    // prestamo: pasarle un lugar no copia nada).
    bool param_is_pointer(const Inst& inst, std::size_t i) const;

    // El codigo de 'ToStr' que le toca a un tipo (ver 'Shapes::text_mode'),
    // o -1 si no se sabe escribir.
    int as_text(std::uint32_t id) const {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return -1;
        return as_text(concrete(module_.types(static_cast<int>(id))));
    }

    int as_text(const pb::Type& t) const { return formas_.text_mode(t); }

    // El indice de un formato en 'Program::formatos' (deduplicado). El
    // frontend ya valido el especificador: '[0][ancho][.precision][tipo]'.
    std::int64_t format_index(int modo, bool repr, const std::string& spec);

    // f"a{x}b": los trozos se pegan de izquierda a derecha, sin arrancar de
    // la cadena vacia.
    bool lower_interpolated(const pb::Expr& e, Reg& dst);

    // 'sizeof(T)': lo contesta el '__sizeof__' del tipo; sin hook no hay
    // respuesta.
    bool lower_sizeof(const pb::Expr& e, Reg& dst);

    // 'len(s)' y compañia: la operacion de un primitivo es una instruccion.
    bool lower_native(const pb::Expr& e, Reg& dst);

    // 'hash(x)' con el tipo concreto de 'x' (en una instancia de un generico
    // es donde por fin se sabe).
    bool hash_of(const pb::Expr& e, Reg& dst);

    // 's[i]': nativo sobre una cadena; sobre un tipo con nombre, su
    // '__index__'.
    bool lower_index(const pb::Expr& e, Reg& dst);

    bool is_pointer(std::uint32_t id) const {
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return false;
        return module_.types(static_cast<int>(id)).kind() == pb::POINTER;
    }

    // 'v[i] = x': su '__index_set__' sobre un tipo con nombre; sobre un
    // puntero, la escritura cruda en el bloque.
    bool lower_index_assignment(const pb::Expr& e, Reg& dst);

    struct Loop {
        BlockId cabecera;
        BlockId salida;
        //: cuantos ambitos habia abiertos al entrar (los que un 'break' o un
        //: 'continue' tiene que destruir)
        std::size_t ambitos = 0;
        //: cuantos temporales habia vivos al entrar (idem)
        std::size_t temporales = 0;
    };

    // --- constantes y tablas del programa ------------------------------ //
    // Las cadenas se internan por texto: dos literales iguales comparten
    // indice.
    std::int64_t intern(const std::string& texto);

    int host(const hir::Function& f);

    Firma signature_of(const hir::Function& f) const { return prototype_signature(image_, f); }

    // Una global de esta unidad por su nombre suelto (una de otra unidad se
    // nombra por su ruta, ver 'route_to_other_unit').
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

    // 'alias.NOMBRE' (una global de esa unidad) o 'alias.Enum.ITEM'. El
    // primer tramo es un import de esta unidad, no una variable que lo tape;
    // con un paquete importado entero se busca la unidad mas larga que nombre
    // un prefijo ('math.constants.PI').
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
