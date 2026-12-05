"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, useUiLang } from "@/lib/client";
import { UI } from "@/lib/i18n";
import type { EventStatus, Family, PersonCard, Task, TaskType } from "@/lib/types";
import { LangSwitch } from "../../LangSwitch";
import { AgentIntake, AiBadge, AudioButton, CardVoice, RephraseButton, ReportSummary } from "./Agent";

type T = (typeof UI)["ru"];
type TaskRow = Task & { today: { eventId: string; status: EventStatus; at: string | null } | null };
type ReportItem = {
  eventId: string; title: string; type: TaskType; time: string; status: EventStatus;
  confirmedAt: string | null; confirmedBy: string | null; phoneOnline: boolean;
};
type Report = { days: { date: string; items: ReportItem[] }[]; totals: { done: number; missed: number } };
type Tab = "schedule" | "cards" | "report" | "settings";

const STATUS_CLASS: Record<EventStatus, string> = {
  pending: "idle", reminded: "warn", snoozed: "warn", done: "good", missed: "bad",
};

export default function FamilyPage() {
  const code = String(useParams<{ code: string }>().code).toUpperCase();
  const { lang, t, change } = useUiLang();
  const [family, setFamily] = useState<Family | null>(null);
  const [online, setOnline] = useState(false);
  const [missing, setMissing] = useState(false);
  const [tab, setTab] = useState<Tab>("schedule");
  const [tasks, setTasks] = useState<TaskRow[]>([]);
  const [cards, setCards] = useState<PersonCard[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [note, setNote] = useState("");
  const [aiOn, setAiOn] = useState<boolean | null>(null);
  const base = `/api/f/${code}`;

  useEffect(() => {
    api<{ enabled: boolean }>("/api/ai/status").then((r) => setAiOn(r.enabled), () => setAiOn(false));
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [f, tk, cd, rp] = await Promise.all([
        api<{ family: Family; phoneOnline: boolean }>(base),
        api<{ tasks: TaskRow[] }>(`${base}/tasks`),
        api<{ cards: PersonCard[] }>(`${base}/cards`),
        api<Report>(`${base}/report?days=7`),
      ]);
      setFamily(f.family);
      setOnline(f.phoneOnline);
      setTasks(tk.tasks);
      setCards(cd.cards);
      setReport(rp);
    } catch {
      setMissing(true);
    }
  }, [base]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refresh();
    const id = setInterval(refresh, 5000);
    return () => clearInterval(id);
  }, [refresh]);

  const flash = (text: string) => {
    setNote(text);
    setTimeout(() => setNote(""), 2500);
  };
  const run = async (fn: () => Promise<unknown>, okText?: string) => {
    try {
      await fn();
      if (okText) flash(okText);
      await refresh();
    } catch (e) {
      flash(e instanceof Error ? e.message : t.error);
    }
  };

  if (missing) {
    return (
      <main className="page">
        <p className="err">{t.notFound}</p>
        <Link href="/">{t.enter}</Link>
      </main>
    );
  }
  if (!family) return <main className="page muted">…</main>;

  const elderUrl = typeof window !== "undefined" ? `${window.location.origin}/e/${code}` : `/e/${code}`;
  const lastSeen = family.lastSeenAt
    ? new Date(family.lastSeenAt).toLocaleTimeString(lang === "kk" ? "kk-KZ" : "ru-RU", { hour: "2-digit", minute: "2-digit", timeZone: family.tz })
    : t.never;

  return (
    <main className="page">
      <div className="row between">
        <div className="row">
          <Link href="/" className="brand" style={{ textDecoration: "none", color: "inherit" }}>{t.appName}</Link>
          <span className="muted">{family.elderName}</span>
        </div>
        <LangSwitch lang={lang} onChange={change} />
      </div>

      <div className="panel">
        <div className="row between">
          <div className="row">
            <span className="muted small-text">{t.familyCode}</span>
            <span className="code">{code}</span>
          </div>
          <div className="row">
            <span className={`pill ${online ? "good" : "bad"}`}>{online ? t.phoneOn : t.phoneOff}</span>
            <span className="muted small-text">{t.lastSeen}: {lastSeen}</span>
            <AiBadge t={t} on={aiOn} />
          </div>
        </div>
        <div className="row">
          <a href={`/e/${code}`} target="_blank" rel="noreferrer">{t.elderLink}</a>
          <button
            className="small"
            onClick={() => navigator.clipboard.writeText(elderUrl).then(() => flash(t.copied), () => flash(t.error))}
          >
            {t.copy}
          </button>
          <span className="muted small-text">{t.elderLinkHint}</span>
        </div>
      </div>

      <div className="row between">
        <div className="tabs" role="tablist">
          {(["schedule", "cards", "report", "settings"] as Tab[]).map((k) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
              {{ schedule: t.tabSchedule, cards: t.tabCards, report: t.tabReport, settings: t.tabSettings }[k]}
            </button>
          ))}
        </div>
        <span className="muted small-text" role="status">{note}</span>
      </div>

      {tab === "schedule" && (
        <>
          <AgentIntake t={t} base={base} enabled={aiOn === true} onSaved={refresh} />
          <TaskForm t={t} onAdd={(b) => run(() => api(`${base}/tasks`, { method: "POST", body: JSON.stringify(b) }))} />
          <div className="panel">
            {tasks.length === 0 ? (
              <div className="row between">
                <span className="muted">{t.empty}</span>
                <button onClick={() => run(() => api(`${base}/seed`, { method: "POST" }))}>{t.seed}</button>
              </div>
            ) : (
              <div className="list">
                {tasks.map((task) => (
                  <div key={task.id} className={`item ${task.active ? "" : "off"}`}>
                    <div className="t">{task.time}</div>
                    <div>
                      <div className="row">
                        <span className="title">{task.title}</span>
                        <span className="muted small-text">{t[task.type]}</span>
                        {!task.active && <span className="muted small-text">({t.paused})</span>}
                        {task.today && (
                          <span className={`pill ${STATUS_CLASS[task.today.status]}`}>
                            {t[`st_${task.today.status}`]}
                            {task.today.at ? ` ${t.at} ${task.today.at}` : ""}
                          </span>
                        )}
                      </div>
                      <div className="muted small-text">«{task.phrase}»{!task.audioUrl && ` (${t.noAudio})`}</div>
                    </div>
                    <div className="actions">
                      <AudioButton url={task.audioUrl} label={t.listen} />
                      {aiOn && (
                        <button className="small" onClick={() => run(() => api(`${base}/tasks/${task.id}/audio`, { method: "POST" }))}>
                          {t.revoice}
                        </button>
                      )}
                      <button className="small" onClick={() => run(() => api(`${base}/tasks/${task.id}`, { method: "POST" }), t.sent)}>
                        {t.remindNow}
                      </button>
                      {task.today && task.today.status !== "done" && (
                        <button
                          className="small"
                          onClick={() =>
                            run(() =>
                              api(`${base}/events/${task.today!.eventId}`, {
                                method: "POST",
                                body: JSON.stringify({ action: "done", by: "relative" }),
                              })
                            )
                          }
                        >
                          {t.markDone}
                        </button>
                      )}
                      <button
                        className="small"
                        onClick={() =>
                          run(() => api(`${base}/tasks/${task.id}`, { method: "PATCH", body: JSON.stringify({ active: !task.active }) }))
                        }
                      >
                        {task.active ? t.pause : t.resume}
                      </button>
                      <button className="small danger" onClick={() => run(() => api(`${base}/tasks/${task.id}`, { method: "DELETE" }))}>
                        {t.del}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {tab === "cards" && (
        <>
          <CardForm t={t} onAdd={(b) => run(() => api(`${base}/cards`, { method: "POST", body: JSON.stringify(b) }))} />
          {cards.length === 0 ? (
            <p className="muted">{t.noCards}</p>
          ) : (
            <div className="cards">
              {cards.map((c) => (
                <div key={c.id} className="pcard">
                  <div className="ph">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    {c.photo ? <img src={c.photo} alt={c.name} /> : c.name.slice(0, 1)}
                  </div>
                  <div className="b">
                    <strong>{c.name}</strong>
                    <span className="muted small-text">{c.relation}</span>
                    <span className="small-text">«{c.phrase}»</span>
                    {c.voiceRecorded && <span className="pill good">{t.voiceOwn}</span>}
                    <AudioButton url={c.audioUrl} label={t.listen} />
                    <CardVoice t={t} base={base} cardId={c.id} onSaved={refresh} />
                    <button className="small danger" onClick={() => run(() => api(`${base}/cards/${c.id}`, { method: "DELETE" }))}>
                      {t.del}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {tab === "report" && report && (
        <div className="panel">
          <h2 style={{ fontSize: 18 }}>{t.reportTitle}</h2>
          <ReportSummary t={t} base={base} lang={lang} version={`${report.totals.done}-${report.totals.missed}`} />
          <div className="totals">
            <div><b style={{ color: "var(--good)" }}>{report.totals.done}</b>{t.done}</div>
            <div><b style={{ color: "var(--bad)" }}>{report.totals.missed}</b>{t.missed}</div>
          </div>
          <div>
            {report.days.map((d, i) => (
              <div key={d.date} className="day">
                <h3>{i === 0 ? `${t.today}, ` : ""}{d.date.split("-").reverse().join(".")}</h3>
                {d.items.length === 0 && <span className="muted small-text">{t.nothing}</span>}
                {d.items.map((it) => (
                  <div key={it.eventId} className="ev">
                    <span className="t">{it.time}</span>
                    <span>{it.title}</span>
                    <span className={`pill ${STATUS_CLASS[it.status]}`}>
                      {t[`st_${it.status}`]}
                      {it.confirmedAt ? ` ${t.at} ${it.confirmedAt}` : ""}
                    </span>
                    {it.confirmedBy === "relative" && <span className="muted small-text">{t.byRelative}</span>}
                    {it.status === "missed" && !it.phoneOnline && <span className="muted small-text">{t.phoneWasOff}</span>}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "settings" && (
        <>
          <Settings key={family.code} t={t} family={family} onSave={(b) => run(() => api(base, { method: "PATCH", body: JSON.stringify(b) }), t.saved)} />
          {aiOn && (
            <div className="panel">
              <RephraseButton t={t} base={base} onDone={refresh} />
            </div>
          )}
        </>
      )}
    </main>
  );
}

function TaskForm({ t, onAdd }: { t: T; onAdd: (b: Record<string, unknown>) => Promise<void> }) {
  const [type, setType] = useState<TaskType>("med");
  const [title, setTitle] = useState("");
  const [hint, setHint] = useState("");
  const [time, setTime] = useState("09:00");
  const [repeat, setRepeat] = useState("daily");
  const [date, setDate] = useState("");
  const [phrase, setPhrase] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    await onAdd({ type, title, hint, time, repeat, date, phrase });
    setTitle("");
    setHint("");
    setPhrase("");
  }

  return (
    <form className="panel" onSubmit={submit}>
      <h2 style={{ fontSize: 18 }}>{t.manualTitle}</h2>
      <div className="grid">
        <label className="f" htmlFor="tType">
          {t.type}
          <select id="tType" value={type} onChange={(e) => setType(e.target.value as TaskType)}>
            <option value="med">{t.med}</option>
            <option value="visit">{t.visit}</option>
            <option value="todo">{t.todo}</option>
          </select>
        </label>
        <label className="f" htmlFor="tTime">
          {t.time}
          <input id="tTime" type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
        </label>
        <label className="f" htmlFor="tRepeat">
          {t.repeat}
          <select id="tRepeat" value={repeat} onChange={(e) => setRepeat(e.target.value)}>
            <option value="daily">{t.daily}</option>
            <option value="once">{t.once}</option>
          </select>
        </label>
        {repeat === "once" && (
          <label className="f" htmlFor="tDate">
            {t.date}
            <input id="tDate" type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
          </label>
        )}
      </div>
      <label className="f" htmlFor="tTitle">
        {t.what}
        <input id="tTitle" value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t.whatPh} required maxLength={120} />
      </label>
      <label className="f" htmlFor="tHint">
        {t.hint}
        <input id="tHint" value={hint} onChange={(e) => setHint(e.target.value)} placeholder={t.hintPh} maxLength={200} />
      </label>
      <label className="f" htmlFor="tPhrase">
        {t.phrase}
        <input id="tPhrase" value={phrase} onChange={(e) => setPhrase(e.target.value)} maxLength={240} />
        <small>{t.phraseHint}</small>
      </label>
      <div><button className="primary">{t.add}</button></div>
    </form>
  );
}

/** Уменьшает фото до 480 пикселей, чтобы карточка быстро открывалась на телефоне. */
function shrink(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 480 / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * k);
      canvas.height = Math.round(img.height * k);
      canvas.getContext("2d")?.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(img.src);
      resolve(canvas.toDataURL("image/jpeg", 0.8));
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

function CardForm({ t, onAdd }: { t: T; onAdd: (b: Record<string, unknown>) => Promise<void> }) {
  const [name, setName] = useState("");
  const [relation, setRelation] = useState("");
  const [phrase, setPhrase] = useState("");
  const [photo, setPhoto] = useState<string | null>(null);
  const [fileKey, setFileKey] = useState(0);

  async function submit(e: FormEvent) {
    e.preventDefault();
    await onAdd({ name, relation, phrase, photo });
    setName("");
    setRelation("");
    setPhrase("");
    setPhoto(null);
    setFileKey((k) => k + 1);
  }

  return (
    <form className="panel" onSubmit={submit}>
      <h2 style={{ fontSize: 18 }}>{t.addCard}</h2>
      <div className="grid">
        <label className="f" htmlFor="cName">
          {t.name}
          <input id="cName" value={name} onChange={(e) => setName(e.target.value)} required maxLength={60} />
        </label>
        <label className="f" htmlFor="cRel">
          {t.relation}
          <input id="cRel" value={relation} onChange={(e) => setRelation(e.target.value)} placeholder={t.relationPh} required maxLength={60} />
        </label>
        <label className="f" htmlFor="cPhoto">
          {t.photo}
          <input
            id="cPhoto"
            key={fileKey}
            type="file"
            accept="image/*"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              setPhoto(f ? await shrink(f).catch(() => null) : null);
            }}
          />
        </label>
      </div>
      <label className="f" htmlFor="cPhrase">
        {t.cardPhrase}
        <input id="cPhrase" value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder={t.cardPhrasePh} maxLength={200} />
      </label>
      <div><button className="primary">{t.add}</button></div>
    </form>
  );
}

function Settings({ t, family, onSave }: { t: T; family: Family; onSave: (b: Record<string, unknown>) => Promise<void> }) {
  const [elderName, setElderName] = useState(family.elderName);
  const [lang, setLang] = useState(family.lang);
  const [notes, setNotes] = useState(family.notes);
  const [demoMode, setDemoMode] = useState(family.demoMode);
  const [missUrgentMin, setU] = useState(family.missUrgentMin);
  const [missNormalMin, setN] = useState(family.missNormalMin);

  return (
    <form
      className="panel"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ elderName, lang, notes, demoMode, missUrgentMin, missNormalMin });
      }}
    >
      <div className="grid">
        <label className="f" htmlFor="sName">
          {t.elderName}
          <input id="sName" value={elderName} onChange={(e) => setElderName(e.target.value)} required maxLength={60} />
        </label>
        <label className="f" htmlFor="sLang">
          {t.elderLang}
          <select id="sLang" value={lang} onChange={(e) => setLang(e.target.value as Family["lang"])}>
            <option value="kk">Қазақша</option>
            <option value="ru">Русский</option>
            <option value="tr">Türkçe</option>
            <option value="en">English</option>
          </select>
        </label>
        <label className="f" htmlFor="sU">
          {t.missUrgent}
          <input id="sU" type="number" min={1} max={720} value={missUrgentMin} onChange={(e) => setU(Number(e.target.value))} />
        </label>
        <label className="f" htmlFor="sN">
          {t.missNormal}
          <input id="sN" type="number" min={1} max={720} value={missNormalMin} onChange={(e) => setN(Number(e.target.value))} />
        </label>
      </div>
      <label className="f" htmlFor="sNotes">
        {t.notes}
        <textarea id="sNotes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder={t.notesPh} maxLength={500} />
      </label>
      <label className="check" htmlFor="sDemo">
        <input id="sDemo" type="checkbox" checked={demoMode} onChange={(e) => setDemoMode(e.target.checked)} />
        <span><strong>{t.demoMode}</strong> <span className="muted small-text">{t.demoHint}</span></span>
      </label>
      <div><button className="primary">{t.save}</button></div>
    </form>
  );
}
