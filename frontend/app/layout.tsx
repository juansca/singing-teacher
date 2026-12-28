import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { NotationProvider } from "@/components/NotationProvider";
import TopBar from "@/components/TopBar";

import "./globals.css";

export const metadata: Metadata = {
  title: "AI Vocal Coach",
  description: "Practicá canto con una canción, grabate y recibí una devolución concreta para el próximo intento.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f2ec" },
    { media: "(prefers-color-scheme: dark)", color: "#111216" },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es-AR">
      <body>
        <NotationProvider>
          <TopBar />
          {children}
        </NotationProvider>
      </body>
    </html>
  );
}
