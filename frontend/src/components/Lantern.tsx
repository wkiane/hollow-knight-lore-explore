/** Lanterna de vaga-lume pendurada: desenho próprio, sem arte do jogo. */
export default function Lantern() {
  return (
    <svg viewBox="0 60 120 138" className="h-28 w-auto shrink-0 sm:h-36" aria-hidden="true">
      <defs>
        <radialGradient id="lantern-glow">
          <stop offset="0" stopColor="#d9f6ff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#d9f6ff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle className="glow" cx="60" cy="138" r="60" fill="url(#lantern-glow)" />
      <g fill="none" stroke="#8ea6c6" strokeWidth="1.5">
        <path d="M60 60V84" />
        <circle cx="60" cy="89" r="5" />
        <path d="M36 112Q60 82 84 112M36 112V162Q60 186 84 162V112M36 112H84M36 162H84M60 112V99M60 174v14" />
        <path d="M48 112V170M72 112V170" opacity="0.4" />
      </g>
      <g className="glow" fill="#eefbff">
        <ellipse cx="60" cy="138" rx="4" ry="7" />
        <path d="M57 135Q43 124 46 137Q50 141 57 138ZM63 135Q77 124 74 137Q70 141 63 138Z" opacity="0.6" />
      </g>
    </svg>
  );
}
