import type { ReactNode } from "react";
import { Header } from "@/components/Header";
import { ViewProvider } from "@/components/ViewProvider";
import { DISCLAIMER } from "@/lib/content";
import { getMeta } from "@/lib/data";
import "./globals.css";

export const metadata = {
  title: "Commodity Intelligence",
  description: "Experimental outlooks for agriculture, energy and metals markets.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const meta = getMeta();
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Newsreader:wght@500;600&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>
        <ViewProvider>
          <Header />
          {meta.sample && (
            <div className="sample-banner" role="status">
              Sample data · synthetic prices for development, not real markets
            </div>
          )}
          <main className="wrap">{children}</main>
          <footer className="footer">
            <div className="wrap">{DISCLAIMER}</div>
          </footer>
        </ViewProvider>
      </body>
    </html>
  );
}
