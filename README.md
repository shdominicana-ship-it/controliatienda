# CONTROLIA V8 — piloto con servidor local

Tienda independiente de CONTROLIA BMS. Incluye el escaparate anterior, pago al recibir, catálogo y configuración centralizados en SQLite y acceso privado del administrador. El catálogo inicial contiene 19 artículos de demostración: validar productos, precios, imágenes y existencias antes de usar comercialmente.

## Windows: iniciar

1. Instalar Python 3.10 o superior desde https://www.python.org/downloads/ (marcar Add Python to PATH).
2. Extraer el ZIP a una carpeta propia, abrir PowerShell allí y ejecutar `py server.py` (o `python server.py`).
3. La primera vez, escribir una contraseña privada de al menos 12 caracteres; no se mostrará en pantalla. No hay contraseña predeterminada.
4. Abrir http://127.0.0.1:8080/ para la tienda y http://127.0.0.1:8080/admin para administrar. Mantener PowerShell abierto.
5. En cada formulario, guardar los cambios en el borrador y luego pulsar **Guardar y publicar**. Abrir o actualizar la tienda en otra pestaña para ver la revisión publicada.
6. En Contacto y configuración, configurar el WhatsApp comercial y las condiciones de pago contra entrega, incluida cobertura y costos de envío.

No abrir index.html directamente para probar el servidor: al hacerlo solo aparece la demostración local anterior. El servidor no necesita paquetes externos. Para detenerlo, Ctrl+C. Para reiniciar, ejecutar el mismo comando; los datos se conservan en `data/controlia.sqlite3`. Realizar copias de esta base de datos con el servidor detenido. No subir `data/` a GitHub.

## Alcance y límites

- Guardado central de catálogo, identidad, marcas, categorías, ofertas, precios, costos, contenido, contacto y condiciones de entrega. El catálogo público no recibe costos, tarifas profesionales, clientes ni pedidos administrativos.
- Las sesiones son privadas, temporales y se invalidan al cerrar sesión o reiniciar el servidor; incluye contraseña con hash PBKDF2, cookie HttpOnly/SameSite, comprobación de origen y token CSRF. Control de revisiones para evitar sobrescribir cambios publicados por otra sesión.
- El servidor solo escucha en la computadora local (127.0.0.1). No es una implementación lista para Internet: faltan HTTPS, revisión de seguridad de producción, respaldo automatizado, autenticación de clientes y permisos granulares.
- Los perfiles y pedidos de la versión anterior quedan como simulación administrativa; no hay cuentas públicas de clientes ni pedidos centralizados creados por visitantes. El público puede preparar una consulta por WhatsApp si se configura un número. No hay cobros ni reserva de inventario.
- No se transfirieron datos de navegadores anteriores; el catálogo de arranque es de demostración. Los respaldos anteriores se pueden importar mediante los controles correspondientes del panel, verificándolos antes de publicar.
- La publicación de cambios es explícita, no automática; recargar descarta los borradores no publicados.

## Validación

`py test_server.py` ejecuta pruebas de integración HTTP con una base temporal. Se verificaron autenticación, rechazo de solicitudes no autorizadas, token CSRF, publicación, conflictos de revisión, ausencia de datos privados en respuestas públicas, cierre de sesión y persistencia de SQLite al reiniciar. La sintaxis de JavaScript y Python fue comprobada. Las pruebas interactivas completas en navegador quedaron pendientes por restricciones del entorno.

## V9: catálogo masivo
En Productos e inventario, descarga la plantilla CSV y ábrela en Excel. Guarda como CSV UTF-8. Los campos son SKU, nombre, marca, categoría, subcategoría, precio, stock y descripción. Los encabezados no deben cambiar. La categoría y subcategoría deben existir. Los precios usan punto decimal sin separador de miles. La importación actualiza por SKU, deja las filas importadas ocultas y elimina la oferta anterior; revisa cada artículo antes de activarlo y publicar. No incluye lectura directa de XLSX.

Se pueden cargar fotografías JPG, PNG o WebP de hasta 8 MB desde el formulario; se convierten a JPEG de hasta 160.000 caracteres. El piloto conserva las fotos en el JSON de SQLite y tiene un límite global de publicación de 4 MB. Para catálogo comercial amplio se requiere almacenamiento de objetos separado. No se importaron datos ni imágenes de Teknopolis automáticamente.

## V10: pedidos contra entrega (piloto)
Ejecuta `python server.py` y entra en `/admin`. En la barra administrativa, abre **Pedidos y entregas**. Configura zonas, tarifa en RD$, umbral opcional de envío gratis y retiro. No se habilita ninguna zona por defecto. Desde el carrito público se puede cotizar y registrar una solicitud contra entrega. El servidor calcula el precio, valida stock y reserva unidades en una transacción; las cancelaciones devuelven las unidades. Se bloquea la eliminación de productos con pedidos activos. Si cambia el catálogo o se recibe un pedido durante una edición, guarda un respaldo del borrador y recarga antes de publicar. La entrega exige confirmar el importe recibido. El pedido queda pendiente de confirmación por CONTROLIA; no existe integración con transportistas, notificaciones automáticas ni facturación. Las solicitudes antiguas V6 no se convierten automáticamente en pedidos V10. Solo piloto local, sin datos reales, sin HTTPS ni autenticación de clientes. Las pruebas se ejecutan con `python test_server.py` y `python -m unittest -v test_orders_v10`.

## V11: cuentas y permisos (piloto local)
El registro es opcional; el invitado conserva el pago contra entrega. En **Mi cuenta**, el cliente elige un usuario (no correo) y contraseña de 12 caracteres como mínimo. Al crear la cuenta se muestra un código de recuperación de un solo uso; se reemplaza al recuperar la contraseña y se cierran todas las sesiones anteriores. No se envían correos. El propietario usa el acceso administrativo anterior y **Cuentas y permisos** para aprobar profesionales, deshabilitar usuarios y crear operadores de pedidos. Los operadores entran por Mi cuenta y solo pueden consultar y gestionar pedidos; no acceden a costos ni catálogo privado. Las tarifas profesionales aprobadas se aplican exclusivamente al total calculado por el servidor al finalizar el pedido, no a los precios públicos ni a las cotizaciones preliminares. El historial vincula pedidos creados mientras el cliente está autenticado; no reclama pedidos anteriores de invitado. La auditoría registra creación, recuperación y cambios de cuenta, y el historial de pedido identifica al operador. SQLite migra creando tablas adicionales. No exponer el piloto a Internet ni introducir datos reales; falta HTTPS, recuperación por correo verificado, pruebas de navegador, protección de abuso distribuida y revisión de seguridad. Pruebas: `python -m unittest -v test_accounts_v11` y `python test_server.py`.
