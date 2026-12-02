import type { ComponentProps } from "react"

import { cn } from "../../lib/utils.ts"

function Card({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("rounded-xl border border-line bg-card", className)} {...props} />
}

function CardHeader({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("border-b border-line px-4 py-3", className)} {...props} />
}

function CardTitle({ className, ...props }: ComponentProps<"h2">) {
  return <h2 className={cn("font-serif text-xl", className)} {...props} />
}

function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("px-4 py-4", className)} {...props} />
}

export { Card, CardContent, CardHeader, CardTitle }
