import { useState } from "react";
import { NavLink, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type Deal } from "../../lib/api";
import { ProjectContextModal } from "../../components/ProjectContextModal";
import { AssistantPanel } from "./AssistantPanel";
import { DocumentsPanel } from "./DocumentsPanel";
import { TimelinePanel } from "./TimelinePanel";
import { PartiesPanel } from "./PartiesPanel";
import { RequestsPanel } from "./RequestsPanel";
import { ClientChatPanel } from "./ClientChatPanel";

// Section registry — add new sections here and they appear in the second sidebar
// automatically.
const SECTIONS = [
  { key: "assistant", label: "Assistant" },
  { key: "documents", label: "Documents" },
  { key: "timeline", label: "Timeline" },
  { key: "requests", label: "Document requests" },
  { key: "client", label: "Client chat" },
  { key: "parties", label: "Parties & contacts" },
] as const;

export function DealWorkspace() {
  const { dealId, section = "assistant" } = useParams<{ dealId: string; section?: string }>();
  const [editingContext, setEditingContext] = useState(false);

  const { data: deal, isLoading } = useQuery({
    queryKey: ["deal", dealId],
    queryFn: () => api<Deal>(`/deals/${dealId}`),
  });

  if (!dealId) return null;

  return (
    <div className="flex flex-1 overflow-hidden">
      <aside className="flex w-52 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-4 py-4">
          <div className="truncate font-serif text-base text-accent-900">{deal?.name ?? "…"}</div>
          {deal && (
            <>
              <button
                onClick={() => setEditingContext(true)}
                className="group mt-1 block w-full text-left"
                title="Edit context"
              >
                {deal.context ? (
                  <span className="line-clamp-2 text-xs text-ink-700/60 group-hover:text-accent-700">
                    {deal.context}
                  </span>
                ) : (
                  <span className="text-xs text-accent-600 group-hover:underline">+ Add context</span>
                )}
              </button>
            </>
          )}
        </div>
        <nav className="flex-1 px-2 py-2">
          {SECTIONS.map((s) => (
            <NavLink
              key={s.key}
              to={`/deals/${dealId}/${s.key}`}
              className={({ isActive }) =>
                `mb-0.5 block rounded-lg border-l-2 px-3 py-2 text-sm transition-all duration-150 ${
                  isActive || (s.key === "assistant" && section === "assistant")
                    ? "border-accent-500 bg-accent-50 font-medium text-accent-800"
                    : "border-transparent text-slate-600 hover:translate-x-0.5 hover:bg-slate-50"
                }`
              }
            >
              {s.key === "assistant" ? (
                <span className="block">
                  <span className="font-semibold">{deal?.assistant_name ?? "Assistant"}</span>
                  <span className="block text-[0.7rem] font-normal text-slate-400">
                    your legal assistant
                  </span>
                </span>
              ) : (
                s.label
              )}
            </NavLink>
          ))}
        </nav>
      </aside>

      <section key={dealId} className="flex flex-1 flex-col overflow-hidden">
        {isLoading || !deal ? (
          <div className="flex flex-1 items-center justify-center text-slate-400">Loading…</div>
        ) : section === "assistant" ? (
          <AssistantPanel dealId={deal.id} dealName={deal.name} />
        ) : (
          <div key={section} className="animate-fade-in flex-1 overflow-y-auto p-6">
            {section === "documents" && <DocumentsPanel dealId={deal.id} />}
            {section === "timeline" && (
              <TimelinePanel dealId={deal.id} dealEmail={deal.project_email} />
            )}
            {section === "requests" && <RequestsPanel dealId={deal.id} />}
            {section === "client" && <ClientChatPanel dealId={deal.id} />}
            {section === "parties" && <PartiesPanel dealId={deal.id} />}
          </div>
        )}
      </section>

      {editingContext && deal && (
        <ProjectContextModal
          dealId={deal.id}
          initial={deal.context ?? ""}
          onClose={() => setEditingContext(false)}
        />
      )}
    </div>
  );
}
