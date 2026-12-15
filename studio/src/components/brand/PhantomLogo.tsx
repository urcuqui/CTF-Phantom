interface PhantomLogoProps {
  size?: number;
  className?: string;
  /** Decorative by default; pass a title to expose it to assistive technology. */
  title?: string;
}

/**
 * The Phantom mark: a geometric ghost (hidden influence) with a dotted observation trace
 * (recorded evidence). Colours follow the active theme tokens.
 */
export function PhantomLogo({ size = 28, className, title }: PhantomLogoProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      width={size}
      height={size}
      className={className}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
    >
      {title ? <title>{title}</title> : null}
      <path
        d="M8 25V14.5a8 8 0 0 1 16 0V25l-2.67-2.2L18.67 25 16 22.8 13.33 25l-2.66-2.2Z"
        fill="var(--phantom)"
      />
      <rect x="12" y="12.5" width="2.4" height="4.2" rx="1.2" fill="var(--logo-eye)" />
      <rect x="17.6" y="12.5" width="2.4" height="4.2" rx="1.2" fill="var(--logo-eye)" />
      <circle cx="26.5" cy="8" r="1.6" fill="var(--observation)" />
      <circle cx="22.5" cy="5.5" r="1.1" fill="var(--observation)" opacity="0.75" />
      <circle cx="18.6" cy="4.4" r="0.75" fill="var(--observation)" opacity="0.5" />
    </svg>
  );
}
