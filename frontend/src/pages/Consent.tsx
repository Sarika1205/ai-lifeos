import { useEffect, useState } from "react";
import { api } from "../api";

const LABELS: Record<string, string> = {
  activity: "Daily activity", sleep: "Sleep & wake times", meals: "Meals", medication: "Medicine confirmations",
  communication: "Calls & contact", mood: "How I feel", location: "Location",
};

export default function Consent({ elderId, big = false }: { elderId: number; big?: boolean }) {
  const [c, setC] = useState<any>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => { api(`/api/elders/${elderId}/consent`).then(setC).catch((e) => setMsg(e.message)); }, [elderId]);
  if (!c) return <p className="text-red-600">{msg || "Loading…"}</p>;
  const save = async (n: any) => {
    setMsg("");
    try { setC(await api(`/api/elders/${elderId}/consent`, "PUT", n) || n); setMsg("Saved"); }
    catch (e: any) { setMsg(e.message); }
  };
  const row = (label: string, on: boolean, toggle: () => void) => (
    <label key={label} className={`flex items-center justify-between border-b py-2 ${big ? "text-2xl py-4" : ""}`}>
      <span>{label}</span>
      <button onClick={toggle} className={`rounded-full font-semibold ${big ? "px-6 py-3 text-xl" : "px-3 py-1 text-sm"} ${on ? "bg-teal-600 text-white" : "bg-slate-200"}`}>
        {on ? "Shared" : "Off"}
      </button>
    </label>
  );
  return (
    <div>
      {Object.keys(c.signals || {}).map((k) => row(LABELS[k] || k, !!c.signals[k], () => save({ ...c, signals: { ...c.signals, [k]: !c.signals[k] } })))}
      {row("Share summaries with family", !!c.share_with_family, () => save({ ...c, share_with_family: !c.share_with_family }))}
      {msg && <p className={`mt-2 ${msg === "Saved" ? "text-teal-700" : "text-red-600"} ${big ? "text-xl" : "text-sm"}`}>{msg}</p>}
    </div>
  );
}
