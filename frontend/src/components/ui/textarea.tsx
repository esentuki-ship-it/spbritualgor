import type { ComponentProps } from "react"

import { cn } from "../../lib/utils.ts"

function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      className={cn(
        "min-h-24 w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-ink outline-none placeholder:text-muted/70 focus-visible:border-pine focus-visible:ring-2 focus-visible:ring-pine/20 disabled:opacity-50",
        className,
      )}
      {...props}
    />
  )
}

export { Textarea }
