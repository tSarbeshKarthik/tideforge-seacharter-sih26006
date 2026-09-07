import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/landing-page";

export const metadata: Metadata = {
  title: "TideForge — See the freight market before you charter",
  description: "Panamax freight intelligence, uncertainty simulation and vessel-chartering decision support for India's bulk-import supply chain.",
};

export default function Home() {
  return <LandingPage />;
}
