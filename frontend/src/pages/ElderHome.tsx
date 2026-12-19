import { useEffect, useState } from "react";
import { api, Elder } from "../api";
import Consent from "./Consent";

const big = "w-full rounded-2xl text-3xl font-semibold py-8 px-4 shadow";

export default function ElderHome() {
  const [me, setMe] = useState<Elder | null>(null);
  const [meds, setMeds] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [view, setView] = useState<"home" | "privacy">("home");
  const [name, setName] = useState(""); const [year, setYear] = useState("1950");
  const load = async () => {
    const list = await api<Elder[]>("/api/elders");
    const e = list.find((x) => x.my_role === "self") || list[0] || null;
    setMe(e);
    if (e) api(`/api/elders/${e.id}/medications`).then(setMeds).catch(() => {});
  };
  useEffect(() => { load().catch((e) => setMsg(e.message)); }, []);
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); setMsg(ok); } catch (e: any) { setMsg(e.message); }
  };
  const obs = (type: string, value: number, ok: string) =>
    act(() => api(`/api/elders/${me!.id}/observations`, "POST", { type, value, source: "manual" }), ok);

  if (!me) return (
    <div className="card max-w-xl mx-auto text-2xl flex flex-col gap-4">
      <p>Let's set up your profile.</p>
      <input className="inp text-2xl" placeholder="Your name" value={name} onChange={(e) => setName(e.target.value)} />
      <input className="inp text-2xl" placeholder="Birth year" value={year} onChange={(e) => setYear(e.target.value)} />
      <button className={`${big} bg-teal-600 text-white`} onClick={() => act(async () => { await api("/api/elders", "POST", { name, birth_year: +year }); await load(); }, "Profile created")}>Create my profile</button>
      {msg && <p className="text-xl">{msg}</p>}
    </div>
  );

  return (
    <div className="max-w-2xl mx-auto flex flex-col gap-5 text-2xl">
      <div className="flex justify-between items-center">
        <h2 className="text-3xl font-bold">Hello, {me.name}</h2>
        <button className="btn2 text-2xl" onClick={() => setView(view === "home" ? "privacy" : "home")}>{view === "home" ? "My privacy" : "Back"}</button>
      </div>
      {msg && <div role="status" className="bg-teal-50 border border-teal-300 rounded-xl p-4 text-2xl">{msg}</div>}
      {view === "privacy" ? (
        <div className="card"><h3 className="text-3xl font-semibold mb-2">My privacy</h3><p className="text-xl text-slate-600 mb-2">You decide what is shared.</p><Consent elderId={me.id} big /></div>
      ) : (<>
        <button className={`${big} bg-amber-100`} onClick={() => obs("wake_hour", new Date().getHours() + new Date().getMinutes() / 60, "Good morning! Noted that you're up.")}>☀ I'm up</button>
        <button className={`${big} bg-emerald-100`} onClick={() => obs("meals", 1, "Thank you — meal noted.")}>🍽 I ate a meal</button>
        {meds.length === 0 && <p className="text-xl text-slate-500">No medicines set up yet.</p>}
        {meds.map((m) => (
          <button key={m.id} className={`${big} bg-sky-100`} onClick={() => act(() => api(`/api/medications/${m.id}/confirm`, "POST"), `Thank you — you confirmed ${m.name}.`)}>
            💊 I took my medicine: {m.name} {m.dose}
          </button>
        ))}
        <div className="card">
          <p className="text-3xl mb-3">How do I feel?</p>
          <div className="grid grid-cols-5 gap-2">
            {["😞", "🙁", "😐", "🙂", "😄"].map((f, i) => (
              <button key={i} aria-label={`Mood ${i + 1}`} className="text-5xl py-4 rounded-xl bg-slate-100 hover:bg-teal-100" onClick={() => obs("mood", i + 1, "Thanks for sharing how you feel.")}>{f}</button>
            ))}
          </div>
        </div>
        <button className={`${big} bg-red-600 text-white text-4xl py-10`} onClick={() => act(async () => {
          const r = await api(`/api/elders/${me.id}/sos`, "POST");
          return r;
        }, "Help requested. Your family and caregivers are being contacted.")}>SOS — I need help</button>
      </>)}
    </div>
  );
}
