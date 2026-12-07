import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorNote, PageHeader, Spinner, inputClass } from "../components/ui";
import { api, type Article, type ArticleHit } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useAsync } from "../lib/hooks";

const blank = { title: "", category: "General", content: "", tags: "", status: "published" };

export default function Knowledge() {
  const { can } = useAuth();
  const editor = can("admin", "supervisor");
  const list = useAsync(() => api.knowledge(), []);
  const [form, setForm] = useState<typeof blank & { id?: string }>(blank);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [probe, setProbe] = useState("customer says the money was debited but recharge failed");
  const [hits, setHits] = useState<ArticleHit[]>([]);

  useEffect(() => {
    const t = setTimeout(() => { if (probe.trim()) api.searchKnowledge(probe).then(setHits).catch(() => setHits([])); }, 300);
    return () => clearTimeout(t);
  }, [probe, list.data]);

  const edit = (a: Article) => { setForm({ id: a.id, title: a.title, category: a.category, content: a.content, tags: a.tags.join(", "), status: a.status }); setOpen(true); };
  const save = async () => {
    setSaving(true);
    setErr(null);
    const body = { title: form.title, category: form.category, content: form.content, status: form.status, tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean) };
    try {
      if (form.id) await api.updateArticle(form.id, body); else await api.createArticle(body);
      setOpen(false);
      setForm(blank);
      await list.reload();
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setSaving(false); }
  };
  const remove = async (a: Article) => { if (confirm(`Delete "${a.title}"?`)) { await api.deleteArticle(a.id); await list.reload(); } };

  return (
    <div className="space-y-6">
      <PageHeader title="Knowledge base" subtitle="Powers live agent-assist suggestions and the customer self-service assistant. Edits are re-indexed instantly."
        actions={editor && <Button onClick={() => { setForm(blank); setOpen(true); }}><Plus className="h-4 w-4" /> New article</Button>} />

      <Card title={<span className="flex items-center gap-2"><Search className="h-4 w-4" /> Test retrieval</span>}>
        <input className={inputClass} value={probe} onChange={(e) => setProbe(e.target.value)} placeholder="Type what a customer might say..." />
        <ul className="mt-3 space-y-1 text-sm">
          {hits.map((h) => <li key={h.id} className="flex justify-between"><span>{h.title} <span className="text-xs text-slate-400">· {h.category}</span></span><span className="tabular-nums text-slate-500">{(h.score * 100).toFixed(0)}%</span></li>)}
          {probe && hits.length === 0 && <li className="text-slate-400">No article is a confident match.</li>}
        </ul>
      </Card>

      {open && (
        <Card title={form.id ? "Edit article" : "New article"}>
          <div className="grid gap-3 md:grid-cols-3">
            <input className={`${inputClass} md:col-span-2`} placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <input className={inputClass} placeholder="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            <textarea className={`${inputClass} h-32 md:col-span-3`} placeholder="Answer / procedure the agent should follow" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
            <input className={`${inputClass} md:col-span-2`} placeholder="Tags, comma separated" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} />
            <select className={inputClass} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option value="published">Published</option><option value="draft">Draft</option></select>
          </div>
          {err && <p className="mt-2 text-xs text-rose-600">{err}</p>}
          <div className="mt-3 flex justify-end gap-2"><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={save} disabled={saving}>{saving ? "Saving..." : "Save"}</Button></div>
        </Card>
      )}

      {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : !list.data ? <Spinner /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {list.data.map((a) => (
            <Card key={a.id} title={a.title} action={editor && <span className="flex gap-1"><button aria-label="Edit" onClick={() => edit(a)} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><Pencil className="h-3.5 w-3.5" /></button><button aria-label="Delete" onClick={() => remove(a)} className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><Trash2 className="h-3.5 w-3.5" /></button></span>}>
              <div className="mb-2 flex flex-wrap gap-1"><Badge tone="brand">{a.category}</Badge>{a.status === "draft" && <Badge tone="amber">draft</Badge>}{a.uses > 0 && <Badge tone="green">used {a.uses}x by bot</Badge>}</div>
              <p className="line-clamp-4 text-sm text-slate-600">{a.content}</p>
              <div className="mt-2 flex flex-wrap gap-1">{a.tags.map((t) => <span key={t} className="text-[11px] text-slate-400">#{t}</span>)}</div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
