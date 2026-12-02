Lee `CLAUDE.md`, mira `docs/mockups/` (las 7 pantallas validadas; abrilas en el navegador) y `docs/PRD.md` si existe. Ya hay código parcial en `pipeline/` (config, precios, indicadores): revísalo y úsalo si te sirve.

Objetivo: dejar funcionando de punta a punta la v1.0 para los 9 mercados. Empieza con soja y cuando funcione replica a todos por configuración.

Antes de escribir código, propón en 10 líneas el plan y la estructura de carpetas, y espera mi OK. Luego, en este orden, con commits chicos y tests:

1. Esqueleto del monorepo (`/pipeline` con uv, ruff, pytest; `/web` con Next.js + TypeScript; `/data`; `/docs`) y el workflow de GitHub Actions (cron nocturno + manual) que corre el pipeline y commitea `/data`.
2. Conector de precios (yfinance) + validaciones + modo `--sample` con datos sintéticos para trabajar sin red. Parquet con `observed_at` y `known_at`.
3. Indicadores técnicos (SMA/EMA, RSI, MACD, ATR, volatilidades, estacionalidad) con tests de referencia.
4. Pronóstico base 1W y 3M con los modelos de CLAUDE.md, escenarios, confianza y reglas de invalidación.
5. Backtest walk-forward con purga y embargo, métricas y compuerta de habilidad.
6. Registro solo-anexar con hash encadenado + resultados al vencimiento + tests (incluido el de manipulación).
7. Export de JSON para la web (índice por grupo, detalle por mercado, track record), con textos de la vista Simple generados por plantillas.
8. Web que replique los mockups: Overview con 3 grupos, páginas de categoría, página de Commodity (Simple y Profesional con toggle que conserva el contexto) y Track record; franja "Sample data" cuando use datos de ejemplo.
9. README corto: cómo correr local, cómo funciona el workflow y cómo agregar un mercado.

Reglas: no agregues auth, base de datos ni servicios; no uses un LLM para generar números; ninguna dependencia sin razón. Si una fuente no responde, avisame en vez de inventar datos. Usa datos de ejemplo hasta que el workflow corra en GitHub.
