import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/landing-page";

export const metadata: Metadata = {
  title: "TideForge — Charter with foresight, not guesswork",
  description: "Evaluate charter timing and exposure with freight signals, scenario simulation and governed decision support for bulk-import planning.",
};

export default function Home() {
  return <LandingPage />;
}
