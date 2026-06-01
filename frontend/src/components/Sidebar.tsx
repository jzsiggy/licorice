import type { ReactNode } from "react";

/** A full-height nav column (border + white). Used for the projects, options, and
 *  conversation rails across both the attorney app and the guest portal. */
export function Sidebar({
  children,
  width = "w-60",
  className = "",
}: {
  children: ReactNode;
  width?: string;
  className?: string;
}) {
  return (
    <aside className={`flex ${width} shrink-0 flex-col border-r border-ink-900/10 bg-white ${className}`}>
      {children}
    </aside>
  );
}

export function SidebarHeader({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <div className="flex items-center justify-between px-4 py-3">
      <span className="eyebrow text-ink-700/45">{title}</span>
      {action}
    </div>
  );
}

/** A single rail entry: active state, title, optional subtitle and count badge.
 *  The one button used for projects, deal options, folders, and conversations. */
export function RailButton({
  active,
  onClick,
  title,
  subtitle,
  badge,
  serif = false,
  className = "",
}: {
  active: boolean;
  onClick: () => void;
  title: ReactNode;
  subtitle?: ReactNode;
  badge?: ReactNode;
  serif?: boolean;
  className?: string;
}) {
  return (
    <button
      onClick={onClick}
      className={`group mb-0.5 flex w-full items-center justify-between gap-2 rounded-lg border-l-2 px-3 py-2 text-left text-sm transition-all duration-150 ${
        active
          ? "border-accent-500 bg-accent-50 text-accent-800"
          : "border-transparent text-ink-700/70 hover:translate-x-0.5 hover:bg-paper-100"
      } ${className}`}
    >
      <span className="min-w-0">
        <span
          className={`block truncate ${serif ? "font-serif text-[15px]" : ""} ${
            active ? "font-medium" : ""
          } ${active && serif ? "text-accent-900" : ""}`}
        >
          {title}
        </span>
        {subtitle != null && (
          <span className="mt-0.5 block truncate text-[0.7rem] text-ink-700/45">{subtitle}</span>
        )}
      </span>
      {badge != null && (
        <span className="shrink-0 rounded-full bg-ink-900/5 px-1.5 text-xs text-ink-700/50">{badge}</span>
      )}
    </button>
  );
}
