import type { ComponentProps } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Tailwind styling for rendered markdown (no typography plugin in this project).
const MD_CLASS =
  "text-sm leading-relaxed [&_p]:mb-2 [&_p:last-child]:mb-0 " +
  "[&_strong]:font-semibold [&_em]:italic " +
  "[&_ul]:mb-2 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:mb-2 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:mb-0.5 " +
  "[&_a]:text-accent-700 [&_a]:underline " +
  "[&_code]:rounded [&_code]:bg-ink-900/5 [&_code]:px-1 [&_code]:py-0.5 [&_code]:text-[0.85em] " +
  "[&_h1]:font-serif [&_h1]:text-base [&_h2]:font-serif [&_h2]:text-base [&_h3]:font-semibold " +
  "[&_blockquote]:border-l-2 [&_blockquote]:border-ink-900/15 [&_blockquote]:pl-3 [&_blockquote]:text-ink-700/70";

/** Renders chat content as light markdown. When `onCite` is given, `[n]` tokens in the
 *  text become clickable citation chips that call `onCite(n)`. */
export function ChatMarkdown({
  content,
  onCite,
}: {
  content: string;
  onCite?: (n: number) => void;
}) {
  // Turn `[1]` into a markdown link `[1](#cite-1)` so it renders as an anchor we intercept.
  const text = onCite ? content.replace(/\[(\d+)\]/g, "[$1](#cite-$1)") : content;

  const anchor = (props: ComponentProps<"a">) => {
    const href = props.href ?? "";
    const m = onCite ? /^#cite-(\d+)$/.exec(href) : null;
    if (m) {
      const n = Number(m[1]);
      return (
        <button
          onClick={() => onCite?.(n)}
          className="mx-0.5 rounded bg-accent-50 px-1 align-baseline text-[0.7rem] font-medium text-accent-700 hover:bg-accent-100"
        >
          [{n}]
        </button>
      );
    }
    return <a {...props} target="_blank" rel="noreferrer" />;
  };

  return (
    <div className={MD_CLASS}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: anchor }}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
