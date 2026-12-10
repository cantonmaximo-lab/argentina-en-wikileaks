# Argentina en Wikileaks

Los cables diplomáticos de Estados Unidos sobre la Argentina en Cablegate, 2000-2010: cuántos son, quién los escribe y de qué hablan.

**Autor:** Máximo Cantón · contacto: elmaildemaxikiosco@gmail.com
**Versión:** 1.2, 10 de diciembre de 2026
**Informe web:** `index.html` (publicado con GitHub Pages).
**DOI (Zenodo):** [10.5281/zenodo.25020993](https://doi.org/10.5281/zenodo.25020993) (todas las versiones; la versión 1.0 es 10.5281/zenodo.25020994)

Este repositorio es un **recurso descriptivo**: procesa, sistematiza y pone a disposición los cables de Cablegate que mencionan a la Argentina entre 2000 y 2010. No pone a prueba hipótesis ni permite conclusiones causales. Los cables registran lo que diplomáticos de EE.UU. y sus fuentes dijeron o creyeron en ese momento; no son hechos probados.

## Contenido

| Carpeta o archivo | Qué hay |
|---|---|
| `index.html`, `data.json`, `casos/`, `lib/` | El informe web. `lib/` trae copias locales de d3 (v7), topojson-client y el mapa base de Natural Earth; el sitio no carga nada de otros servidores ni recoge datos de visitantes. |
| `datos/cables_argentina_2000_2010.csv.gz` | Los 9.463 cables con texto completo (comprimido; se lee con `pandas.read_csv` o `readr::read_csv`). |
| `datos/cables_argentina_2000_2010_metadatos.csv` | Metadatos de cada cable: fecha, emisor, clasificación, tags, relevancia. |
| `datos/casos_tematicos.csv`, `datos/partidos_cables.csv` | Asignación de cables a los 19 casos y a los 9 partidos. |
| `datos/control_plusd.csv` | Control del corpus 2000-2004 contra el buscador PlusD de WikiLeaks. |
| `datos/etapa1/`, `datos/etapa2/` | Tablas de los análisis (interlocutores, retratos, secreto, agendas, comentario, series). |
| `scripts/` | Scripts en Python usados para extraer, filtrar y agregar. Las rutas son relativas a la raíz del repositorio; `salida/` y `tmp/` son carpetas de trabajo que los scripts crean. |
| `metodo/` | Libro de códigos de los retratos (v2), instrucciones originales de codificación y consigna de postura. |
| `validacion/` | Resultados de las validaciones humanas: acuerdo en retratos (kappa), interlocutores y precisión de filtros. |

## Fuente

Cablegate (WikiLeaks, versión completa de agosto de 2011, 251.287 cables). Cada cable tiene enlace a `https://wikileaks.org/plusd/cables/<ID>_a.html`.

## Método, en breve

- Corpus: cables con `argen-?\s*tin|buenos\s+aires` en el asunto o el texto. La base de análisis (6.204) excluye las copias regionales donde Buenos Aires solo figura como destinatario.
- Casos y partidos: expresiones regulares con coocurrencia por oración o párrafo. Precisión según lectura humana de 59 cables sorteados: 66% tratan el tema (IC 95% 53-77%), 78% al menos en parte. Los conteos deben leerse como cables que **mencionan** el tema.
- Tono de los retratos: codificado con un modelo de lenguaje (Claude, `claude-opus-5-5`, 9/12/2026, en sesión, sin API). Acuerdo con un codificador humano: 79%, kappa 0,44 (exploratorio). Muestra con semilla 20261209.
- Detalle completo, limitaciones y referencias: sección "Método" del informe.

## Cómo citar

Cantón, M. (2026). *Argentina en Wikileaks: los cables de Cablegate sobre la Argentina, 2000-2010* (versión 1.2). Zenodo. https://doi.org/10.5281/zenodo.25020993

## Cambios

- 1.2 (10/12/2026): la postura de comentario y hechos (120 oraciones) la codificó también un lector humano a ciegas (acuerdo 71%, kappa 0,45; 43% contra 20%, p = 0,01); precisión humana de los 13 casos originales: 41% tratan el tema, 79% al menos en parte (39 cables). Archivos en validacion/.
- 1.1 (10/12/2026): agendas embajada-prensa comparadas por oración (antes por párrafo); se quitó el voto de Cobos de las series interrumpidas (quedan 7 hechos); márgenes de error explicados en lenguaje simple.
- 1.0 (9/12/2026): primera versión.

## Licencia

Código (`scripts/`): MIT. Tablas derivadas, textos y gráficos: CC BY 4.0. Los cables son documentos del gobierno de EE.UU. difundidos por WikiLeaks; su texto se reproduce con fines de investigación.
