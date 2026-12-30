export const PORTFOLIO = "https://aryanagarwalsportfolio.vercel.app";

/** A link to the portfolio: a sticker with its maker peeking over the top edge and waving. Own artwork. */
export function MeetTheMaker() {
  return (
    <a className="os-maker" href={PORTFOLIO} target="_blank" rel="noopener noreferrer">
      <span className="os-maker-text">
        <b>Meet the maker</b> <span>Aryan’s portfolio</span>
      </span>
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
        <path d="M6 18 18 6M8 6h10v10" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className="sr-only">(opens in a new tab)</span>
      {/* The sticker's top edge is at y = 38. Everything but the fingers stays behind it. */}
      <svg className="os-maker-peek" viewBox="0 0 96 48" width="96" height="48" aria-hidden="true">
        <clipPath id="os-maker-edge">
          <path d="M0-20h96v58H0z" />
        </clipPath>
        <g clipPath="url(#os-maker-edge)" stroke="#101010" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <g className="os-maker-hand" fill="#d99a6c">
            <path d="M12 46V27l-5-5c-2-2 .6-4.8 2.8-3l2.7 2.3-1.7-8c-.5-2.7 3.2-3.5 3.9-.8l1.3 5.2.3-7c.1-2.7 4-2.7 4.1 0l.2 7 1.7-5.4c.8-2.6 4.5-1.5 3.9 1.1l-2.7 11.6c-.4 1.7-1.3 2.9-2.5 3.8v17z" />
          </g>
          <g className="os-maker-head">
            <circle cx="56" cy="35" r="19" fill="#d99a6c" />
            <path d="M36.5 32c-1.5-12 7-19.5 16-19.5-1-2.5.5-5 3-6-.5 2.5.5 4 2.5 5 9 0 18.5 7 17.5 20.5-3-1.5-5-4.5-5.5-8-8 2-19 1.5-26-2.5-1.5 5-4 8.5-7.5 10.5Z" fill="#101010" />
            <circle cx="49.5" cy="32" r="1.6" fill="#101010" />
            <circle cx="62.5" cy="32" r="1.6" fill="#101010" />
            <path d="M52 38.5c2 2.5 6 2.5 8 0" fill="none" />
          </g>
        </g>
        <path d="M79 40v-3a2.5 2.5 0 0 1 5 0v3a2.5 2.5 0 0 1-5 0Zm5 0v-3a2.5 2.5 0 0 1 5 0v3a2.5 2.5 0 0 1-5 0Z" fill="#d99a6c" stroke="#101010" strokeWidth="2" />
      </svg>
    </a>
  );
}
