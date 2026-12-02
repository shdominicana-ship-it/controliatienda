# CONTROLIA — Guía de lanzamiento y operación

## 1. Antes de publicar
- VPS Linux con Docker Engine, Compose v2, Python 3, Git y acceso SSH protegido por claves. Punto de partida orientativo: 2 vCPU, 4 GB RAM, 40 GB SSD; medir en el VPS.
- Dominio real y registros DNS correctos. Abrir TCP 80/443; SSH restringido a IPs autorizadas. No publicar 8080 ni SQLite.
- Confirmar datos del emisor (razón social y RNC), políticas de garantía/devolución, privacidad, cookies, términos y entrega. Validación por responsable comercial y asesor fiscal/legal. El recibo interno no es comprobante fiscal.
- Confirmar tarifas vigentes, disponibilidad manual, precios públicos vigentes y el Shelly EM no comprable hasta fijar precio. Registrar costos y precios Dealer donde correspondan.
- Confirmar derechos de uso de las fotos de fabricante.
- Desactivar métricas opcionales hasta aprobar privacidad y consentimiento.

## 2. Instalación
Clonar el repositorio autorizado por SSH o método de acceso privado. No pegar tokens ni contraseñas en el repositorio.
```bash
cp production.env.example .env.production
chmod 600 .env.production
nano .env.production
bash scripts/install-production.sh --check
```
Completar PRODUCTION_HOST sin protocolo y contraseña única de al menos 16 caracteres. El modo --check no inicia servicios. No ejecutar --launch hasta autorizar el lanzamiento; lo hace público.
```bash
bash scripts/install-production.sh --launch
docker compose -p controlia-production --env-file .env.production -f compose.production.yml ps
```

## 3. Verificación en servidor
Verificar certificado HTTPS, redirección HTTP, /health y acceso a /admin. Probar compra autorizada, entrega, cobro, liquidación, seguimiento, publicación de producto y precios Dealer. Revisar consola y dispositivos reales. Confirmar que únicamente el proxy es público. Probar concurrencia y recursos del VPS; la medición de CI no establece capacidad del servidor.

## 4. Respaldo externo
El servicio backup genera un SQLite verificado cada 24 horas, conserva 14 días y guarda en volumen independiente del contenedor, pero en el mismo VPS. Para crear y extraer una copia coherente sin detener la tienda:
```bash
umask 077
mkdir -p "$HOME/controlia-export"
docker compose -p controlia-production --env-file .env.production -f compose.production.yml run --rm --no-deps backup python backup_v16.py --directory /app/backups --days 14
docker compose -p controlia-production --env-file .env.production -f compose.production.yml exec -T backup sh -c 'f=$(ls -t /app/backups/controlia-*.sqlite3 | head -1); test -n "$f" && cat "$f"' > "$HOME/controlia-export/controlia-$(date -u +%Y%m%dT%H%M%SZ).sqlite3"
```
Verificar el archivo exportado con SQLite integrity_check y guardar cifrado en almacenamiento independiente con acceso restringido. No subir datos de clientes a GitHub. Automatizar transferencia y alertas una vez seleccionado el destino; comprobar restauración regularmente. La exportación local por sí sola no protege contra pérdida del VPS.

## 5. Recuperación
Detener la app antes de reemplazar su base. Preservar el volumen original y restaurar primero en una ruta nueva con backup_v16.restore_new; esta función rechaza sobrescritura y verifica la integridad. Validar catálogo, pedidos y acceso privado en entorno aislado antes de conmutar. Nunca usar docker compose down -v en producción.

## 6. SEO propuesto (editable)
Título ES: CONTROLIA | Domótica y tecnología inteligente en República Dominicana
Descripción ES: Descubre soluciones Shelly, domótica, automatización y tecnología inteligente. Compra en CONTROLIA y paga al recibir, sujeto a disponibilidad y cobertura confirmada.
Título EN: CONTROLIA | Smart Home Technology in the Dominican Republic
Descripción EN: Discover Shelly and smart home automation solutions. Shop CONTROLIA with payment on delivery, subject to confirmed availability and coverage.
Cargar en los campos administrativos tras aprobación. No prometer disponibilidad, cobertura ni posicionamiento. Revisar indexación tras publicar el dominio.

## 7. Pendientes no automatizables sin servidor y datos reales
DNS/TLS, aprobación legal/fiscal, costes y precios, prueba de compra física, proveedor externo de respaldo cifrado y alertas, prueba de carga y seguridad independiente. SMTP opcional requiere proveedor y salida de red autorizada; no introducir secretos en GitHub. 

## Carga privada de QYVIX antes de publicar
El repositorio público contiene Precio 1; no contiene Precio Dealer. Conserva QYVIX_Importacion_Privada.json fuera del repositorio y con permisos 600. Inicializa primero solo el servicio app, sin proxy público, y ejecuta:

    docker compose -p controlia-production --env-file .env.production -f compose.production.yml up -d --build --wait app
    docker compose -p controlia-production --env-file .env.production -f compose.production.yml exec -T app python import_qyvix_private.py < "$HOME/QYVIX_Importacion_Privada.json"

La carga privada aplica 102 precios Dealer por SKU y fotos del PDF solo cuando falta una foto web. No reemplaza fotos o precios Dealer ya editados. Verificar catálogo y cuenta Dealer autorizada antes de publicar. El documento fuente indica precios sin ITBIS; confirmar tratamiento fiscal. Nunca subir el JSON a GitHub.
