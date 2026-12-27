# Comprobaciones de despliegue · 0.10.3

## Entorno

El archivo render.yaml configura el servicio nativo de Python. El fichero .python-version selecciona la rama 3.12. La entrada WSGI es app:application. El lanzador python3 app.py abre un servidor local en el equipo y se reserva para pruebas locales.

## Migración desde la versión 0.8.0

- Si todavía no hay datos, crea un servicio nuevo desde el repositorio siguiendo el README.
- Si había datos en el servidor anterior, detén las escrituras y haz una copia consistente de la carpeta completa humanos_080, incluida la base estudio.sqlite3 y videos. En la configuración anterior estaba en /data/humanos_080. En el nuevo disco se espera en /var/data/humanos_080. Si conservas un disco con otro punto de montaje, adapta a ese punto tanto NEUROVIDEO_DATA como mountPath.
- Restaura únicamente desde una copia autorizada en el entorno privado, con el proceso detenido. Nunca utilices GitHub para transferir los datos. Mantén las credenciales de la base restaurada, revoca sesiones anteriores y verifica recuentos, usuarios y reproducción antes de retirar la instalación previa.

## Prueba de aceptación

1. Verifica que el servicio arranca, que /health responde y que el acceso sin sesión a /video/1 está bloqueado.
2. Crea dos investigadores de prueba y usa dos navegadores. Comprueba que no pueden acceder a la administración ni a los datos del otro lector.
3. Sube un clip sintético y la misma copia con otro nombre. El segundo intento debe indicar que el vídeo ya existe. Comprueba reproducción y avance por el vídeo.
4. Guarda lecturas en modo de prueba y revisa los recuentos de primera y segunda sesión en Investigación. Exporta el análisis y comprueba la apertura del archivo.
5. Reinicia el servicio y confirma que se conservan cuentas, clips y respuestas. Prueba el tamaño máximo de vídeo previsto. El servicio de alojamiento puede aplicar límites inferiores a los 2 GB por archivo que admite la aplicación.

## Antes de utilizar vídeos clínicos

El repositorio debe contener solo el programa. El archivo .gitignore es una ayuda para Git local. No impide subir archivos por el navegador. Los vídeos conservan sus imágenes, audio y metadatos. La aplicación no anonimiza el material y no incluye segundo factor ni cifrado propio de los archivos.

Revisa el alojamiento, los permisos institucionales, el acceso, la protección de datos, la conservación y las copias con los responsables del centro. El uso de una región europea por sí solo no garantiza el cumplimiento. Mantén la plataforma en pruebas con datos ficticios hasta validar estos aspectos.

Conserva copias cifradas y consistentes del disco y ensaya la restauración de forma aislada. El ZIP de análisis no sustituye a esas copias.

- [Conexión de Render con GitHub](https://render.com/docs/github)
- [Configuración de Blueprint](https://render.com/docs/blueprint-spec)
- [Discos persistentes](https://render.com/docs/disks)
- [Versiones de Python](https://render.com/docs/python-version)
