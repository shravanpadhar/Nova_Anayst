import { forwardRef, type ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
const styles: Record<Variant, string> = {
  primary: "bg-primary text-primary-fg hover:opacity-90",
  secondary: "bg-surface-2 text-text border border-border hover:border-primary",
  ghost: "text-text hover:bg-surface-2",
  danger: "bg-danger text-white hover:opacity-90",
};

export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }>(
  function Button({ variant = "primary", size = "md", className = "", ...props }, ref) {
    const sz = size === "sm" ? "h-9 px-3 text-sm" : "h-11 px-4 text-sm";
    return (
      <button
        ref={ref}
        className={`inline-flex min-w-11 items-center justify-center gap-2 rounded-[10px] font-medium transition-[opacity,border-color,background] duration-150 disabled:cursor-not-allowed disabled:opacity-50 ${sz} ${styles[variant]} ${className}`}
        {...props}
      />
    );
  },
);
