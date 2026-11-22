/**
 * Motion tokens for Framer Motion. Mirrors the CSS custom properties in
 * styles/tokens.css so CSS and JS animations feel identical.
 */
import type { Transition, Variants } from "framer-motion";

export const duration = {
  instant: 0.08,
  fast: 0.14,
  base: 0.22,
  slow: 0.38,
  slower: 0.64,
} as const;

export const ease = {
  out: [0.16, 1, 0.3, 1] as const,
  inOut: [0.65, 0, 0.35, 1] as const,
};

export const spring = {
  snappy: { type: "spring", stiffness: 520, damping: 34, mass: 0.7 } satisfies Transition,
  soft: { type: "spring", stiffness: 260, damping: 28 } satisfies Transition,
  bouncy: { type: "spring", stiffness: 420, damping: 18 } satisfies Transition,
  magnetic: { type: "spring", stiffness: 300, damping: 18, mass: 0.4 } satisfies Transition,
};

export const fadeUp: Variants = {
  hidden: { opacity: 0, y: 14, filter: "blur(4px)" },
  show: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: duration.slow, ease: ease.out } },
};

export const fadeIn: Variants = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { duration: duration.base, ease: ease.out } },
};

export const stagger = (step = 0.045, delay = 0): Variants => ({
  hidden: {},
  show: { transition: { staggerChildren: step, delayChildren: delay } },
});

export const pop: Variants = {
  hidden: { opacity: 0, scale: 0.6 },
  show: { opacity: 1, scale: 1, transition: spring.bouncy },
};

export const shake = {
  x: [0, -7, 6, -4, 3, 0],
  transition: { duration: 0.42, ease: ease.out },
};
