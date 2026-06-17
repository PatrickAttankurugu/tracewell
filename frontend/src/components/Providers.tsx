"use client";

import { ThemeProvider } from "next-themes";
import { Toaster } from "sonner";
import Copilot from "@/components/Copilot";

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false}>
      {children}
      <Copilot />
      <Toaster richColors position="top-right" />
    </ThemeProvider>
  );
}
