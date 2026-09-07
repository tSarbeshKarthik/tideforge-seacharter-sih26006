import { AppShell } from "@/components/app-shell";
import { DemoProvider } from "@/components/demo-provider";

export default function OperationsLayout({ children }: { children: React.ReactNode }) {
  return <DemoProvider><AppShell>{children}</AppShell></DemoProvider>;
}
