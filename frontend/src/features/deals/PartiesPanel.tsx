import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Party } from "../../lib/api";
import { Button, Card, Input } from "../../components/ui";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";

export function PartiesPanel({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const { data: parties } = useQuery({
    queryKey: ["parties", dealId],
    queryFn: () => api<Party[]>(`/deals/${dealId}/parties`),
  });

  const [name, setName] = useState("");
  const [role, setRole] = useState("");

  const addParty = useMutation({
    mutationFn: () =>
      api<Party>(`/deals/${dealId}/parties`, {
        method: "POST",
        body: JSON.stringify({ name, role }),
      }),
    onSuccess: () => {
      setName("");
      setRole("");
      qc.invalidateQueries({ queryKey: ["parties", dealId] });
    },
  });

  return (
    <Card className="space-y-4">
      <h2 className="font-serif text-lg text-accent-900">Parties &amp; contacts</h2>
      <p className="-mt-2 text-xs text-slate-500">
        People on captured emails are added automatically. Unlabeled ones are flagged —
        click to set a role.
      </p>

      <div className="space-y-3">
        {parties?.map((p) => (
          <div key={p.id} className="rounded-lg border border-slate-200 p-3 transition hover:border-slate-300">
            <PartyHeader dealId={dealId} party={p} />
            <ContactList dealId={dealId} party={p} />
          </div>
        ))}
        {parties?.length === 0 && (
          <EmptyState
            icon={<LineIcon>{EmptyIcons.parties}</LineIcon>}
            eyebrow="Parties & contacts"
            title="No parties yet"
            description="Anyone on the emails you capture is added here automatically. You can also add a party and their contacts by hand below."
          />
        )}
      </div>

      <div className="flex items-end gap-2 border-t border-slate-100 pt-3">
        <Input placeholder="Party name" value={name} onChange={(e) => setName(e.target.value)} />
        <Input placeholder="Role (e.g. seller)" value={role} onChange={(e) => setRole(e.target.value)} />
        <Button onClick={() => name.trim() && role.trim() && addParty.mutate()}>Add</Button>
      </div>
    </Card>
  );
}

function PartyHeader({ dealId, party }: { dealId: string; party: Party }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(party.name);
  const [role, setRole] = useState(party.role);

  const save = useMutation({
    mutationFn: () =>
      api(`/deals/${dealId}/parties/${party.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name, role }),
      }),
    onSuccess: () => {
      setEditing(false);
      qc.invalidateQueries({ queryKey: ["parties", dealId] });
    },
  });

  if (editing) {
    return (
      <div className="flex items-center gap-2">
        <Input value={name} onChange={(e) => setName(e.target.value)} className="text-sm" />
        <Input
          value={role}
          onChange={(e) => setRole(e.target.value)}
          placeholder="Role"
          className="text-sm"
        />
        <Button onClick={() => name.trim() && save.mutate()} disabled={save.isPending}>
          Save
        </Button>
        <Button variant="ghost" onClick={() => setEditing(false)}>
          Cancel
        </Button>
      </div>
    );
  }

  return (
    <div className="flex items-center justify-between">
      <span className="font-medium">{party.name}</span>
      <button
        onClick={() => setEditing(true)}
        className="group flex items-center gap-1"
        title="Edit label"
      >
        {party.role ? (
          <span className="rounded-full bg-accent-50 px-2 py-0.5 text-xs text-accent-700 group-hover:bg-accent-100">
            {party.role}
          </span>
        ) : (
          <span className="rounded-full border border-dashed border-amber-400 bg-amber-50 px-2 py-0.5 text-xs text-amber-700">
            + add label
          </span>
        )}
      </button>
    </div>
  );
}

function ContactList({ dealId, party }: { dealId: string; party: Party }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");

  const addContact = useMutation({
    mutationFn: () =>
      api(`/deals/${dealId}/parties/${party.id}/contacts`, {
        method: "POST",
        body: JSON.stringify({ name, email }),
      }),
    onSuccess: () => {
      setName("");
      setEmail("");
      qc.invalidateQueries({ queryKey: ["parties", dealId] });
    },
  });

  return (
    <div className="mt-2 space-y-1">
      {party.contacts.map((c) => (
        <div key={c.id} className="text-xs text-slate-600">
          {c.name} · {c.email}
        </div>
      ))}
      <div className="mt-2 flex items-center gap-2">
        <Input
          placeholder="Contact name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="text-xs"
        />
        <Input
          placeholder="email@firm.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="text-xs"
        />
        <Button
          variant="ghost"
          onClick={() => name.trim() && email.trim() && addContact.mutate()}
        >
          +
        </Button>
      </div>
    </div>
  );
}
