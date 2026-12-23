# Boletín Climático de Colombia

Boletín mensual de temperatura, precipitación y humedad de Colombia y sus regiones naturales frente a 1991–2020, con un formato inspirado en los Climate Bulletins de Copernicus C3S. No es un producto de Copernicus ni de ECMWF.

Sitio: <https://manuel1211.github.io/colombia-climate-bulletin/>

## Publicar un mes

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt      (Linux o macOS: .venv/bin/python)
.venv\Scripts\earthengine authenticate                       (solo la primera vez)
.venv\Scripts\python -m boletin --year 2026 --month 12
```

Falla con un mensaje claro si el mes no está completo en alguno de los datasets. La primera vez descarga toda la serie desde 1984 a `cache/` (unos 2 minutos); después, solo el año en curso. No hay que editar `index.html`: la página lee los meses de `data/index.json`.

`--desde 2026-01` regenera también los meses anteriores, y `--sin-descarga` usa la caché. El proyecto de Earth Engine se puede cambiar con la variable de entorno `EE_PROJECT`.

Para verlo en local: `python -m http.server 8000`. Pruebas: `python -m pytest`.

## Datos y método

| Variable | Fuente |
|---|---|
| Temperatura media, máxima y mínima; humedad relativa; humedad del suelo (0–7 cm) | ERA5-Land, `ECMWF/ERA5_LAND/DAILY_AGGR` |
| Precipitación | CHIRPS v3, `UCSB-CHC/CHIRPS/V3/DAILY_RNL` |

- Climatología 1991–2020 por mes calendario; rankings desde 1984.
- Promedios regionales ponderados por el área de cada celda dentro de la región, en la malla nativa.
- Regiones naturales del IDEAM, no departamentos: ver [`geo/README.md`](geo/README.md).
- San Andrés, Providencia y Santa Catalina va aparte. ERA5-Land no tiene datos allí: la temperatura y la humedad relativa salen de ERA5 (`ECMWF/ERA5/HOURLY`, ~28 km) y no hay humedad del suelo.
- La página "Por departamento" usa los límites del DANE (MGN 2025) y es un análisis complementario; el resto del boletín usa regiones naturales.

## Código

`boletin/extraccion.py` descarga de Earth Engine; `campos.py` calcula promedios regionales; `calculo.py`, anomalías y rankings; `narrativa.py`, los textos; `mapas.py`, los PNG; `publicar.py` arma los archivos del sitio.
