import { useState } from "react";
import { User } from "./api";
import Login from "./pages/Login";
import ElderHome from "./pages/ElderHome";
import Family from "./pages/Family";

export default function App() {
  const [user, setUser] = useState<User | null>(() => {
    try { return JSON.parse(localStorage.getItem("user") || "null"); } catch { return null; }
  });
  const logout = () => { localStorage.clear(); setUser(null); };
  return (
    <div className="min-h-screen flex flex-col text-slate-800">
      <header className="bg-teal-700 text-white px-4 py-3 flex items-center justify-between">
        <h1 className="text-xl font-semibold">AI LifeOS <span className="text-sm font-normal opacity-80">privacy-first family intelligence</span></h1>
        {user && <div className="flex gap-3 items-center text-sm"><span>{user.name} ({user.role})</span><button className="underline" onClick={logout}>Log out</button></div>}
      </header>
      <main className="flex-1 p-4 max-w-6xl w-full mx-auto">
        {!user ? <Login onAuth={setUser} /> : user.role === "elder" ? <ElderHome /> : <Family user={user} />}
      </main>
      <footer className="text-center text-sm text-slate-500 p-4 border-t">
        Not a medical device. Detects changes from a person's own routine; never diagnoses.
      </footer>
    </div>
  );
}
