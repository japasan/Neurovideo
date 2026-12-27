# Humanos vs IA · 0.10.3

Aplicación de investigación pediátrica con servidor Python, Gunicorn y SQLite. GitHub almacena el código y Render ejecuta el servicio web. El paquete no contiene datos del estudio.

## Publicación desde GitHub

1. Descomprime el ZIP en una carpeta nueva. Crea un [repositorio privado en GitHub](https://github.com/new) sin inicializarlo con otro README.
2. En la página del repositorio, elige **uploading an existing file**. Sube el contenido de la carpeta, sin el ZIP y sin una carpeta intermedia. Confirma los cambios en la rama principal. Comprueba que se ven directamente `app.py`, `render.yaml` y `requirements.txt`. Si usas Mac, pulsa ⌘ ⇧ . para mostrar `.gitignore` y `.python-version`. También puedes usar GitHub Desktop para incluirlos. Sube únicamente los archivos distribuidos con esta versión.
3. En el [panel de Render](https://dashboard.render.com/) selecciona **New → Blueprint** y conecta ese repositorio. Revisa el plan de pago y el disco antes de confirmar. La configuración propone una instancia Starter, Frankfurt y 10 GB de almacenamiento persistente.
4. Introduce el secreto **ADMIN_PASSWORD** cuando Render lo solicite. Utiliza una contraseña aleatoria única de 24 a 128 caracteres, sin espacios iniciales ni finales. El usuario inicial es **admin**. Ninguna contraseña se incluye en el repositorio.
5. Tras el despliegue, abre la dirección HTTPS del servicio. Comprueba que `/health` devuelve `{"ok": true}`. Entra con el administrador, cambia la contraseña y crea los usuarios en Administración. Prueba con material sintético antes de incorporar datos reales.

La primera inicialización crea únicamente el administrador. Una vez creada la base, las cuentas y contraseñas se gestionan desde el programa. Modificar la variable de entorno no cambia la contraseña de una cuenta existente.

## Configuración manual en Render

Si usas **Web Service** en vez de Blueprint, introduce los siguientes valores.

| Campo | Valor |
|---|---|
| Runtime | Python 3 |
| Root Directory | Vacío si app.py está en la raíz |
| Build Command | `python -m pip install -r requirements.txt` |
| Start Command | `gunicorn app:application --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 180 --umask 0077` |
| Health Check Path | `/health` |
| Disco persistente | `/var/data` |
| NEUROVIDEO_DATA | `/var/data` |
| ADMIN_USER | `admin` |
| ADMIN_PASSWORD | Secreto guardado solo en Render |

El programa lee la dirección HTTPS mediante RENDER_EXTERNAL_URL. Para un dominio propio, define PUBLIC_ORIGIN con el origen exacto, por ejemplo `https://estudio.ejemplo.es`, y accede siempre por él. No uses un sitio estático ni GitHub Pages.

## Datos y actualización

El directorio `/var/data/humanos_080` contiene la base y los vídeos. Mantén una instancia, un proceso y el disco persistente. Al actualizar, sube solo los cambios del código a la rama conectada. Conserva el servicio, el disco y las variables. Las sesiones abiertas pueden requerir recargar la página.

Si ya habías desplegado la 0.8.0, crear un servicio nuevo no transfiere los datos del antiguo. Conserva la instalación original hasta verificar la copia y el acceso. Consulta [Despliegue y comprobaciones](DESPLIEGUE.md).

## Ejecución local

En Mac, utiliza Iniciar.command. Para Windows, Iniciar.bat. El usuario inicial y la contraseña de una instalación local nueva se muestran en Terminal. Se conserva la base local de la versión 0.8.0 si existe. Consulta [LEEME.txt](LEEME.txt) para el funcionamiento de la aplicación.

## Actualizar a 0.10.3 desde 0.8.x o 0.9.0

Haz una copia de la base de datos y los vídeos. Actualiza el código del
repositorio y despliega en el mismo servicio conservando el disco y las
variables. La tabla de referencias se añade automáticamente al arrancar.
No ejecutes el limpiador de datos durante la actualización. Revisa las
referencias pendientes en Administración. Se admiten contraseñas de 6 a
128 caracteres. Para el acceso por Internet recomendamos claves largas
y únicas, especialmente para los administradores.

La apertura individual sustituye al selector global. La actualización
conserva los datos y calcula las fechas de quienes completaron la primera
sesión con una espera inicial de 14 días desde el último caso cerrado.
Si la segunda sesión ya estaba activa en 0.9.0, se conserva el acceso de
quienes terminaron la primera. El plazo configurable en Administración
solo afecta a cierres futuros. Consulta LEEME.txt para las pruebas y los
cambios del banco durante el estudio.

## Cambio desde 0.9.5
La primera actualización cambia de 21 a 14 días el intervalo anterior.
Otros valores configurados y fechas de apertura ya asignadas se conservan.
El reinicio protegido de investigadores conserva los registros de ChatGPT,
Gemini y Claude, incluido su historial, y restablece el intervalo a 14 días.

## Descriptores de IA · 0.10.3

En Administración → Banco de vídeos, despliega el vídeo. Cada una de las cinco consultas de ChatGPT, Gemini y Claude tiene un botón Descriptores debajo de la fecha y la hora. Guarda primero los cambios pendientes de la tabla. Pulsa Descriptores, selecciona los signos y pulsa Guardar consulta. La tabla muestra los términos en el orden registrado. La ficha técnica queda reservada para los datos del vídeo. Las consultas se realizan manualmente fuera de la aplicación.

Registra la fecha real y la hora local de cada consulta. Usa una misma zona horaria en todo el estudio. La hora se puede dejar vacía si se desconoce. Cuando se indica, se comprueba que dos consultas del mismo modelo sobre el mismo vídeo no tengan idéntica fecha y minuto. No hay un intervalo preestablecido.

Con un código de clase 1 o 2, marca los términos en el orden de la respuesta. Puedes filtrar por nombre o grupo. El lado y la región corporal son opcionales. Usa Ninguno si la IA indica que no detecta signos y No valorable si así lo expresa. Pendiente identifica una transcripción incompleta. Para otras clases o un episodio no epiléptico se muestra No procede. Las correcciones quedan en el historial.

La actualización añade columnas a runs al iniciar y conserva las consultas anteriores. El CSV ia incluye el estado y la lista JSON. El CSV descriptores_ia y la tabla homónima de MySQL contienen una fila por signo. La plantilla CSV admite hora en formato HH:MM, estado_descriptores y descriptores en el formato JSON de ia.csv. Se mantienen las plantillas anteriores.

## Versión 0.10.0

Actualiza el contenido del repositorio incluyendo los dos archivos nuevos, `descriptores.json` y `mysql_copy.py`. Mantén el disco persistente y la misma ubicación de datos. No ejecutes el borrado de datos para actualizar.

En las dos sesiones, al seleccionar un código de clase 1 o 2, aparece el bloque opcional de semiología de la tabla 2 de la traducción española de la ILAE 2025. Marca los signos por orden de aparición. Puedes indicar lado y región corporal por signo. Los fenómenos posictales se agrupan aparte y el texto libre se añade al final. Para registrar simultaneidad o repetición de un signo usa el texto libre. Si cambias a otra clase fuera de 1 y 2, se descarta la selección. Los registros antiguos no se modifican. El ZIP de análisis añade descriptores.csv cuando hay datos. La pregunta sobre reactividad conserva el campo interaccion y sus valores históricos. Revisa las fichas anteriores si el criterio de recogida de interacción era distinto.

En Administración e Investigación, pulsa la cabecera de un vídeo para desplegar o plegar su contenido. Pulsa la miniatura para reproducirlo.

## Copia SQL para MySQL 8

En Administración, guarda los cambios pendientes, pulsa «Copia SQL para MySQL» y confirma con tu contraseña. Se incluyen ambas sesiones, datos de prueba, cuentas y verificadores, fichas, referencias, registros e historial de IA y catálogos. Se excluyen las sesiones de acceso y los secretos del servidor. Los vídeos se incluyen por defecto como bloques binarios codificados en hexadecimal. Desmarca la casilla para obtener solo los registros. Evita eliminar vídeos durante la descarga. El SQL contiene información sensible sin cifrar. Guárdalo en almacenamiento cifrado y con acceso restringido, fuera del repositorio.

Antes de importar, verifica que el archivo termine con la línea `-- FIN COPIA`. Si falta, descarta esa descarga incompleta. Cada nueva descarga genera un nombre de base independiente con fecha y hora UTC y un sufijo aleatorio. Importa una sola vez cada archivo. Desde una terminal con el cliente de MySQL y una cuenta con permisos de creación e inserción, sustituye el usuario y el nombre del archivo en este ejemplo.

```sh
mysql -u usuario -p < humanos_ia_FECHA_HORA_SUFIJO.sql
```

El script ejecuta CREATE DATABASE IF NOT EXISTS y USE. No borra bases previas. En la base creada, comprueba que `SELECT * FROM copia_estado` devuelva una fila y que el total de archivos coincida con lo esperado. Las tablas readings y follow conservan las respuestas JSON originales. La tabla descriptores permite consultar los signos por investigador, vídeo, modalidad, sesión y orden. Para recuperar un vídeo, concatena los valores binarios de `SELECT contenido FROM video_bloques WHERE v=1 ORDER BY bloque` sustituyendo 1 por el identificador. Usa clips.ext como extensión y compara el SHA-256 con clips.digest.

La copia es para consulta y recuperación de datos en MySQL. La aplicación sigue trabajando con SQLite. Para restaurar la aplicación directamente conserva también una copia del directorio de datos con el servicio detenido.
