"use client";
// Avisa si los datos tienen mas de 4 dias (el cron falló o fue desactivado). Se calcula en el navegador, asi que
// funciona aunque el sitio no se vuelva a generar. Sin hora de corrida (export viejo) no muestra nada.
import { useEffect, useState } from "react";
import { dateTimeUtc } from "@/lib/format";

export const STALE_HOURS = 96; // un fin de semana largo (mar 09:00 -> sab 09:00 = 72 h) no debe disparar el aviso

export function isStale(generatedAt: string | undefined, now: number): boolean {
  if (!generatedAt) return false;
  const t = Date.parse(generatedAt);
  return Number.isFinite(t) && now - t > STALE_HOURS * 3600 * 1000;
}

export function StaleBanner({ generatedAt }: { generatedAt?: string }) {
  const [stale, setStale] = useState(false);
  useEffect(() => setStale(isStale(generatedAt, Date.now())), [generatedAt]);
  if (!stale || !generatedAt) return null;
  return (
    <div className="stale-banner" role="alert">
      Data may be out of date: the last update was {dateTimeUtc(generatedAt)}. Forecasts below were not refreshed since then.
    </div>
  );
}
