import * as React from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("rounded-xl border border-zinc-800/90 bg-[#0e0e12] text-zinc-100", className)}
      {...props}
    />
  );
}
