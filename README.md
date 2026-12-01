# C2SIC / Centro de Monitoreo de Protección Civil

Dashboard estático para monitor vertical. Reúne visualizaciones y datos públicos de ciberseguridad, meteorología y sismicidad.

## Archivos

- `index.html`: interfaz adaptable a pantallas verticales y escritorio.
- `datos.json`: datos consumidos por el navegador.
- `scripts/update_data.py`: consulta Open-Meteo, USGS GeoJSON y CISA KEV y genera `datos.json`.
- `.github/workflows/update.yml`: ejecuta la actualización cada hora y también permite ejecución manual.

## Puesta en marcha

1. Sustituye los archivos del repositorio por los de esta entrega, conservando la carpeta `.github/workflows/`.
2. En GitHub, abre **Actions** y habilita los workflows si el repositorio los tiene desactivados.
3. Ejecuta manualmente **Actualizar datos del centro de monitoreo** con **Run workflow**.
4. Comprueba que el workflow finalice correctamente y que `datos.json` tenga una fecha `updated` y datos de las fuentes.
5. Publica/sincroniza los archivos del repositorio en el servidor estático. El HTML carga `datos.json` mediante una ruta relativa.

## Fuentes y alcance

- Meteorología: Open-Meteo, condiciones actuales para ocho ciudades mexicanas seleccionadas.
- Sismos: feed `all_day.geojson` del USGS, filtrado por una envolvente geográfica amplia de México.
- Vulnerabilidades: catálogo CISA Known Exploited Vulnerabilities (KEV).
- Kaspersky Cybermap: widget externo embebido en la interfaz.

USGS no sustituye al Servicio Sismológico Nacional de la UNAM. Open-Meteo no sustituye los avisos del SMN/CONAGUA. CISA KEV indica explotación conocida de vulnerabilidades, no compromiso de los sistemas de la institución.

Ransomware, botnets, phishing, volcanes, ciclones, incendios e inundaciones se muestran en esta primera versión como fuentes/enlaces de consulta, no como telemetría automatizada. Se integrarán cuando se valide un feed público adecuado, su estabilidad y sus condiciones de uso. No se muestran conteos ficticios.

## Requisitos y limitaciones

- No requiere backend ni claves API para las tres fuentes automatizadas incluidas.
- El navegador necesita acceso a Internet para el widget Kaspersky, Leaflet y los mosaicos cartográficos.
- GitHub Actions actualiza el repositorio. Si el servidor institucional es independiente de GitHub Pages, también debe existir un mecanismo para sincronizar/publicar los archivos actualizados en ese servidor.
- El dashboard es informativo y no sustituye sistemas oficiales de alerta, protocolos institucionales ni instrucciones de autoridades.
