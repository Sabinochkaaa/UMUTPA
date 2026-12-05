"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/client";
import type { UI } from "@/lib/i18n";
import type { DraftTask } from "@/lib/ai/intake";

/**
 * ИИ-части кабинета родственника. Вынесены в отдельный файл,
 * чтобы правки дизайна страницы и логика агентов не мешали друг другу.
 */
type T = (typeof UI)["ru"];

export function AiBadge({ t, on }: { t: T; on: boolean | null }) {
  if (on === null) return null;
  return <span className={`pill ${on ? "good" : "idle"}`}>{on ? t.aiOn : t.aiOff}</span>;
}

/** Плеер одной кнопкой: для озвучки задачи и карточки. */
export function AudioButton({ url, label }: { url: string | null; label: string }) {
  const ref = useRef<HTMLAudioElement | null>(null);
  if (!url) return null;
  return (
    <button
      type="button"
      className="small"
      onClick={() => {
        ref.current?.pause();
        ref.current = new Audio(url);
        ref.current.play().catch(() => {});
      }}
    >
      ▶ {label}
    </button>
  );
}

function fileToDataUrl(file: File, max = 1600): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * k);
      canvas.height = Math.round(img.height * k);
      canvas.getContext("2d")?.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(img.src);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

type Draft = { tasks: DraftTask[]; question: string | null; reply: string };

/** Агент-приёмщик: свободный текст или фото → черновик → проверка → подтверждение. */
export function AgentIntake({ t, base, enabled, onSaved }: { t: T; base: string; enabled: boolean; onSaved: () => void }) {
  const [text, setText] = useState("");
  const [image, setImage] = useState<string | null>(null);
  const [fileKey, setFileKey] = useState(0);
  const [busy, setBusy] = useState<"" | "parse" | "save">("");
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);

  async function parse(e: FormEvent) {
    e.preventDefault();
    setBusy("parse");
    setError("");
    setDraft(null);
    try {
      const r = await api<{ draft: Draft }>(`${base}/agent/intake`, { method: "POST", body: JSON.stringify({ text, image }) });
      setDraft(r.draft);
    } catch (err) {
      setError(err instanceof Error ? err.message : t.error);
    }
    setBusy("");
  }

  async function confirm() {
    if (!draft) return;
    setBusy("save");
    setError("");
    try {
      await api(`${base}/agent/intake/confirm`, { method: "POST", body: JSON.stringify({ tasks: draft.tasks }) });
      setDraft(null);
      setText("");
      setImage(null);
      setFileKey((k) => k + 1);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : t.error);
    }
    setBusy("");
  }

  const edit = (i: number, patch: Partial<DraftTask>) =>
    setDraft((d) => d && { ...d, tasks: d.tasks.map((x, j) => (j === i ? { ...x, ...patch, uncertain: x.uncertain.filter((f) => !(f in patch)) } : x)) });

  return (
    <div className="panel">
      <h2 style={{ fontSize: 18 }}>{t.aiTitle}</h2>
      {!enabled ? (
        <p className="muted small-text">{t.aiOff}</p>
      ) : (
        <form onSubmit={parse} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <p className="muted small-text">{t.aiHint}</p>
          <label className="f" htmlFor="aiText">
            <textarea id="aiText" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={t.aiPh} maxLength={2000} />
          </label>
          <div className="row">
            <label className="f" htmlFor="aiPhoto" style={{ flex: "1 1 220px" }}>
              {t.aiPhoto}
              <input
                id="aiPhoto"
                key={fileKey}
                type="file"
                accept="image/*"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  setImage(f ? await fileToDataUrl(f).catch(() => null) : null);
                }}
              />
            </label>
            <button className="primary" disabled={busy !== "" || (!text.trim() && !image)}>{t.aiParse}</button>
          </div>
        </form>
      )}
      {busy === "parse" && <p className="muted" role="status">{t.aiParsing}</p>}
      {error && <p className="err" role="alert">{error}</p>}

      {draft && (
        <div className="draft">
          {draft.reply && <p>{draft.reply}</p>}
          {draft.question && <p className="err">{draft.question}</p>}
          {draft.tasks.length > 0 && (
            <>
              <h3 style={{ fontSize: 16 }}>{t.draftTitle}</h3>
              {draft.tasks.map((d, i) => {
                const unsure = (f: string) => (d.uncertain.includes(f as DraftTask["uncertain"][number]) ? "unsure" : "");
                return (
                  <div key={i} className="draft-row">
                    <div className="grid">
                      <label className={`f ${unsure("title")}`}>
                        {t.what}
                        <input value={d.title} onChange={(e) => edit(i, { title: e.target.value })} maxLength={120} />
                      </label>
                      <label className={`f ${unsure("time")}`}>
                        {t.time}
                        <input type="time" value={d.time} onChange={(e) => edit(i, { time: e.target.value })} />
                      </label>
                      <label className={`f ${unsure("repeat")}`}>
                        {t.repeat}
                        <select value={d.repeat} onChange={(e) => edit(i, { repeat: e.target.value as DraftTask["repeat"] })}>
                          <option value="daily">{t.daily}</option>
                          <option value="once">{t.once}</option>
                        </select>
                      </label>
                      {d.repeat === "once" && (
                        <label className={`f ${unsure("date")}`}>
                          {t.date}
                          <input type="date" value={d.date ?? ""} onChange={(e) => edit(i, { date: e.target.value })} />
                        </label>
                      )}
                      <label className="f">
                        {t.type}
                        <select value={d.type} onChange={(e) => edit(i, { type: e.target.value as DraftTask["type"] })}>
                          <option value="med">{t.med}</option>
                          <option value="visit">{t.visit}</option>
                          <option value="todo">{t.todo}</option>
                        </select>
                      </label>
                    </div>
                    <label className="f">
                      {t.phrase}
                      <input value={d.phrase} onChange={(e) => edit(i, { phrase: e.target.value })} maxLength={240} />
                    </label>
                    <div className="row between">
                      {d.uncertain.length > 0 ? <span className="pill warn">{t.draftCheck}</span> : <span />}
                      <button
                        type="button"
                        className="small danger"
                        onClick={() => setDraft((x) => x && { ...x, tasks: x.tasks.filter((_, j) => j !== i) })}
                      >
                        {t.removeRow}
                      </button>
                    </div>
                  </div>
                );
              })}
              <div className="row">
                <button className="primary" onClick={confirm} disabled={busy !== "" || draft.tasks.length === 0}>{t.confirm}</button>
                <button onClick={() => setDraft(null)} disabled={busy !== ""}>{t.cancel}</button>
                {busy === "save" && <span className="muted" role="status">{t.saving}</span>}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/** Вывод агента-отчётчика. Запрашивается при открытии вкладки, а не при каждом обновлении. */
export function ReportSummary({ t, base, lang, version }: { t: T; base: string; lang: "kk" | "ru"; version: string }) {
  const [state, setState] = useState<{ summary: string; ai: boolean } | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let alive = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    api<{ summary: string; ai: boolean }>(`${base}/report/summary?lang=${lang}`)
      .then((r) => alive && setState(r))
      .catch(() => alive && setState(null))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [base, lang, version]);

  return (
    <div className="summary">
      <strong>{t.summaryTitle}</strong>
      {loading && !state ? <p className="muted">{t.summaryLoading}</p> : state && <p>{state.summary}</p>}
      {state && !state.ai && <span className="muted small-text">{t.summaryTemplate}</span>}
    </div>
  );
}

/** Голос близкого: загрузка записи (на телефоне откроется диктофон). */
export function CardVoice({ t, base, cardId, onSaved }: { t: T; base: string; cardId: string; onSaved: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <label className="f small-text">
      {t.recordVoice}
      <input
        type="file"
        accept="audio/*"
        capture
        disabled={busy}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          setBusy(true);
          setErr("");
          const fd = new FormData();
          fd.append("audio", f);
          const res = await fetch(`${base}/cards/${cardId}/voice`, { method: "POST", body: fd }).catch(() => null);
          if (!res?.ok) setErr(((await res?.json().catch(() => null)) as { error?: string } | null)?.error ?? t.error);
          else onSaved();
          setBusy(false);
        }}
      />
      {err && <span className="err">{err}</span>}
    </label>
  );
}

export function RephraseButton({ t, base, onDone }: { t: T; base: string; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="row">
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          await api(`${base}/agent/rephrase`, { method: "POST" }).catch(() => {});
          setBusy(false);
          onDone();
        }}
      >
        {busy ? t.rephrasing : t.rephrase}
      </button>
      <span className="muted small-text">{t.rephraseHint}</span>
    </div>
  );
}
