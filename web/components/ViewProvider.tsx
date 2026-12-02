"use client";
// Estado Simple/Profesional en el cliente. Vive en el layout, asi que se conserva al navegar
// (y en localStorage para que sobreviva a un refresco). Sin librerias de estado.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type ViewMode = "simple" | "pro";
const Ctx = createContext<{ mode: ViewMode; setMode: (m: ViewMode) => void }>({
  mode: "simple",
  setMode: () => {},
});

export function ViewProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<ViewMode>("simple");

  useEffect(() => {
    try {
      if (localStorage.getItem("view") === "pro") setModeState("pro");
    } catch {
      /* localStorage no disponible: se queda en Simple */
    }
  }, []);

  const setMode = (m: ViewMode) => {
    setModeState(m);
    try {
      localStorage.setItem("view", m);
    } catch {
      /* ignorar */
    }
  };

  return <Ctx.Provider value={{ mode, setMode }}>{children}</Ctx.Provider>;
}

export const useView = () => useContext(Ctx);
