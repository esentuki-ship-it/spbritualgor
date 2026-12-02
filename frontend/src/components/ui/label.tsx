import type { ComponentProps } from "react"

import { cn } from "../../lib/utils.ts"

function Label({ className, ...props }: ComponentProps<"label">) {
  return <label className={cn("text-sm text-muted", className)} {...props} />
}

export { Label }
