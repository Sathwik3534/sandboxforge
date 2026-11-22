"use client";

import { Group, Panel, Separator } from "react-resizable-panels";
import { cn } from "@/lib/utils";

export { Group as ResizableGroup, Panel as ResizablePanel };

export function ResizeHandle({ orientation = "horizontal" }: { orientation?: "horizontal" | "vertical" }) {
  const vertical = orientation === "vertical";
  return (
    <Separator
      className={cn(
        "group relative flex shrink-0 items-center justify-center outline-none",
        vertical ? "h-2 w-full cursor-row-resize" : "h-full w-2 cursor-col-resize",
      )}
    >
      <span
        className={cn(
          "rounded-full bg-border transition-[background-color,transform] duration-200 group-hover:bg-accent group-focus-visible:bg-accent group-data-[separator=active]:bg-accent",
          vertical ? "h-[3px] w-10 group-hover:scale-x-150" : "h-10 w-[3px] group-hover:scale-y-150",
        )}
      />
    </Separator>
  );
}
