import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/stores/useAuthStore";

export const metadata: Metadata = {
  title: "Nirmaan AI (निर्माण AI) — Socho. Likho. Nirmaan Karo.",
  description:
    "Autonomous AI software engineering platform with a 14-agent dynamic LangGraph orchestrator, Monaco IDE, MCP tools, Docker/E2B/Daytona sandboxes, Playwright self-healing, and live preview.",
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
