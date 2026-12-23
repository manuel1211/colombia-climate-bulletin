# Límites

## Regiones naturales

`regiones.geojson` reúne dos fuentes. Las cinco regiones continentales son la capa `regiones_natura2007` del IDEAM, simplificada a unos 200 m:
<https://visualizador.ideam.gov.co/gisserver/rest/services/Hosted/insumos_tyc/FeatureServer/1>

Sigue límites naturales, no departamentales.

El archipiélago de San Andrés, Providencia y Santa Catalina (`San Andres`) es la unidad insular de la capa
"Regiones Naturales" de los datos abiertos del Ministerio de Ambiente:
<https://services6.arcgis.com/hxAwRYAu9QHliJ8T/arcgis/rest/services/Regiones_Naturales/FeatureServer/0>

ERA5-Land no tiene celdas de tierra en las islas: la temperatura y la humedad relativa salen de ERA5 (~28 km) y no hay humedad del suelo. No entra en el promedio nacional.

Para usar otra delimitación, reemplaza el archivo (EPSG:4326, con una columna `region` que tenga
`Caribe`, `Andina`, `Pacifica`, `Orinoquia`, `Amazonia` y `San Andres`) y vuelve a generar los meses.
No hace falta descargar de nuevo los datos.

## Departamentos

`departamentos.geojson` es el Marco Geoestadístico Nacional 2025 del DANE, simplificado a unos 400 m. Se tomó de una
copia en ArcGIS Online, porque el servicio del DANE no respondía (diciembre de 2026):
<https://services.arcgis.com/ioNRSZMYYlx0PUaB/arcgis/rest/services/MGN2025_DPTO_POLITICO/FeatureServer/0>

`codigo` es el código DANE. El 88 usa el mismo polígono que la unidad `San Andres`, para que las cifras coincidan.
Solo se usan en la página "Por departamento" y como líneas de referencia en los mapas.
