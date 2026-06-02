import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Deal } from "../lib/api";
import { useOrgId } from "../lib/org";
import { Button, Input } from "./ui";
import { ProjectContextModal } from "./ProjectContextModal";
import { RailButton, Sidebar, SidebarHeader } from "./Sidebar";

export function ProjectsSidebar({ openNewNonce }: { openNewNonce?: number }) {
  const { orgId } = useOrgId();
  const { dealId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: deals } = useQuery({
    queryKey: ["deals", orgId],
    queryFn: () => api<Deal[]>("/deals"),
  });

  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  // The Home empty-state CTA asks us to open the create form.
  useEffect(() => {
    if (openNewNonce) setAdding(true);
  }, [openNewNonce]);
  // The just-created project awaiting its context (drives the modal).
  const [contextDeal, setContextDeal] = useState<Deal | null>(null);

  const create = useMutation({
    mutationFn: () => api<Deal>("/deals", { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: (deal) => {
      setName("");
      setAdding(false);
      qc.invalidateQueries({ queryKey: ["deals"] });
      setContextDeal(deal); // open the context modal; navigation happens on close
    },
  });

  return (
    <Sidebar>
      <SidebarHeader
        title="Projects"
        action={
          <button
            onClick={() => setAdding((a) => !a)}
            className="text-sm text-accent-600 hover:underline"
          >
            {adding ? "Cancel" : "+ New"}
          </button>
        }
      />

      {adding && (
        <div className="space-y-2 border-b border-ink-900/5 px-4 pb-3">
          <Input
            placeholder="Project name"
            value={name}
            autoFocus
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && name.trim() && create.mutate()}
          />
          <Button
            className="w-full"
            onClick={() => name.trim() && create.mutate()}
            disabled={create.isPending}
          >
            {create.isPending ? "Creating…" : "Create project"}
          </Button>
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-2 py-1">
        {deals?.length === 0 && !adding && (
          <p className="px-3 py-4 text-sm leading-relaxed text-ink-700/45">
            No projects yet. Press{" "}
            <span className="font-medium text-accent-600">+ New</span> to create one.
          </p>
        )}
        {deals?.map((d) => (
          <RailButton
            key={d.id}
            active={d.id === dealId}
            onClick={() => navigate(`/deals/${d.id}`)}
            serif
            title={d.name}
            subtitle={d.context || undefined}
          />
        ))}
      </nav>

      {contextDeal && (
        <ProjectContextModal
          dealId={contextDeal.id}
          onClose={() => {
            const id = contextDeal.id;
            setContextDeal(null);
            navigate(`/deals/${id}`);
          }}
        />
      )}
    </Sidebar>
  );
}
