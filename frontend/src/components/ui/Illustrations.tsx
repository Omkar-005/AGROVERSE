/** Low-opacity motifs for the hero and empty states only. Pure SVG, a few hundred bytes. */
export function WheatSprig({ className = '', opacity = 1 }: { className?: string; opacity?: number }) {
  return (
    <svg viewBox="0 0 120 160" className={className} aria-hidden="true" fill="none" style={{ opacity }}>
      <path d="M60 158V40" stroke="var(--soil)" strokeWidth="3" strokeLinecap="round" />
      {[0, 1, 2, 3, 4].map((i) => (
        <g key={i}>
          <ellipse cx="46" cy={52 + i * 18} rx="8" ry="14" transform={`rotate(-30 46 ${52 + i * 18})`} fill="var(--wheat)" />
          <ellipse cx="74" cy={52 + i * 18} rx="8" ry="14" transform={`rotate(30 74 ${52 + i * 18})`} fill="var(--wheat)" />
        </g>
      ))}
      <ellipse cx="60" cy="30" rx="8" ry="16" fill="var(--wheat)" />
      <path d="M60 140c-14-4-24-12-30-26 14 2 26 10 30 26Z" fill="var(--leaf)" />
    </svg>
  )
}

export function Furrows({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 60" preserveAspectRatio="none" className={className} aria-hidden="true" fill="none" style={{ opacity: 0.18 }}>
      {[0, 1, 2, 3].map((i) => (
        <path key={i} d={`M0 ${12 + i * 14}Q100 ${i * 14} 200 ${12 + i * 14}T400 ${12 + i * 14}`} stroke="var(--soil)" strokeWidth="2" strokeLinecap="round" />
      ))}
    </svg>
  )
}

export function HeroBackdrop() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <WheatSprig className="absolute -right-4 -top-2 h-40 w-32 rotate-6" opacity={0.22} />
      <WheatSprig className="absolute right-20 top-6 hidden h-32 w-24 -rotate-6 sm:block" opacity={0.14} />
      <Furrows className="absolute inset-x-0 bottom-0 h-12 w-full" />
    </div>
  )
}
