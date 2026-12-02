"""Saltos por cambio de contrato (roll) en las series continuas de futuros (`=F`).

Al vencer un contrato, Yahoo pasa al siguiente y el precio "salta" por el diferencial entre ambos
(contango/backwardation), no por un movimiento del mercado. Con datos reales se comprobo que en granos
y gas natural esos saltos caen en el primer dia habil posterior al vencimiento (ver README):
- Granos (CBOT): vencen el dia habil anterior al 15 del mes de entrega.
- Gas natural (NYMEX): vence 3 dias habiles antes del dia 1 del mes de entrega.
En el resto (petroleo, metales) el diferencial es chico frente al ruido diario y no se corrige.

Correccion: en cada dia de roll el retorno se fija en 0 (ajuste hacia atras de los precios anteriores).
Por construccion el ULTIMO precio no cambia y los retornos logaritmicos de otros dias tampoco, asi que
las features (cocientes) y el backtest siguen siendo causales: la regla solo usa el calendario.
Se pierde el movimiento real de ese dia (tipico <1%) a cambio de quitar saltos de hasta -60%.
"""
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

BDAY = CustomBusinessDay(calendar=USFederalHolidayCalendar())
PRICE_COLS = ["open", "high", "low", "close"]


def _expiry(rule: str, year: int, month: int) -> pd.Timestamp:
    if rule.startswith("cbot"):
        return pd.Timestamp(year, month, 15) - BDAY
    if rule == "ng":
        return pd.Timestamp(year, month, 1) - 3 * BDAY
    raise ValueError(f"regla de roll desconocida: {rule}")


def roll_days(rule: str, dates: pd.Series) -> list[pd.Timestamp]:
    """Primer dia con dato posterior a cada vencimiento (dentro del rango de `dates`)."""
    idx = pd.DatetimeIndex(pd.to_datetime(dates))
    months = [int(m) for m in rule.split(":")[1].split(",")] if ":" in rule else list(range(1, 13))
    out = []
    for year in range(idx.min().year, idx.max().year + 1):
        for m in months:
            nxt = idx[idx > _expiry(rule, year, m)]
            if len(nxt):
                out.append(nxt[0])
    return sorted(set(out))


def neutralize(df: pd.DataFrame, rule: str | None) -> tuple[pd.DataFrame, list[str]]:
    """Devuelve (df ajustado, avisos). Sin regla, devuelve el df tal cual."""
    if not rule:
        return df, []
    df = df.reset_index(drop=True).copy()
    df["close_raw"] = df["close"]  # cierre cotizado, para mostrar la variacion del dia
    days = [d for d in roll_days(rule, df["date"]) if d > df["date"].iloc[0]]
    pos = df.index[df["date"].isin(days)].tolist()
    factor = pd.Series(1.0, index=df.index)
    for t in pos:
        # precios anteriores a t se multiplican por close[t]/close[t-1]: el retorno de t queda en 0
        factor.iloc[:t] *= df["close"].iloc[t] / df["close"].iloc[t - 1]
    for c in PRICE_COLS:
        df[c] = df[c] * factor
    return df, [f"{len(pos)} dias de cambio de contrato neutralizados ({rule})"]
