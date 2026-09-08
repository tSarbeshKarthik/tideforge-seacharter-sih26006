import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TideForge — Freight Forecasting & Charter Optimization",
  description:
    "Smart India Hackathon 2026 · SIH26006 · Ministry of Steel. " +
    "Freight forecasting first. Charter optimization second. Governed maritime intelligence for overseas bulk cargo movement to India's East Coast.",
  keywords: [
    "freight forecasting",
    "vessel chartering",
    "bulk cargo",
    "coking coal",
    "Smart India Hackathon",
    "Ministry of Steel",
  ],
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        {children}
      </body>
    </html>
  );
}
