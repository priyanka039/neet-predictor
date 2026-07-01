import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatNumber(n: number): string {
  return n.toLocaleString("en-IN");
}

export function formatPercent(n: number, digits = 2): string {
  return `${n.toFixed(digits)}%`;
}
