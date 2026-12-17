# webshare-opencode

CLI local para sincronizar la lista de proxies de Webshare con el plugin [opencode-free-proxy-router](https://github.com/shukoilab/opencode-free-proxy-router). Requiere Python 3.11 o superior.

## Instalación

Desde una copia del proyecto:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

Para ejecutar las pruebas: `python -m pip install '.[test]'` y `pytest`.

## API key

Crea una API key en el panel de Webshare y expórtala en el entorno de la sesión. No pases la clave como argumento:

```sh
export WEBSHARE_API_KEY='tu-clave'
```

El nombre puede cambiarse con `--api-key-env NOMBRE`. La herramienta no imprime ni persiste la API key. Las credenciales de cada proxy sí se escriben en el JSON del plugin, que se crea con permisos `0600`; limita el acceso al directorio de configuración.

## Uso

```sh
webshare-opencode sync
webshare-opencode sync --config-dir ~/.config/opencode
webshare-opencode sync --dry-run
webshare-opencode sync --check
webshare-opencode sync --mode backbone --check
webshare-opencode sync --show-proxies
webshare-opencode sync --help
webshare-opencode free-pool --help
```

El destino Linux por defecto es `$XDG_CONFIG_HOME/opencode/free-proxy-router.json`, o `~/.config/opencode/free-proxy-router.json` si `XDG_CONFIG_HOME` no está definido. `--dry-run` obtiene la lista y resume la operación sin escribir. `--check` consulta la API y valida el JSON local sin modificarlo. `--show-proxies` revela expresamente las URLs completas, incluidas las credenciales.

Una salida normal es similar a:

```text
Configuración sincronizada: /home/usuario/.config/opencode/free-proxy-router.json
Proxies: 25 | modo Webshare: direct
```

## Datos y limitaciones

Se utiliza el endpoint oficial `GET https://proxy.webshare.io/api/v2/proxy/list/`, autenticado mediante `Authorization: Token <API key>`. Se sigue el enlace `next` hasta la última página y se valida contra `count` antes de modificar el archivo. La API pagina por `page`/`page_size`; Webshare documenta límite de 60 solicitudes por minuto para listas de proxies y pide esperar 60 segundos tras HTTP 429. La sincronización manual realiza una petición por página.

El modo predeterminado `direct` convierte los campos documentados `username`, `password`, `proxy_address` y `port` en `http://usuario:contraseña@host:puerto`, codificando usuario y contraseña como componentes URL. Para planes que requieran `backbone`, selecciónalo explícitamente con `--mode backbone`. En ambos modos el plugin recibe URLs HTTP. No se comprueba la conectividad de los proxies.

El archivo existente debe ser un objeto JSON válido. Solo se actualiza `httpProxies`; todas las otras opciones, incluido `httpProxy`, se conservan. El plugin documenta `httpProxy` como requerido salvo cuando existe `httpProxies`, así que la lista se configura sin cambiar ese campo. Si falta el archivo, se crea `httpProxies` junto con los valores predeterminados documentados (`alwaysOnProxy: false`, `maxRetries: 8`, `backoffMs: 1000`, `maxBackoffMs: 15000`). Una lista vacía, una respuesta incompleta o un error detienen la operación sin reemplazar el archivo existente. La escritura usa un temporal del mismo directorio y reemplazo atómico; conserva los permisos del archivo preexistente.

No hay autenticación interactiva, sondeo a través de los proxies, tareas programadas ni actualización automática. El comando asume Linux para la ruta predeterminada; usa `--config-dir` en otros entornos.

## Pool de proxies públicos

El subcomando opcional `free-pool` adapta con permiso el script compartido por @sataros221. Descarga fuentes públicas de proxies HTTP, los prueba en paralelo por HTTPS y escribe los que responden:

```sh
webshare-opencode free-pool
webshare-opencode free-pool --min-working 8 --timeout 6
webshare-opencode free-pool --test-url https://api.github.com/zen
webshare-opencode free-pool --out ./mi-config.json
webshare-opencode free-pool --list-only
```

Este modo es independiente de `sync` y no requiere API key. Exige alcanzar `--min-working` (6 por defecto); si no, conserva el archivo. Modifica solo `httpProxies`, conserva `httpProxy` y las demás opciones, y usa escritura atómica con permisos restrictivos para archivos nuevos. `--list-only` imprime las direcciones públicas comprobadas y no escribe la configuración.

Los proxies públicos son operados por terceros y no son confiables. El probe envía una petición GET sin credenciales a `https://api.github.com/zen` por cada proxy candidato; aunque verifica TLS, el operador ve la IP de salida y el destino de conexión. Cambia `--test-url` solo por un endpoint que controles o en el que confíes. No uses este pool para tráfico privado. No se programa ninguna ejecución automática.
