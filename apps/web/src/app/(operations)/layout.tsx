import { OperatorProvider } from "@/components/operator-provider";
import { ProductView } from "@/components/operator-views";
import { AppShell } from "@/components/app-shell";
import { DemoProvider } from "@/components/demo-provider";

export default function OperationsLayout({ children }: { children: React.ReactNode }) {
  return <OperatorProvider><DemoProvider><AppShell><ProductView>{children}</ProductView></AppShell></DemoProvider></OperatorProvider>;
}
