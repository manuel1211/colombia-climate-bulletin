# Límites de las regiones naturales

`regiones.geojson` reúne dos fuentes. Las cinco regiones continentales son la capa `regiones_natura2007` del IDEAM, simplificada a unos 200 m:
<https://visualizador.ideam.gov.co/gisserver/rest/services/Hosted/insumos_tyc/FeatureServer/1>

Sigue límites naturales, no departamentales.

El archipiélago de San Andrés, Providencia y Santa Catalina (`San Andres`) es la unidad insular de la capa
"Regiones Naturales" de los datos abiertos del Ministerio de Ambiente:
<https://services6.arcgis.com/hxAwRYAu9QHliJ8T/arcgis/rest/services/Regiones_Naturales/FeatureServer/0>

Solo tiene datos de precipitación: ERA5-Land no tiene celdas de tierra en las islas. No entra en el promedio nacional.

Para usar otra delimitación, reemplaza el archivo (EPSG:4326, con una columna `region` que tenga
`Caribe`, `Andina`, `Pacifica`, `Orinoquia`, `Amazonia` y `San Andres`) y vuelve a generar los meses.
No hace falta descargar de nuevo los datos.
