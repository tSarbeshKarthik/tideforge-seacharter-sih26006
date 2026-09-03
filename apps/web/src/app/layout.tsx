import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TideForge — Freight Intelligence Platform",
  description:
    "Smart India Hackathon 2026 · SIH26006 · Ministry of Steel. " +
    "Intelligent freight forecasting and vessel chartering decision support for Indian steel procurement.",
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
      <body className="antialiased">{children}</body>
    </html>
  );
}
