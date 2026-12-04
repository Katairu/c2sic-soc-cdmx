# Actualización del módulo sísmico: SSN–UNAM

Esta actualización sustituye el catálogo sísmico USGS filtrado por coordenadas por el feed de últimos sismos del Servicio Sismológico Nacional de la UNAM.

## Fuente y tratamiento

- Fuente de datos: RSS oficial del SSN: https://www.ssn.unam.mx/rss/ultimos-sismos.xml
- Transporte JSON auxiliar: https://api.datosmexico.org/api/v1/sismos/recientes. Su documentación indica que lee el RSS del SSN; se utiliza como espejo de transporte, no como fuente sísmica independiente.
- Si el espejo JSON falla, el script intenta consultar directamente el RSS oficial.
- Las coordenadas solo se representan si vienen explícitamente en el registro. No se geocodifican nombres de localidades ni se inventan epicentros.
- Si una consulta falla, se conserva únicamente el último conjunto conocido cuando ya provenía del SSN. No se reutiliza el antiguo conjunto USGS como si fuera información SSN.
- El mapa utiliza OpenStreetMap y no requiere API Key.

## Limitación importante

El RSS del SSN puede publicar reportes con campos limitados. Si un evento no incluye coordenadas, aparecerá en la tabla si contiene magnitud y descripción, pero no se dibujará en el mapa. Esto es intencional para evitar mostrar ubicaciones estimadas como epicentros oficiales. La actualización tampoco implica que el SSN publique todos los eventos en tiempo real ni que el RSS sea un sistema de alerta.
