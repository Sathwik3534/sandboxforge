"use client";

import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { cn } from "@/lib/utils";

type Orientation = "horizontal" | "vertical";

export function ResizableGroup({
  orientation = "horizontal",
  className,
  children,
}: {
  orientation?: Orientation;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <PanelGroup direction={orientation} className={className}>
      {children}
    </PanelGroup>
  );
}

export function ResizablePanel({
  defaultSize,
  minSize,
  className,
  children,
}: {
  /** percentages, e.g. "42" */
  defaultSize?: string;
  minSize?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Panel
      defaultSize={defaultSize ? Number(defaultSize) : undefined}
      minSize={minSize ? Number(minSize) : undefined}
      className={className}
    >
      {children}
    </Panel>
  );
}

export function ResizeHandle({ orientation = "horizontal" }: { orientation?: Orientation }) {
  const vertical = orientation === "vertical";
  return (
    <PanelResizeHandle
      className={cn(
        "group relative flex shrink-0 items-center justify-center outline-none",
        vertical ? "h-2 w-full" : "h-full w-2",
      )}
    >
      <span
        className={cn(
          "rounded-full bg-border transition-[background-color,transform] duration-200 group-hover:bg-accent group-focus-visible:bg-accent group-data-[resize-handle-state=drag]:bg-accent",
          vertical ? "h-[3px] w-10 group-hover:scale-x-150" : "h-10 w-[3px] group-hover:scale-y-150",
        )}
      />
    </PanelResizeHandle>
  );
}
