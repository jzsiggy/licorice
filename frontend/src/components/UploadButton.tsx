import { useRef } from "react";

export const DOC_ACCEPT = ".txt,.csv,.pdf,.docx,.xlsx";

/** A button that opens the file picker and hands the chosen file to ``onPick``.
 *  Used for document uploads (attorney + portal), restricted to tracked types. */
export function UploadButton({
  onPick,
  label,
  busy = false,
  variant = "primary",
  className = "",
}: {
  onPick: (file: File) => void;
  label: string;
  busy?: boolean;
  variant?: "primary" | "ghost";
  className?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const styles =
    variant === "primary"
      ? "bg-accent-600 text-white shadow-sm hover:bg-accent-700"
      : "border border-ink-900/15 text-ink-700 hover:bg-paper-100";
  return (
    <>
      <input
        ref={ref}
        type="file"
        accept={DOC_ACCEPT}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onPick(f);
          e.target.value = "";
        }}
      />
      <button
        onClick={() => ref.current?.click()}
        disabled={busy}
        className={`inline-flex items-center justify-center whitespace-nowrap rounded-lg px-3.5 py-1.5 text-sm font-medium transition-all duration-150 active:scale-[0.97] disabled:opacity-50 ${styles} ${className}`}
      >
        {busy ? "Uploading…" : label}
      </button>
    </>
  );
}
