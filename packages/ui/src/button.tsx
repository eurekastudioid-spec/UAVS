import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";

import { cn } from "./cn";

export const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-lg font-semibold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-sky-400/70 focus-visible:ring-offset-2 focus-visible:ring-offset-studio-950 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary:
          "bg-gradient-to-r from-sky-500 to-blue-500 text-white shadow-[0_10px_28px_-12px_rgba(14,165,233,0.9)] hover:from-sky-400 hover:to-blue-400",
        accent:
          "bg-gradient-to-r from-orange-500 to-amber-400 text-studio-950 shadow-[0_10px_28px_-12px_rgba(249,115,22,0.9)] hover:from-orange-400 hover:to-amber-300",
        secondary: "bg-studio-700 text-studio-100 hover:bg-studio-600",
        outline: "border border-studio-600 bg-studio-900/60 text-studio-200 hover:border-sky-400/60 hover:text-white",
        danger:
          "bg-rose-500 text-white shadow-[0_10px_28px_-12px_rgba(244,63,94,0.9)] hover:bg-rose-400",
        ghost: "text-studio-300 hover:bg-studio-800 hover:text-white",
      },
      size: {
        sm: "h-8 px-3 text-xs",
        md: "h-10 px-4 text-sm",
        lg: "h-12 px-6 text-sm",
        icon: "h-10 w-10",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export function Button({ className, variant, size, type = "button", ...props }: ButtonProps) {
  return <button type={type} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
