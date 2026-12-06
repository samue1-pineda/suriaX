// 'stdlib/sistema/rutas' en la VM: las rutas como las calcula 'os.path' de
// Python ('ntpath' en Windows, 'posixpath' en los demas), en UTF-8.
#pragma once

#include <string>

namespace suriax::rutas {

std::string directorio_actual();                         // os.getcwd()
std::string entorno(const std::string& nombre);          // os.environ.get(n, "")
std::string separador();                                 // os.sep
std::string absoluta(const std::string& ruta);           // os.path.abspath
std::string normaliza(const std::string& ruta);          // os.path.normpath
std::string une(const std::string& a, const std::string& b);  // os.path.join
std::string carpeta_de(const std::string& ruta);         // os.path.dirname
std::string nombre_de(const std::string& ruta);          // os.path.basename
bool es_carpeta(const std::string& ruta);                // os.path.isdir
bool es_archivo(const std::string& ruta);                // os.path.isfile

}  // namespace suriax::rutas
