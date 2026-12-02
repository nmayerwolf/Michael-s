import type { ReactNode } from "react";
import { Header } from "@/components/Header";
import { StaleBanner } from "@/components/StaleBanner";
import { ViewProvider } from "@/components/ViewProvider";
import { DISCLAIMER } from "@/lib/content";
import { dateLong, dateTimeUtc } from "@/lib/format";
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
          <div className="data-status" role="status">
            <div className="wrap">
              <span>Prices as of the close of <b>{dateLong(meta.as_of)}</b></span>
              {meta.generated_at && <span>Last updated <b>{dateTimeUtc(meta.generated_at)}</b></span>}
              <span className="muted">Updated each business day, around 09:00 UTC</span>
            </div>
          </div>
          <StaleBanner generatedAt={meta.generated_at} />
          <main className="wrap">{children}</main>
          <footer className="footer">
            <div className="wrap">{DISCLAIMER}</div>
          </footer>
        </ViewProvider>
      </body>
    </html>
  );
}
