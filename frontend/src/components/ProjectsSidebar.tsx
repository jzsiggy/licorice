import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Deal } from "../lib/api";
import { useOrgId } from "../lib/org";
import { Button, Input } from "./ui";
import { RailButton, Sidebar, SidebarHeader } from "./Sidebar";

export function ProjectsSidebar() {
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
  const [type, setType] = useState<Deal["type"]>("buy_side_mna");

  const create = useMutation({
    mutationFn: () =>
      api<Deal>("/deals", { method: "POST", body: JSON.stringify({ name, type }) }),
    onSuccess: (deal) => {
      setName("");
      setAdding(false);
      qc.invalidateQueries({ queryKey: ["deals"] });
      navigate(`/deals/${deal.id}`);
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
          <Input placeholder="Project name" value={name} onChange={(e) => setName(e.target.value)} />
          <select
            value={type}
            onChange={(e) => setType(e.target.value as Deal["type"])}
            className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
          >
            <option value="buy_side_mna">Buy-side M&amp;A</option>
            <option value="sell_side_mna">Sell-side M&amp;A</option>
          </select>
          <Button className="w-full" onClick={() => name.trim() && create.mutate()}>
            Create project
          </Button>
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-2 py-1">
        {deals?.length === 0 && (
          <p className="px-2 py-4 text-sm text-ink-700/45">No projects yet.</p>
        )}
        {deals?.map((d) => (
          <RailButton
            key={d.id}
            active={d.id === dealId}
            onClick={() => navigate(`/deals/${d.id}`)}
            serif
            title={d.name}
            subtitle={`${d.type === "buy_side_mna" ? "Buy-side" : "Sell-side"} · ${d.stage}`}
          />
        ))}
      </nav>
    </Sidebar>
  );
}
