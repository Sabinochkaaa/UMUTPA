"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, useUiLang } from "@/lib/client";
import type { Family } from "@/lib/types";
import { LangSwitch } from "./LangSwitch";

export default function Home() {
  const router = useRouter();
  const { lang, t, change } = useUiLang();
  const [elderName, setElderName] = useState("");
  const [elderLang, setElderLang] = useState("kk");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function create(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      const { family } = await api<{ family: Family }>("/api/families", {
        method: "POST",
        body: JSON.stringify({ elderName, lang: elderLang, tz }),
      });
      router.push(`/f/${family.code}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : t.error);
      setBusy(false);
    }
  }

  async function enter(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const c = code.trim().toUpperCase();
    try {
      await api(`/api/f/${encodeURIComponent(c)}`);
      router.push(`/f/${c}`);
    } catch {
      setError(t.notFound);
      setBusy(false);
    }
  }

  return (
    <main className="page">
      <div className="row between">
        <div className="brand">{t.appName}</div>
        <LangSwitch lang={lang} onChange={change} />
      </div>
      <div>
        <h1 style={{ fontSize: 26, marginBottom: 8 }}>{t.tagline}</h1>
        <p className="lead">{t.landingLead}</p>
      </div>
      <div className="two">
        <form className="panel" onSubmit={create}>
          <h2 style={{ fontSize: 18 }}>{t.createTitle}</h2>
          <label className="f" htmlFor="elderName">
            {t.elderName}
            <input id="elderName" value={elderName} onChange={(e) => setElderName(e.target.value)} placeholder={t.elderNamePh} required maxLength={60} />
          </label>
          <label className="f" htmlFor="elderLang">
            {t.elderLang}
            <select id="elderLang" value={elderLang} onChange={(e) => setElderLang(e.target.value)}>
              <option value="kk">Қазақша</option>
              <option value="ru">Русский</option>
              <option value="tr">Türkçe</option>
              <option value="en">English</option>
            </select>
          </label>
          <button className="primary" disabled={busy}>{t.create}</button>
        </form>
        <form className="panel" onSubmit={enter}>
          <h2 style={{ fontSize: 18 }}>{t.enterTitle}</h2>
          <label className="f" htmlFor="code">
            {t.code}
            <input id="code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="ABC234" required maxLength={12} autoCapitalize="characters" />
          </label>
          <button disabled={busy}>{t.enter}</button>
        </form>
      </div>
      {error && <p className="err" role="alert">{error}</p>}
    </main>
  );
}
