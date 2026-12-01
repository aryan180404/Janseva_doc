export const DEMO_VIDEO = "https://youtu.be/CSPju5EBytw";

/** A small television that has wandered onto the desktop, with a note about why it is here. */
export function DemoVideo() {
  return (
    <a className="os-demo" href={DEMO_VIDEO} target="_blank" rel="noopener noreferrer">
      <svg className="os-demo-tv" viewBox="0 0 72 72" width="72" height="72" aria-hidden="true">
        <g className="os-demo-aerials" fill="none" stroke="#1d1d1f" strokeWidth="3" strokeLinecap="round">
          <path d="M34 20 24 6" />
          <path d="M38 20 50 8" />
          <circle cx="23" cy="5" r="3" fill="#1d1d1f" stroke="none" />
          <circle cx="51" cy="7" r="3" fill="#1d1d1f" stroke="none" />
        </g>
        <path d="M22 60 18 68M50 60l4 8" stroke="#1d1d1f" strokeWidth="4" strokeLinecap="round" />
        <rect x="5" y="19" width="62" height="43" rx="13" fill="#d90f0f" />
        <path className="os-demo-play" d="M30 31.500v18a1.500 1.500 0 0 0 2.300 1.300l14-9a1.500 1.500 0 0 0 0-2.600l-14-9a1.500 1.500 0 0 0-2.300 1.300Z" fill="#fff" />
      </svg>
      <span className="os-demo-text">
        <b>Psst, watch the demo!</b>
        <span>Our video got stuck on the submissions page, so it lives here.</span>
        <span className="sr-only">Opens YouTube in a new tab</span>
      </span>
    </a>
  );
}
