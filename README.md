# Commodity Market Intelligence (v1.0)

Análisis y pronóstico experimental de 9 commodities (agricultura, energía y metales).
Un pipeline en Python descarga precios, calcula indicadores, pronostica a 1 semana y 3 meses,
guarda cada pronóstico en un registro que solo se anexa y genera JSON. Una web en Next.js los lee en build.

> Información de mercado. No es consejo de inversión. Los pronósticos son experimentales y pueden fallar.

## Correr en local

Requisitos: [`uv`](https://docs.astral.sh/uv/) y Node >= 20.

```bash
# 1. Pipeline con datos de ejemplo (sin red). Genera data/sample/{prices,ledger,export}
cd pipeline && uv run python -m pipeline.run --sample

# 2. Web (usa data/export/ si existe y si no data/sample/export/, con franja "Sample data")
cd web && npm install && npm run dev
```

Otros comandos:

```bash
cd pipeline && uv run pytest && uv run ruff check .   # tests y lint
cd web && npm run build                                # build de producción
cd pipeline && uv run python -m pipeline.run --only soybeans   # un solo mercado
cd pipeline && uv run python -m pipeline.run                   # datos reales (Yahoo, necesita red)
```

Si Yahoo no responde o los datos no pasan las validaciones, el pipeline **aborta con error**: nunca inventa datos.

## Estructura

| Carpeta | Contenido |
|---|---|
| `pipeline/pipeline/` | `config` (mercados), `prices` (conectores), `indicators`, `forecast`, `backtest`, `ledger`, `texts`, `export`, `run` |
| `pipeline/tests/` | tests de indicadores a mano, no-fuga, backtest, cadena del registro y export |
| `web/` | Next.js (App Router) + TypeScript + ECharts; páginas estáticas |
| `data/ledger/` | `forecasts.jsonl` y `outcomes.jsonl` (solo-anexar, hash encadenado) |
| `data/export/` | JSON para la web (`index`, `track_record`, `commodity/<id>`) |
| `data/sample/` | lo mismo con datos sintéticos, para desarrollar sin red |
| `docs/mockups/` | diseño validado de las 7 pantallas |

Los precios (`data/prices/`, `data/sample/prices/`) se regeneran en cada corrida y no se versionan.

## Cómo funciona el workflow

`.github/workflows/nightly.yml` corre de martes a sábado a las 09:00 UTC y a mano (*Run workflow*). Espera a que Yahoo consolide la barra del día: a las 00:45 UTC el cierre de maíz, trigo y Brent estaba en otro contrato (hasta 4,5% de diferencia) y a las 03:01 ya estaba reescrito, así que una barra solo se acepta 32 horas después del inicio de su fecha (`prices.SETTLE_DELAY`). Si aun así la fuente reescribe el último cierre de un pronóstico ya registrado (> 0,1%), el pipeline lo corrige con una línea nueva (`supersedes_id`); la anterior queda intacta:

1. `uv run pytest`: incluye verificar la cadena de hashes de cualquier registro commiteado.
2. `uv run python -m pipeline.run`: precios → indicadores → backtest → pronóstico → registro → resultados vencidos → JSON.
3. Commitea `/data` si cambió. Ese commit dispara el deploy en Vercel.

Para Vercel: proyecto con *Root Directory* = `web` y activada la opción de incluir archivos fuera del
directorio raíz (la web lee `../data`).

## Cómo funciona el modelo (resumen)

- Objetivo: retorno logarítmico a h días hábiles (1W = 5, 3M = 63). Dirección con banda muerta de 0,25σ.
- Media: promedio igual de caminata aleatoria, deriva histórica y Ridge sobre features técnicas. σ = promedio de volatilidad realizada 60d y EWMA.
- Backtest walk-forward con purga y embargo igual al horizonte, sobre muestras no solapadas.
- **Compuerta de habilidad:** si el conjunto no supera de forma convincente a las referencias simples
  (tasa base y caminata aleatoria), el pronóstico queda "Experimental" y la confianza en "Baja".
- Los números los producen modelos; los textos de la vista Simple salen de plantillas (`texts.py`).
- Registro: una línea por pronóstico con `prev_hash` y `content_hash` (SHA-256). Una corrección es una línea nueva con `supersedes_id`.

## Cómo agregar un mercado

1. Agregar una entrada en `COMMODITIES` de `pipeline/pipeline/config.py`:

   ```python
   "soymeal": {"name": "Soybean meal", "group": "agriculture", "ticker": "ZM=F",
               "unit": "USD/st", "sample_price": 310.0},
   ```

2. Correr el pipeline (`uv run python -m pipeline.run`). La web genera la página y la tarjeta sola.

Un grupo nuevo requiere además sumarlo a `GROUPS` (`config.py`), a los textos de `texts.py` y `export.py`, y a `web/lib/content.ts`.

## Fundamentales (v1.1)

- **COT (CFTC)**: posicionamiento semanal de fondos por mercado (`pipeline/pipeline/cot.py`, API pública sin clave).
  Se muestra en la vista Profesional y una frase en la Simple. El Ridge solo lo usa si una ablación pareada
  (mismas fechas, con vs sin COT) lo mejora de forma convincente (t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras)); si no, queda como contexto.
  Cada reporte se considera conocido 7 días después del martes que describe (nunca antes de publicarse).
  Si la CFTC no responde, la corrida sigue con solo precios y avisa; el registro anota en `inputs` qué insumos usó.
- **Inventarios (EIA)**: crudo de EE.UU. (WTI, Brent) y gas almacenado (natgas) en `pipeline/pipeline/eia.py`.
  Necesita una clave gratuita (https://www.eia.gov/opendata/) en la variable `EIA_API_KEY`; en GitHub va como
  secreto del repositorio (nunca en el código). Mismo criterio que el COT: contexto en la web y feature del Ridge solo si
  la ablación pareada lo mejora (t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras)). Cada dato se considera conocido 7 días después del viernes que describe.
  Sin clave o si la EIA falla, la corrida sigue sin inventarios y avisa.
- **Condición de cultivos (USDA NASS)**: % de soja, maíz y trigo de invierno en estado bueno o excelente (`pipeline/pipeline/usda.py`).
  Clave gratuita en `USDA_API_KEY` (secreto de GitHub). Solo hay dato en campaña; fuera de ella queda como contexto vencido.
  Mismo criterio de ablación (t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras)). Cada dato se considera conocido 3 días después del domingo que describe.
- Para agregar un mercado a estas fuentes: campos `cot_code`, `eia` (`crude` | `gas`) y `usda` (`commodity`, `class`) en `config.py`.

## Noticias

`pipeline/pipeline/news.py` junta titulares de los RSS públicos de EIA Today in Energy, OilPrice.com, Mining.com,
Investing.com (commodities) y Farm Progress. Solo guarda titular, medio, hora y enlace (nunca el texto), descarta lo de
más de 4 días, duplicados y lo que no menciona ninguno de los 9 mercados, y etiqueta por palabras clave. Salen en
`data/export/news.json` y se muestran en el resumen, en cada categoría y en cada commodity. Son contexto: no entran al
modelo ni al registro. Una fuente caída no frena la corrida; si caen todas, la web lo avisa. Para sumar un medio:
agregarlo a `FEEDS` (debe ser un RSS 2.0 público). Cobertura de agricultura limitada: no hay feeds abiertos buenos.

## Cambios de contrato (roll) en series continuas

Las series `=F` de Yahoo saltan al vencer cada contrato. Medido con datos reales: en maíz y soja, la mitad de los
movimientos de más de 4σ caen en el ~2% de días que siguen a un vencimiento (en gas natural, 17 de 32 en el 5%).
En petróleo y metales no se detecta efecto. `pipeline/pipeline/rolls.py` fija en 0 el retorno de esos días
(granos CBOT: día hábil previo al 15 del mes de entrega; gas natural: 3 días hábiles antes del día 1) con un ajuste
hacia atrás. El último precio nunca cambia, las features siguen siendo causales y la web avisa que el histórico está
ajustado. Solo con datos reales; el campo `roll` de `config.py` activa la regla por mercado. Limitación: se pierde el
movimiento real de ese día (típico < 1%) y no se corrige el roll "suave" (carry) de petróleo ni metales.

## Fuera de la v1.0

Auth, usuarios, base de datos, IA conversacional, alertas, fundamentales USDA WASDE (el COT, los inventarios EIA y la condición de cultivos ya están, ver arriba), clima,
curva de futuros, horizontes 6M/12M y otros mercados. Precios con `yfinance` (no oficial; solo uso no comercial).
