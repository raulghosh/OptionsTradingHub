import { useLayoutEffect, useRef, useState, type RefObject } from "react";

/** The element's content width, kept current with a ResizeObserver. 0 until measured (and in
 *  test environments without ResizeObserver), so callers supply their own fallback. Charts
 *  re-lay-out from this width instead of scaling a viewBox, so text stays its real size. */
export function useMeasure<T extends Element>(): [RefObject<T | null>, { width: number }] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.round(entry.contentRect.width));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return [ref, { width }];
}
