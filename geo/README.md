# Límites de las regiones naturales

`regiones.geojson` es la capa `regiones_natura2007` del IDEAM, simplificada a unos 200 m:
<https://visualizador.ideam.gov.co/gisserver/rest/services/Hosted/insumos_tyc/FeatureServer/1>

Sigue límites naturales, no departamentales. No incluye San Andrés, Providencia y Santa Catalina.

Para usar otra delimitación, reemplaza el archivo (EPSG:4326, con una columna `region` que tenga
`Caribe`, `Andina`, `Pacifica`, `Orinoquia` y `Amazonia`) y vuelve a generar los meses.
No hace falta descargar de nuevo los datos.
