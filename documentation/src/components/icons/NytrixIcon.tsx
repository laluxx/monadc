import type { NytrixName } from '../../systems/navigation/destinations';

export interface NytrixIconProps {
  name: NytrixName;
  className?: string;
}

// Uses the repository's Nytrix SVGs through CSS masks so icons inherit the
// current theme's foreground color without introducing third-party glyphs.
export function NytrixIcon({ name, className = '' }: NytrixIconProps) {
  return <span aria-hidden="true" className={`nytrix nytrix--${name} ${className}`.trim()} />;
}
