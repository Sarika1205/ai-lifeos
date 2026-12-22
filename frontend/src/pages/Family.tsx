import { useEffect, useState } from "react";
import { api, API, Elder, User } from "../api";
import Consent from "./Consent";

const TABS = ["Overview", "Alerts", "Ask Assistant", "Care", "Family", "Privacy"] as const;
const SEV: Record<string, string> = { high: "border-red-500 bg-red-50", medium: "border-amber-500 bg-amber-50", low: "border-sky-400 bg-sky-50" };
const Synth = () => <span className="ml-2 text-xs font-bold px-2 py-0.5 rounded bg-fuchsia-100 text-fuchsia-800 border border-fuchsia-300">SYNTHETIC</span>;
const fmt = (v: any) => (typeof v === "number" ? (Math.round(v * 10) / 10).toString() : v ?? "—");

function useLoad<T>(fn: () => Promise<T>, deps: any[]) {
  const [d, setD] = useState<T | null>(null); const [err, setErr] = useState("");
  const reload = () => { setErr(""); fn().then(setD).catch((e) => setErr(e.message)); };
  useEffect(reload, deps);
  return { d, err, reload };
}
const Err = ({ e }: { e: string }) => (e ? <p className="text-red-600 text-sm my-2">{e}</p> : null);

export default function Family({ user }: { user: User }) {
  const [elders, setElders] = useState<Elder[]>([]);
  const [sel, setSel] = useState<number | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const [nf, setNf] = useState({ name: "", birth_year: "1945" });
  const [err, setErr] = useState("");
  const load = () => api<Elder[]>("/api/elders").then((l) => { setElders(l); if (l.length && !sel) setSel(l[0].id); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const create = async () => {
    try { const e = await api<Elder>("/api/elders", "POST", { name: nf.name, birth_year: +nf.birth_year }); await load(); setSel(e.id); setNf({ ...nf, name: "" }); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <div className="flex flex-col gap-4">
      <div className="card flex flex-wrap gap-3 items-center">
        <label className="font-medium">Elder profile:</label>
        <select className="inp" value={sel ?? ""} onChange={(e) => setSel(+e.target.value)}>
          {elders.length === 0 && <option value="">None yet</option>}
          {elders.map((e) => <option key={e.id} value={e.id}>{e.name} (b. {e.birth_year}) — you: {e.my_role}</option>)}
        </select>
        {user.role === "family" && (<>
          <span className="text-slate-400">|</span>
          <input className="inp" placeholder="New elder name" value={nf.name} onChange={(e) => setNf({ ...nf, name: e.target.value })} />
          <input className="inp w-24" value={nf.birth_year} onChange={(e) => setNf({ ...nf, birth_year: e.target.value })} />
          <button className="btn" disabled={!nf.name} onClick={create}>Create profile</button>
        </>)}
        <Err e={err} />
      </div>
      {sel && (<>
        <nav className="flex flex-wrap gap-1 border-b">
          {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={`px-4 py-2 rounded-t-lg ${tab === t ? "bg-teal-600 text-white" : "hover:bg-slate-200"}`}>{t}</button>)}
        </nav>
        {tab === "Overview" && <Overview id={sel} />}
        {tab === "Alerts" && <Alerts id={sel} />}
        {tab === "Ask Assistant" && <Ask id={sel} />}
        {tab === "Care" && <Care id={sel} />}
        {tab === "Family" && <Members id={sel} />}
        {tab === "Privacy" && <Privacy id={sel} onDeleted={load} />}
      </>)}
    </div>
  );
}

function Spark({ pts }: { pts: { ts: string; value: number; synthetic: boolean }[] }) {
  if (pts.length < 2) return <p className="text-sm text-slate-500">Not enough step data yet.</p>;
  const W = 600, H = 80, vs = pts.map((p) => p.value), mn = Math.min(...vs), mx = Math.max(...vs) || 1;
  const xy = pts.map((p, i) => [(i / (pts.length - 1)) * W, H - 5 - ((p.value - mn) / (mx - mn || 1)) * (H - 10)]);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-20" role="img" aria-label="Daily steps trend">
      <polyline fill="none" stroke="#0d9488" strokeWidth="2" points={xy.map((p) => p.join(",")).join(" ")} />
      {xy.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="3" fill={pts[i].synthetic ? "#c026d3" : "#0d9488"}><title>{pts[i].ts.slice(0, 10)}: {pts[i].value}</title></circle>)}
    </svg>
  );
}

function Overview({ id }: { id: number }) {
  const rep = useLoad<any>(() => api(`/api/elders/${id}/report?days=7`), [id]);
  const obs = useLoad<any[]>(() => api(`/api/elders/${id}/observations?days=30`), [id]);
  const base = useLoad<any>(() => api(`/api/elders/${id}/baseline`), [id]);
  const [type, setType] = useState("steps"); const [val, setVal] = useState("");
  const [msg, setMsg] = useState("");
  const refresh = () => { rep.reload(); obs.reload(); base.reload(); };
  const synth = async () => { try { const r = await api(`/api/elders/${id}/synthetic?days=30`, "POST"); setMsg(`Created ${r.created} SYNTHETIC observations (demo only).`); refresh(); } catch (e: any) { setMsg(e.message); } };
  const add = async () => { try { await api(`/api/elders/${id}/observations`, "POST", { type, value: +val, source: "manual" }); setVal(""); setMsg("Observation recorded."); refresh(); } catch (e: any) { setMsg(e.message); } };
  const r = rep.d;
  const steps = (obs.d || []).filter((o) => o.type === "steps").sort((a, b) => a.ts.localeCompare(b.ts)).map((o) => ({ ts: o.ts, value: +o.value, synthetic: o.source === "synthetic" }));
  return (
    <div className="flex flex-col gap-4">
      <div className="card flex flex-wrap gap-2 items-center">
        <select className="inp" value={type} onChange={(e) => setType(e.target.value)}>
          {["wake_hour", "sleep_hour", "steps", "meals", "med_confirm", "calls", "mood"].map((t) => <option key={t}>{t}</option>)}
        </select>
        <input className="inp w-28" type="number" placeholder="value" value={val} onChange={(e) => setVal(e.target.value)} />
        <button className="btn" disabled={val === ""} onClick={add}>Record observation</button>
        <button className="btn2 ml-auto border-fuchsia-400 text-fuchsia-800" onClick={synth}>Generate SYNTHETIC demo data</button>
        {msg && <p className="w-full text-sm text-teal-800">{msg}</p>}
      </div>
      <Err e={rep.err} />
      {r && (
        <div className="grid md:grid-cols-3 gap-4">
          <div className="card md:col-span-2">
            <h3 className="font-semibold mb-1">Weekly summary <span className="text-xs text-slate-500">{r.period_start?.slice(0, 10)} → {r.period_end?.slice(0, 10)}</span>
              {r.synthetic_share > 0 && <Synth />}</h3>
            <p className="whitespace-pre-line">{r.summary}</p>
            {r.synthetic_share > 0 && <p className="text-xs text-fuchsia-700 mt-2">{Math.round(r.synthetic_share * 100)}% of this period's data is synthetic demo data, not real observations.</p>}
            {r.unconfirmed_meds > 0 && <p className="text-sm text-amber-700 mt-2">{r.unconfirmed_meds} medication reminder(s) not self-confirmed.</p>}
          </div>
          <div className="card text-center">
            <p className="text-sm text-slate-500">Routine stability</p>
            <p className={`text-5xl font-bold ${r.stability_score >= 75 ? "text-teal-600" : r.stability_score >= 50 ? "text-amber-600" : "text-red-600"}`}>{Math.round(r.stability_score)}</p>
            <p className="text-xs text-slate-500">0–100, vs. own baseline ({base.d?.days_of_data ?? "?"} days of data)</p>
          </div>
        </div>
      )}
      {r && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {Object.entries(r.metrics || {}).map(([k, m]: any) => (
            <div key={k} className="card"><p className="text-sm text-slate-500">{k}</p><p className="text-2xl font-semibold">{fmt(m.this_period)}</p><p className="text-xs text-slate-500">baseline {fmt(m.baseline)}</p></div>
          ))}
        </div>
      )}
      <div className="card"><h3 className="font-semibold">Steps (30 days) <span className="text-xs text-slate-500 font-normal">pink dots = synthetic</span></h3><Spark pts={steps} /></div>
    </div>
  );
}

function AlertCard({ a, onAck }: { a: any; onAck?: () => void }) {
  return (
    <div className={`card border-l-4 ${SEV[a.severity] || ""}`}>
      <div className="flex justify-between flex-wrap gap-2">
        <h4 className="font-semibold">{a.what_changed}{a.synthetic && <Synth />}</h4>
        <span className="text-sm">{a.severity} severity · {Math.round((a.confidence || 0) * 100)}% confidence · {a.created_at?.slice(0, 16).replace("T", " ")}</span>
      </div>
      <dl className="grid md:grid-cols-2 gap-x-4 gap-y-1 text-sm mt-2">
        <dt className="text-slate-500">Metric</dt><dd>{a.metric}</dd>
        <dt className="text-slate-500">Normal pattern</dt><dd>{a.normal_pattern}</dd>
        <dt className="text-slate-500">Current observation</dt><dd>{a.current_observation}</dd>
        <dt className="text-slate-500">Possible explanations</dt><dd><ul className="list-disc ml-4">{(a.possible_explanations || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></dd>
        <dt className="text-slate-500">Suggested human check</dt><dd>{a.suggested_action}</dd>
      </dl>
      <div className="mt-2 text-sm">
        {a.status === "acknowledged" ? <span className="text-teal-700">Acknowledged{a.acknowledged_by ? ` by ${a.acknowledged_by}` : ""}</span>
          : onAck && <button className="btn" onClick={onAck}>Acknowledge</button>}
      </div>
    </div>
  );
}

function Alerts({ id }: { id: number }) {
  const al = useLoad<any[]>(() => api(`/api/elders/${id}/alerts`), [id]);
  const [msg, setMsg] = useState("");
  const run = async () => { try { const r = await api<any[]>(`/api/elders/${id}/analyze`, "POST"); setMsg(`Analysis complete: ${r.length} new alert(s).`); al.reload(); } catch (e: any) { setMsg(e.message); } };
  const ack = async (aid: number) => { try { await api(`/api/alerts/${aid}/ack`, "POST"); al.reload(); } catch (e: any) { setMsg(e.message); } };
  return (
    <div className="flex flex-col gap-3">
      <div className="flex gap-3 items-center"><button className="btn" onClick={run}>Run analysis</button><span className="text-sm text-slate-600">{msg}</span></div>
      <Err e={al.err} />
      {al.d?.length === 0 && <p className="text-slate-500">No alerts. Routine looks consistent with the personal baseline.</p>}
      {al.d?.map((a) => <AlertCard key={a.id} a={a} onAck={() => ack(a.id)} />)}
    </div>
  );
}

function Ask({ id }: { id: number }) {
  const [q, setQ] = useState(""); const [r, setR] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const ask = async (question: string) => {
    setQ(question); setBusy(true); setErr("");
    try { setR(await api(`/api/elders/${id}/ask`, "POST", { question })); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="card flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        {["How was the past week?", "What changed compared with last month?", "Which reminders were not confirmed?", "When should I check in?"].map((s) =>
          <button key={s} className="btn2 text-sm" onClick={() => ask(s)}>{s}</button>)}
      </div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
        <input className="inp flex-1" placeholder="Ask about routine patterns…" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn" disabled={!q || busy}>{busy ? "Thinking…" : "Ask"}</button>
      </form>
      <Err e={err} />
      {r && (<div>
        <p className="whitespace-pre-line bg-teal-50 p-3 rounded-lg">{r.answer}</p>
        <p className="text-xs text-slate-500 mt-1">Answers are grounded only in stored observations below. Not medical advice.</p>
        {r.evidence?.length > 0 && (
          <table className="w-full text-sm mt-2"><thead><tr className="text-left border-b"><th>Date</th><th>Metric</th><th>Value</th></tr></thead>
            <tbody>{r.evidence.map((e: any, i: number) => <tr key={i} className="border-b"><td>{e.date}</td><td>{e.metric}</td><td>{fmt(e.value)}</td></tr>)}</tbody></table>
        )}
      </div>)}
    </div>
  );
}

function Care({ id }: { id: number }) {
  const meds = useLoad<any[]>(() => api(`/api/elders/${id}/medications`), [id]);
  const log = useLoad<any[]>(() => api(`/api/elders/${id}/med-log`), [id]);
  const tasks = useLoad<any[]>(() => api(`/api/elders/${id}/tasks`), [id]);
  const [m, setM] = useState({ name: "", dose: "", times: "08:00" });
  const [t, setT] = useState({ title: "", due: "" });
  const [err, setErr] = useState("");
  const go = async (fn: () => Promise<any>) => { setErr(""); try { await fn(); meds.reload(); log.reload(); tasks.reload(); } catch (e: any) { setErr(e.message); } };
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <div className="card flex flex-col gap-2">
        <h3 className="font-semibold">Medications</h3>
        {meds.d?.map((x) => <div key={x.id} className="text-sm border-b py-1">{x.name} {x.dose} — {(x.times || []).join(", ")}</div>)}
        <div className="flex flex-wrap gap-2">
          <input className="inp w-32" placeholder="Name" value={m.name} onChange={(e) => setM({ ...m, name: e.target.value })} />
          <input className="inp w-24" placeholder="Dose" value={m.dose} onChange={(e) => setM({ ...m, dose: e.target.value })} />
          <input className="inp w-32" placeholder="08:00,20:00" value={m.times} onChange={(e) => setM({ ...m, times: e.target.value })} />
          <button className="btn" disabled={!m.name} onClick={() => go(() => api(`/api/elders/${id}/medications`, "POST", { ...m, times: m.times.split(",").map((s) => s.trim()).filter(Boolean) }))}>Add</button>
        </div>
        <h4 className="font-semibold mt-3">Medication log</h4>
        <p className="text-xs text-slate-500">"Self-confirmed" means the person pressed confirm; the system cannot verify ingestion.</p>
        {log.d?.map((l, i) => (
          <div key={i} className="text-sm flex justify-between border-b py-1"><span>{l.medication}</span>
            <span className={l.status === "self_confirmed" ? "text-teal-700" : "text-amber-700"}>{l.status === "self_confirmed" ? "Self-confirmed" : "Reminded (no confirmation)"}</span>
            <span className="text-slate-500">{l.ts?.slice(0, 16).replace("T", " ")}</span></div>
        ))}
      </div>
      <div className="card flex flex-col gap-2">
        <h3 className="font-semibold">Care tasks</h3>
        {tasks.d?.map((x) => (
          <div key={x.id} className="text-sm border-b py-1 flex items-center gap-2">
            <span className="flex-1">{x.title} {x.due && <span className="text-slate-500">(due {String(x.due).slice(0, 10)})</span>}</span>
            <span className="text-xs px-2 rounded bg-slate-100">{x.status}{x.assignee_name || x.assignee ? ` · ${x.assignee_name || x.assignee}` : ""}</span>
            {x.status === "open" && <button className="btn2 text-xs" onClick={() => go(() => api(`/api/tasks/${x.id}/claim`, "POST"))}>Claim</button>}
            {x.status !== "done" && <button className="btn text-xs" onClick={() => go(() => api(`/api/tasks/${x.id}/complete`, "POST"))}>Complete</button>}
          </div>
        ))}
        <div className="flex flex-wrap gap-2">
          <input className="inp flex-1" placeholder="Task, e.g. Call Mum Sunday" value={t.title} onChange={(e) => setT({ ...t, title: e.target.value })} />
          <input className="inp" type="date" value={t.due} onChange={(e) => setT({ ...t, due: e.target.value })} />
          <button className="btn" disabled={!t.title} onClick={() => go(async () => { await api(`/api/elders/${id}/tasks`, "POST", { title: t.title, due: t.due || null }); setT({ title: "", due: "" }); })}>Add task</button>
        </div>
      </div>
      <div className="md:col-span-2"><Err e={err || meds.err || tasks.err} /></div>
    </div>
  );
}

function Members({ id }: { id: number }) {
  const mem = useLoad<any[]>(() => api(`/api/elders/${id}/members`), [id]);
  const [f, setF] = useState({ email: "", role: "family" }); const [msg, setMsg] = useState("");
  const invite = async () => { try { await api(`/api/elders/${id}/members`, "POST", f); setMsg("Member added."); setF({ ...f, email: "" }); mem.reload(); } catch (e: any) { setMsg(e.message); } };
  return (
    <div className="card flex flex-col gap-2">
      <h3 className="font-semibold">Care circle</h3>
      <Err e={mem.err} />
      {mem.d?.map((m) => <div key={m.user_id} className="text-sm border-b py-1 flex justify-between"><span>{m.name} · {m.email}</span><span className="text-slate-500">{m.role}</span></div>)}
      <div className="flex flex-wrap gap-2 mt-2">
        <input className="inp flex-1" type="email" placeholder="Invite by email (must have an account)" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        <select className="inp" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option>family</option><option>caregiver</option></select>
        <button className="btn" disabled={!f.email} onClick={invite}>Invite</button>
      </div>
      {msg && <p className="text-sm">{msg}</p>}
    </div>
  );
}

function Privacy({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const audit = useLoad<any[]>(() => api(`/api/elders/${id}/audit`), [id]);
  const [msg, setMsg] = useState("");
  const exp = async () => {
    try {
      const d = await api(`/api/elders/${id}/export`);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" }));
      a.download = `lifeos-export-${id}.json`; a.click();
    } catch (e: any) { setMsg(e.message); }
  };
  const del = async () => {
    if (!confirm("Permanently delete all observations, alerts and logs for this person? This cannot be undone.")) return;
    try { await api(`/api/elders/${id}/data`, "DELETE"); setMsg("Data deleted."); onDeleted(); audit.reload(); } catch (e: any) { setMsg(e.message); }
  };
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <div className="card"><h3 className="font-semibold mb-2">Consent (controlled by the elder)</h3><Consent elderId={id} /></div>
      <div className="card flex flex-col gap-2">
        <h3 className="font-semibold">Data rights</h3>
        <div className="flex gap-2"><button className="btn2" onClick={exp}>Export data (JSON)</button><button className="px-3 py-2 rounded-lg bg-red-600 text-white" onClick={del}>Delete data</button></div>
        {msg && <p className="text-sm">{msg}</p>}
        <h3 className="font-semibold mt-3">Audit log</h3>
        <Err e={audit.err} />
        <div className="max-h-80 overflow-auto text-sm">
          {audit.d?.map((a, i) => <div key={i} className="border-b py-1 flex gap-2"><span className="text-slate-500 w-36 shrink-0">{a.ts?.slice(0, 16).replace("T", " ")}</span><span className="font-medium">{a.actor}</span><span>{a.action}</span></div>)}
        </div>
        <p className="text-xs text-slate-400">API: {API || "same origin (/api)"}</p>
      </div>
    </div>
  );
}
