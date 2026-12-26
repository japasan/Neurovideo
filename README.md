# Humanos vs IA · 0.9.6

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

## Actualizar a 0.9.6 desde 0.8.x o 0.9.0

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
