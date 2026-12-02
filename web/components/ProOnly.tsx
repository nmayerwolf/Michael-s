"use client";
// Muestra a sus hijos solo en la vista Profesional (los hijos se renderizan en el servidor).
import type { ReactNode } from "react";
import { useView } from "./ViewProvider";

export function ProOnly({ children }: { children: ReactNode }) {
  const { mode } = useView();
  return mode === "pro" ? <>{children}</> : null;
}
