# CLAUDE.md — Commodity Market Intelligence (v1.0)

Plataforma de análisis y pronóstico de commodities: agricultura, energía y metales.
Principio: KISS. Lo más simple que funcione de punta a punta.

Referencias (solo lectura, no se editan):
- `docs/mockups/` — maquetas validadas de la interfaz (7 pantallas, HTML estático). **Son la fuente de verdad del diseño y los textos de la web.**
- `docs/PRD.md` — documento de producto largo. La v1.0 es un subconjunto; si choca con este archivo, gana este archivo.

## Alcance v1.0
- **9 mercados, 3 grupos** (definidos en `pipeline/pipeline/config.py`; agregar uno = agregar una entrada):
  - Agriculture: soybeans (ZS=F), corn (ZC=F), wheat (ZW=F)
  - Energy: WTI (CL=F), Brent (BZ=F), natural gas (NG=F)
  - Metals: gold (GC=F), silver (SI=F), copper (HG=F)
- Pipeline nocturno: descarga precios, calcula indicadores técnicos, genera pronósticos base, escribe el registro y los JSON de la web.
- Pronósticos a 1 semana (5 días hábiles) y 3 meses (63). Siempre "Experimental" salvo que pasen las puertas de validación.
- Web (7 pantallas, ver mockups): Overview; páginas de categoría Agriculture / Energy / Metals (misma plantilla); página de Commodity con toggle Simple/Profesional (misma plantilla para los 9); Track record.
- FUERA de v1.0: auth, usuarios, base de datos, IA conversacional, alertas, fundamentales (USDA, EIA, etc.), COT, clima, curva de futuros, horizontes 6M/12M, otros mercados.
  La v1.1 ya incorporó parte de esa lista (COT, EIA, USDA, clima como contexto y tendencias a 6M/12M, ver abajo); la caja "Coming next" de la vista Profesional lista lo que sigue pendiente.
- v1.1 (en curso, por pedido explícito): fundamentales por fuente. **COT de la CFTC ya incluido** (`pipeline/cot.py`):
  contexto en la web (Profesional y una frase en Simple) y candidato a feature del Ridge. Solo entra al modelo si una ablación pareada
  (mismas fechas, con vs sin COT) lo mejora con t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras); si no, queda como contexto. `known_at` = martes del reporte + 7 días
  (conservador: feriados corren la publicación). Si la CFTC falla se sigue con solo precios y se avisa; `inputs` en el registro dice qué se usó.
  **EIA incluido** (`pipeline/eia.py`, clave gratuita en `EIA_API_KEY`, secreto de GitHub): inventarios semanales de crudo de EE.UU. (WTI, Brent) y gas almacenado (natgas);
  desvio vs el promedio estacional de 5 años como contexto en la web y candidato a feature del Ridge, con la misma ablación pareada (t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras)).
  `known_at` = viernes de la semana + 7 días. Sin clave o si la EIA falla se sigue sin inventarios y se avisa.
  **USDA incluido** (`pipeline/usda.py`, clave gratuita de NASS QuickStats en `USDA_API_KEY`): condición de cultivos (% bueno + excelente, Crop Progress nacional) de soja, maíz y trigo de invierno.
  Solo existe en campaña (abril-noviembre): fuera de ella el dato se considera vencido (> 21 días) y el modelo con USDA no pronostica. `known_at` = domingo de la semana + 3 días.
  Misma ablación pareada (t >= umbral de Bonferroni (~3; alpha 0,05 sobre las 30 comparaciones, sube con pocas muestras)), evaluada solo en fechas de campaña. WASDE no tiene API estable y queda fuera. Sin clave o si NASS falla se sigue sin el dato y se avisa.
  Login con Google: descartado por el usuario (el sitio sigue público, sin auth).
  **Noticias** (`pipeline/news.py`): titulares de los RSS públicos de EIA, OilPrice, Mining.com, Investing.com y Farm Progress, etiquetados por palabras clave (sin IA).
  Solo se guarda titular, medio, hora y enlace; son contexto en la web (resumen, categorías y cada commodity), nunca insumo del modelo ni del registro. Una fuente caída no frena la corrida.
  La vista Profesional también agrega, en resumen y categorías, la tabla técnica de modelo y, en track record, la tabla de las 30 comparaciones de fuentes extra.
  **Tendencias** (`pipeline/trend.py`, v1.1, por pedido explícito): producto principal. Dónde está el mercado hoy en 4 plazos (actual, 3M, 6M, 12M; los de tendencia son propios y no tocan `HORIZONS`
  de los pronósticos ni el registro). Puntaje y estado salen solo de reglas técnicas fijas; los fundamentals (COT, EIA, USDA) se muestran como argumento descriptivo y NO suman al puntaje mientras
  no pasen la prueba de adopción (Bonferroni). Cada tendencia lleva su frecuencia histórica (casos independientes, sin solape, contra la tasa base) y de ahí sale la convicción:
  "Highly likely" solo con muestra >= 30, frecuencia >= 70% y z >= umbral de Bonferroni (mercados x plazos x lado); "Leaning" con z >= 2; si no, "No clear edge" o "Limited evidence".
  La misma regla juzga el lado alcista y el bajista. La historia es siempre la del propio mercado (no se mezclan) y se muestra aunque sean pocos casos, con una "solidez" Low/Medium/High. Textos por plantillas, sin IA. Estudios de factores (dólar, tasas reales, confianza de China, lluvia de Sudamérica, ENSO, sequía de EE.UU.):
  ninguno superó la corrección por comparaciones múltiples, así que no entran al puntaje; se re-miden cada trimestre.
  Vista Simple de commodity (v1.1, pedido explícito, se aparta de las maquetas): primero la tendencia (por qué, otras cosas que miramos solo si se apartan de lo normal, riesgos, historia);
  el pronóstico estadístico va plegado con dirección, confianza y "Experimental" siempre visibles. En las tarjetas el pronóstico es una línea secundaria.
  **Registro de tendencias** (`pipeline/trend_ledger.py`): cada corrida anota en `data/ledger/trends.jsonl` la tendencia publicada por mercado, plazo y fecha, y en `trend_outcomes.jsonl` lo que pasó al vencer el plazo.
  Mismas reglas que el registro de pronósticos (solo-anexar, hash encadenado, correcciones con `supersedes_id`). Si cambian las reglas de `trend.py`, subir `RULES_VERSION`. Track record cuenta aciertos solo en períodos que no se pisan.
  Los estudios de factores viven en `pipeline/studies/` (se re-corren cada trimestre).
  **Clima y macro como contexto** (`pipeline/context.py`, sin claves): ENSO (NOAA), sequía de EE.UU. (Drought Monitor) y lluvia de Brasil/Argentina en campaña (Open-Meteo, uso no comercial) para granos;
  índice del dólar y bono TIP como lectura de la tasa real (Yahoo; FRED no responde desde GitHub Actions) para oro y plata; dólar y confianza empresarial de China (pedida directo a la OECD; no es el PMI) para cobre. Cada lectura muestra su fecha y la regla económica habitual,
  aclarando que no cambia la tendencia. Una fuente caída no frena la corrida; datos vencidos no se muestran; nunca entran al modelo ni al registro. Gas natural: grados-día en 5 ciudades de EE.UU. (Open-Meteo), calefacción nov-mar y aire acondicionado jun-sep, últimos 30 días contra los 10 años previos (en pruebas no anticipó el precio).

## Stack
- Monorepo: `/pipeline` (Python), `/web` (Next.js + TypeScript), `/data` (archivos generados), `/docs`.
- Pipeline: Python >= 3.10, `uv`, pandas, numpy, scikit-learn, pyarrow, yfinance, pytest, ruff. Sin statsmodels/arch/LightGBM en v1.0 (volatilidad con EWMA; modelo ML = Ridge).
- Datos: Parquet (precios) y JSON/JSONL (salidas). Sin base de datos.
- Ejecución: GitHub Actions con cron nocturno; commitea `/data` y eso dispara el deploy en Vercel.
- Web: Next.js (App Router) leyendo los JSON en build time (páginas estáticas), ECharts, desplegado en Vercel. Toggle Simple/Profesional con estado en cliente que se conserva al navegar.
- Datos de ejemplo: `--sample` genera series sintéticas en `data/sample/` para desarrollo sin red. La web usa `data/export/` si existe y si no `data/sample/export/`, mostrando una franja visible "Sample data".
- Fuentes: precios con `yfinance` (no oficial; solo uso no comercial). Cada fuente es un conector con interfaz `fetch -> validate`.

## Reglas que no se rompen
1. **El registro de pronósticos es solo-anexar.** `data/ledger/forecasts.jsonl`, una línea por pronóstico, con `prev_hash` y `content_hash` (SHA-256 encadenado). Nunca editar ni borrar líneas; una corrección es una línea nueva con `supersedes_id`. Un test verifica la cadena y falla si se altera una línea vieja. Los resultados van aparte en `data/ledger/outcomes.jsonl`.
2. **Sin fuga de información.** Cada dato lleva `observed_at` y `known_at`. Los backtests son walk-forward con purga y embargo igual al horizonte, y evalúan sobre muestras no solapadas. Tests que prueben que cambiar datos futuros no cambia un pronóstico pasado.
3. **Los números los producen modelos, no un LLM.** Ningún texto de IA entra al registro. Los textos de la vista Simple salen de plantillas sobre datos estructurados.
4. **Probabilidad de dirección ≠ probabilidad de tocar un precio.** Se guardan por separado. Los escenarios bull/base/bear suman 100%.
5. **Comparar siempre contra referencias simples** (caminata aleatoria, tasa base de subidas). Si el conjunto no las supera de forma convincente, la confianza se limita a "Baja" y el pronóstico queda "Experimental".
6. **Sin consejo personalizado.** Aviso legal visible en todas las pantallas; nada de tamaños de posición ni niveles de entrada.
7. **Simple primero.** No agregar dependencias, servicios ni abstracciones sin necesidad concreta.
8. **Honestidad en la interfaz:** "Neutral" y "confianza Baja" son resultados válidos y se muestran tal cual; nunca esconder la incertidumbre.

## Modelo (v1.0)
- Objetivo: retorno logarítmico a h días hábiles (1W=5, 3M=63). Dirección: bullish/neutral/bearish con banda muerta de 0.25σ.
- Modelos: caminata aleatoria (benchmark), tasa base (benchmark de probabilidad), deriva histórica, Ridge sobre features técnicas. Conjunto con pesos iguales de los tres primeros que producen media; σ = promedio de volatilidades (realizada 60d y EWMA).
- Salida: dirección, P(sube)/P(baja), retorno y precio esperado, cuantiles 5/10/25/50/75/90/95, rango 80%, escenarios bull/base/bear, confianza (Baja/Media/Alta), reglas de invalidación, hash de la instantánea de datos.
- Backtest por mercado y horizonte: acierto direccional, MAE, RMSE, Brier y su skill vs tasa base, calibración, cobertura del rango 80%.
- Estado inicial: el código del pipeline está parcialmente escrito (config, precios, indicadores). Revisarlo antes de seguir.

## Convenciones
- Python tipado, `ruff` + `pytest`; cada indicador con test contra valores de referencia calculados a mano.
- Web: componentes simples, sin librerías de estado; textos de la vista Simple de ~60 palabras máximo por bloque y sin jerga; colores de dirección siempre con texto e ícono además del color.
- Idioma de la interfaz: inglés (preparado para ES/PT). Comentarios, commits y README: español.
- Commits chicos y frecuentes. Antes de dar algo por terminado: `pytest` y `next build`.

## Comandos (completar al crear el proyecto)
- Pipeline local: `cd pipeline && uv run python -m pipeline.run [--sample]`
- Tests: `cd pipeline && uv run pytest`
- Web: `cd web && npm run dev` / `npm run build`
