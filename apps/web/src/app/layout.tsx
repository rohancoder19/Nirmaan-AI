import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/stores/useAuthStore";

export const metadata: Metadata = {
  title: "Nirmaan AI — Autonomous AI Software Development Platform",
  description:
    "Build full-stack websites, web apps, and software autonomously with an 8-agent LangGraph AI team, Monaco IDE, MCP tools, sandbox execution, Playwright testing, and live preview.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#09090b] text-zinc-100 antialiased selection:bg-indigo-500/30">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
