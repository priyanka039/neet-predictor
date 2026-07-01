import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
  {
    variants: {
      variant: {
        default: "border-transparent bg-brand-600 text-white",
        secondary: "border-brand-200 bg-brand-50 text-brand-900",
        outline: "border-brand-200 text-brand-700 bg-white",
        good: "border-transparent bg-tier-good-light text-tier-good",
        possible: "border-transparent bg-tier-possible-light text-tier-possible",
        unlikely: "border-transparent bg-tier-unlikely-light text-tier-unlikely",
        domicile: "border-brand-200 bg-brand-50 text-brand-700",
        warning: "border-amber-200 bg-amber-50 text-amber-900",
        muted: "border-transparent bg-muted text-muted-foreground",
        tag: "border-brand-200 bg-white text-brand-600 text-[10px] font-medium uppercase tracking-wide",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <div className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
