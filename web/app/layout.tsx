import type { Metadata, Viewport } from "next";
import { Inter, Noto_Sans_Devanagari } from "next/font/google";
import type { ReactNode } from "react";
import { HealthProvider } from "@/components/HealthProvider";
import { SiteHeader } from "@/components/SiteHeader";
import "./globals.css";
import "./os.css";

// The system face where there is one; these stand in for it elsewhere.
const latin = Inter({ subsets: ["latin", "latin-ext"], variable: "--font-latin", display: "swap" });
const devanagari = Noto_Sans_Devanagari({ subsets: ["devanagari"], variable: "--font-devanagari", display: "swap" });

export const metadata: Metadata = {
  title: "JanSeva AI",
  description: "Call JanSeva and have your certificate form filled in while you talk.",
};

// The answer box stays above a phone keyboard.
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", interactiveWidget: "resizes-content" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${latin.variable} ${devanagari.variable}`}>
      <body>
        <HealthProvider>
          <SiteHeader />
          <main id="main" tabIndex={-1}>
            {children}
          </main>
        </HealthProvider>
      </body>
    </html>
  );
}