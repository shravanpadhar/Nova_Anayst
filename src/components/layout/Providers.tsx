"use client";
import { ThemeProvider } from "next-themes";
import { useEffect } from "react";
import { Toaster } from "../ui/Toaster";

export function Providers({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    if (localStorage.getItem("nova.reduceMotion") === "1") document.documentElement.classList.add("reduce-motion");
  }, []);
  return (
    <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false} disableTransitionOnChange>
      <Toaster>{children}</Toaster>
    </ThemeProvider>
  );
}
