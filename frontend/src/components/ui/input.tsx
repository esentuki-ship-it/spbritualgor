import type { ComponentProps } from "react"

import { cn } from "../../lib/utils.ts"

function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "flex h-10 w-full rounded-lg border border-line bg-white px-3 text-base text-ink outline-none placeholder:text-muted/70 focus-visible:border-pine focus-visible:ring-2 focus-visible:ring-pine/20 disabled:opacity-50",
        className,
      )}
      {...props}
    />
  )
}

export { Input }
