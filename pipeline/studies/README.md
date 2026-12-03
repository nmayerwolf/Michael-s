# Estudios de factores

Mediciones usadas para decidir qué entra a la tendencia (hasta ahora, nada fuera de las reglas técnicas).
Se re-corren cada trimestre. No son parte del pipeline nocturno.

Requisito: precios locales en `data/prices/` (`uv run python -m pipeline.run`; ojo que eso también anexa a los registros,
así que conviene correrlo y descartar los cambios de `data/` con `git checkout data`).

Orden, desde `pipeline/`:

```bash
uv run python -W ignore studies/fetch_climate.py       # COT, ENSO, sequía de EE.UU.
uv run python -W ignore studies/fetch_macro_rain.py    # dólar, tasa real, China (FRED), lluvia
uv run python -W ignore studies/conv_tech.py           # convergencia técnica 3M/6M/12M
uv run python -W ignore studies/conv_check.py          # estabilidad por período y mercado
uv run python -W ignore studies/conv_all.py            # + COT, ENSO, sequía
uv run python -W ignore studies/conv_macro.py          # + dólar, tasas, China, lluvia
uv run python -W ignore studies/rain_fixed.py          # lluvia con fecha fija por año
uv run python -W ignore studies/degree_days.py         # frío y calor en EE.UU. contra gas natural
```

Reglas al re-medir: las reglas de cada factor se fijan antes de mirar resultados; muestras sin solape; la vara
considera cuántas comparaciones se hicieron (Bonferroni); casos simultáneos de varios mercados no son independientes.

Resultados del 2026-12-02/03: ningún fundamental, climático ni macro superó la corrección por comparaciones múltiples.
La convergencia técnica juntando mercados mostraba 63%/70%/69% de subas (3M/6M/12M, base 53–55%), pero con el error
agrupado por período solo 6M quedaba en el límite (z≈2). Por mercado, ninguna tendencia mostró ventaja.

Frío y calor en EE.UU. contra gas natural (2026-12-03, 2001 en adelante): no anticipa el precio. Aciertos 46% a 1 semana
(z=-1,8; si algo, al revés), 50% a 1 mes y 52% a 3 meses, contra 50% esperado.
