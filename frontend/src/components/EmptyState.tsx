import type { ReactNode } from "react";

/** A refined, consistent "nothing here yet" state in the editorial house style:
 *  a wax-seal-style icon plate, a brass eyebrow, a Fraunces headline, a quiet line
 *  of guidance, and an optional call to action. Used everywhere a list is empty so
 *  a screen with little to show still feels composed and invites the next step. */
export function EmptyState({
  icon,
  eyebrow,
  title,
  description,
  action,
  tall = false,
  className = "",
}: {
  icon: ReactNode;
  eyebrow?: string;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  /** Fill and vertically center within the available space (full-page empties). */
  tall?: boolean;
  className?: string;
}) {
  return (
    <div
      className={`flex w-full flex-col items-center justify-center text-center ${
        tall ? "min-h-[60vh] flex-1" : "py-14"
      } ${className}`}
    >
      <div className="animate-slide-up flex max-w-sm flex-col items-center">
        <Seal>{icon}</Seal>
        {eyebrow && <div className="eyebrow mt-6 text-brass-500">{eyebrow}</div>}
        <h2 className="mt-2 font-serif text-2xl leading-tight text-ink-900">{title}</h2>
        {description && (
          <p className="mt-2 text-sm leading-relaxed text-ink-700/55">{description}</p>
        )}
        {action && <div className="mt-6">{action}</div>}
      </div>
    </div>
  );
}

/** The decorative icon plate — a gradient "seal" with a soft drop shadow inside a
 *  slightly-rotated dashed brass ring, for an engraved, stamped feel. */
function Seal({ children }: { children: ReactNode }) {
  return (
    <div className="relative grid h-16 w-16 place-items-center">
      <span
        aria-hidden
        className="absolute -inset-3 rounded-[1.5rem] border border-dashed border-brass-400/35 [transform:rotate(6deg)]"
      />
      <span
        aria-hidden
        className="absolute inset-0 rounded-2xl bg-gradient-to-br from-white to-paper-200 ring-1 ring-ink-900/10 shadow-[0_1px_2px_rgba(33,31,26,0.05),0_14px_28px_-18px_rgba(33,31,26,0.3)]"
      />
      <span className="relative text-accent-700">{children}</span>
    </div>
  );
}

/** Shared line-icon wrapper — pass one of ``EmptyIcons`` as children. */
export function LineIcon({
  children,
  className = "h-7 w-7",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.3}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

/** A small, cohesive set of thin line glyphs for the empty states. */
export const EmptyIcons = {
  project: (
    <>
      <path d="M3 8.5h18V19a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
      <path d="M8.5 8.5V6.5a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v2" />
      <path d="M3 12.5h18" />
    </>
  ),
  document: (
    <>
      <path d="M7 3.5h7l4 4V19a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z" />
      <path d="M14 3.5v4h4" />
      <path d="M9 12.5h6M9 15.5h4" />
    </>
  ),
  request: (
    <>
      <path d="M9 4.5V3.8a1.2 1.2 0 0 1 1.2-1.2h3.6A1.2 1.2 0 0 1 15 3.8v.7" />
      <path d="M7.5 4.5H6a1 1 0 0 0-1 1V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V5.5a1 1 0 0 0-1-1h-1.5" />
      <path d="M8.5 11.3l1.7 1.7 3.3-3.5" />
      <path d="M8.5 16.5h6" />
    </>
  ),
  timeline: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  parties: (
    <>
      <circle cx="9" cy="9" r="3.2" />
      <path d="M3.5 19v-.8A4.2 4.2 0 0 1 7.7 14h2.6a4.2 4.2 0 0 1 4.2 4.2v.8" />
      <path d="M16 5.2a3.2 3.2 0 0 1 0 6.1M17.6 19v-.8a4.2 4.2 0 0 0-2.4-3.8" />
    </>
  ),
  chat: (
    <>
      <path d="M20.5 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.9A8 8 0 1 1 20.5 12z" />
      <path d="M8.5 11.5h7M8.5 14.5h4" />
    </>
  ),
  inbox: (
    <>
      <path d="M3.5 13l2.6-7.2A1 1 0 0 1 7 5h10a1 1 0 0 1 .94.66L20.5 13" />
      <path d="M3.5 13v5.5a1 1 0 0 0 1 1h15a1 1 0 0 0 1-1V13" />
      <path d="M3.5 13h5l1.5 2.2h4L15.5 13h5" />
    </>
  ),
};
