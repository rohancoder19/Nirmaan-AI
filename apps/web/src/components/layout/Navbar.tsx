"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Cpu, FolderKanban, LogOut, Settings, Sparkles } from "lucide-react";
import { useAuth } from "@/stores/useAuthStore";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();

  const links = [
    { href: "/", label: "Studio", icon: Sparkles },
    { href: "/dashboard", label: "Projects", icon: FolderKanban },
    { href: "/settings", label: "Settings", icon: Settings },
  ];

  return (
    <header className="sticky top-0 z-40 h-14 border-b border-zinc-800/80 bg-[#09090b]/85 backdrop-blur-xl">
      <div className="mx-auto flex h-full max-w-7xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2.5 group">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-500 shadow-lg shadow-indigo-950/60">
              <Cpu className="h-4 w-4 text-white" />
            </div>
            <div className="flex flex-col leading-none">
              <span className="text-sm font-semibold tracking-tight text-white">
                Nirmaan AI <span className="text-[11px] font-normal text-indigo-300/90">निर्माण</span>
              </span>
              <span className="text-[10px] text-zinc-500 font-medium">Socho. Likho. Nirmaan Karo.</span>
            </div>
          </Link>

          <nav className="hidden sm:flex items-center gap-1">
            {links.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(item.href));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    active ? "bg-zinc-800/90 text-white" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          {user ? (
            <>
              <div className="hidden md:flex items-center gap-2 rounded-full border border-zinc-800 bg-zinc-900/70 px-3 py-1">
                <div className="h-2 w-2 rounded-full bg-emerald-400" />
                <span className="text-xs text-zinc-300">{user.username}</span>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  logout();
                  router.push("/auth");
                }}
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign out</span>
              </Button>
            </>
          ) : (
            <Link href="/auth">
              <Button size="sm">Sign in</Button>
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
