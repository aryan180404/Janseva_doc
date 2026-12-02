export const DEMO_VIDEO = "https://youtu.be/gVIQwsYvDH8?si=TmrvQJsHPE23uB2G";

/** A message saying why the demo video is here, and the link to it. */
export function DemoVideo() {
  return (
    <aside className="os-demo" aria-label="Demo video">
      <p>Our video got stuck on the submissions page, so it lives here.</p>
      <p>It was submitted 3 minutes after the deadline. Please consider it: the video was uploaded before 11:59, it just took time to upload. If required, please check the video&apos;s metadata for when it was shot; we can share it.</p>
      <a href={DEMO_VIDEO} target="_blank" rel="noopener noreferrer">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <path d="m12 2.800 2.800 6 6.500.8-4.800 4.500 1.300 6.500L12 17.400l-5.800 3.200 1.300-6.500-4.800-4.500 6.500-.8Z" fill="none" stroke="currentColor" strokeWidth="2.400" strokeLinejoin="round" />
        </svg>
        Watch on YouTube
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path d="M6 18 18 6M8 6h10v10" fill="none" stroke="currentColor" strokeWidth="2.800" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="sr-only">(opens in a new tab)</span>
      </a>
    </aside>
  );
}
