import { useState } from "react";
import { api, User } from "../api";

export default function Login({ onAuth }: { onAuth: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [f, setF] = useState({ email: "", password: "", name: "", role: "family" });
  const [err, setErr] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr("");
    try {
      const r = await api<{ token: string; user: User }>(`/api/auth/${mode}`, "POST",
        mode === "login" ? { email: f.email, password: f.password } : f);
      localStorage.setItem("token", r.token); localStorage.setItem("user", JSON.stringify(r.user)); onAuth(r.user);
    } catch (e: any) { setErr(e.message); }
  };
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  return (
    <form onSubmit={submit} className="card max-w-md mx-auto mt-10 flex flex-col gap-3">
      <h2 className="text-2xl font-semibold">{mode === "login" ? "Sign in" : "Create account"}</h2>
      {mode === "register" && <input className="inp" placeholder="Full name" value={f.name} onChange={set("name")} required />}
      <input className="inp" type="email" placeholder="Email" value={f.email} onChange={set("email")} required />
      <input className="inp" type="password" placeholder="Password" value={f.password} onChange={set("password")} required />
      {mode === "register" && (
        <div className="grid grid-cols-3 gap-2">
          {[["elder", "I am the older adult"], ["family", "Family member"], ["caregiver", "Caregiver"]].map(([r, l]) => (
            <button type="button" key={r} onClick={() => setF({ ...f, role: r })}
              className={`p-2 rounded-lg border text-sm ${f.role === r ? "bg-teal-600 text-white border-teal-600" : "bg-white"}`}>{l}</button>
          ))}
        </div>
      )}
      {err && <p className="text-red-600 text-sm">{err}</p>}
      <button className="btn">{mode === "login" ? "Sign in" : "Register"}</button>
      <button type="button" className="text-sm text-teal-700 underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}
      </button>
    </form>
  );
}
