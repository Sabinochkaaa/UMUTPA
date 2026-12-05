"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/client";
import { ELDER } from "@/lib/i18n";
import type { Lang, PersonCard, TaskType } from "@/lib/types";

type Poll = {
  elderName: string;
  lang: Lang;
  now: { date: string; time: string; weekday: number };
  active: {
    eventId: string; type: TaskType; title: string; hint: string; phrase: string;
    audioUrl: string | null; speak: boolean; remindCount: number;
  } | null;
  doneToday: { title: string; at: string }[];
  next: { title: string; time: string } | null;
};

const POLL_MS = 10_000;

export default function ElderPage() {
  const code = String(useParams<{ code: string }>().code).toUpperCase();
  const base = `/api/f/${code}`;
  const [started, setStarted] = useState(false);
  const [data, setData] = useState<Poll | null>(null);
  const [offline, setOffline] = useState(false);
  const [thanks, setThanks] = useState(false);
  const [cards, setCards] = useState<PersonCard[] | null>(null);
  const [cardIndex, setCardIndex] = useState(0);
  const [aiOn, setAiOn] = useState(false);
  const [mic, setMic] = useState<"" | "rec" | "wait">("");
  const [answer, setAnswer] = useState<{ text: string; heard: string | null } | null>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const langRef = useRef<Lang>("ru");

  /**
   * Озвучка. Если у задачи есть готовый аудиофайл, играет его.
   * Иначе временно использует голос браузера: казахского голоса на многих
   * телефонах нет, поэтому позже аудио будет готовить сервер.
   */
  const say = useCallback((text: string, audioUrl?: string | null) => {
    try {
      window.speechSynthesis?.cancel();
      audioRef.current?.pause();
      if (audioUrl) {
        const a = new Audio(audioUrl);
        audioRef.current = a;
        a.play().catch(() => {});
        return;
      }
      if (!window.speechSynthesis) return;
      const u = new SpeechSynthesisUtterance(text);
      u.lang = ELDER[langRef.current].speech;
      u.rate = 0.85;
      window.speechSynthesis.speak(u);
    } catch {}
  }, []);

  const poll = useCallback(async () => {
    try {
      const d = await api<Poll>(`${base}/poll`);
      langRef.current = d.lang;
      setData(d);
      setOffline(false);
      if (d.active?.speak) say(d.active.phrase, d.active.audioUrl);
    } catch {
      setOffline(true);
    }
  }, [base, say]);

  useEffect(() => {
    if (!started) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => clearInterval(id);
  }, [started, poll]);

  useEffect(() => {
    api<{ enabled: boolean }>("/api/ai/status").then((r) => setAiOn(r.enabled), () => setAiOn(false));
  }, []);

  // Язык кнопки «Начать день» известен только после первого ответа сервера
  useEffect(() => {
    api<{ family: { lang: Lang } }>(base)
      .then((r) => {
        langRef.current = r.family.lang;
        setData((d) => d ?? ({ lang: r.family.lang } as Poll));
      })
      .catch(() => setOffline(true));
  }, [base]);

  const L = ELDER[data?.lang ?? "ru"];

  async function start() {
    setStarted(true);
    // пустая фраза по нажатию разрешает браузеру дальнейшую озвучку без нажатий
    say(" ");
    try {
      const nav = navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<unknown> } };
      await nav.wakeLock?.request("screen");
    } catch {}
  }

  async function act(action: "done" | "snooze") {
    if (!data?.active) return;
    try {
      await api(`${base}/events/${data.active.eventId}`, { method: "POST", body: JSON.stringify({ action }) });
      if (action === "done") {
        setThanks(true);
        say(L.thanks);
        setTimeout(() => setThanks(false), 2500);
      }
      await poll();
    } catch {
      setOffline(true);
    }
  }

  /**
   * Голосовой ответ: запись до 6 секунд, затем сервер распознаёт речь,
   * агент понимает намерение, а ответ строится по базе.
   */
  async function talk() {
    if (mic === "rec") {
      recRef.current?.stop();
      return;
    }
    if (mic) return;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setAnswer({ text: L.micDenied, heard: null });
      return;
    }
    const type = ["audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported?.(m)) ?? "";
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((tr) => tr.stop());
      setMic("wait");
      const blob = new Blob(chunks, { type: rec.mimeType || type || "audio/webm" });
      const fd = new FormData();
      fd.append("audio", blob, "speech");
      try {
        const res = await fetch(`${base}/voice`, { method: "POST", body: fd });
        const r = (await res.json()) as { answer?: string; answerAudioUrl?: string | null; heard?: string | null; error?: string };
        const text = r.answer ?? r.error ?? L.micDenied;
        setAnswer({ text, heard: r.heard ?? null });
        say(text, r.answerAudioUrl);
        setTimeout(() => setAnswer(null), 6000);
        await poll();
      } catch {
        setOffline(true);
      }
      setMic("");
    };
    recRef.current = rec;
    window.speechSynthesis?.cancel();
    audioRef.current?.pause();
    rec.start();
    setMic("rec");
    setTimeout(() => rec.state === "recording" && rec.stop(), 6000);
  }

  const micButton = aiOn ? (
    <button className={`mic ${mic === "rec" ? "on" : ""}`} onClick={talk} disabled={mic === "wait"}>
      {mic === "rec" ? L.listening : mic === "wait" ? L.thinking : `🎤 ${L.speak}`}
    </button>
  ) : null;

  async function openCards() {
    try {
      const r = await api<{ cards: PersonCard[] }>(`${base}/cards`);
      setCards(r.cards);
      setCardIndex(0);
      if (r.cards[0]) say(r.cards[0].phrase, r.cards[0].audioUrl);
    } catch {
      setOffline(true);
    }
  }

  if (!started) {
    return (
      <main className="elder">
        <div className="main">
          {offline && <div className="banner">{L.offline}</div>}
          <button className="big" onClick={start}>{L.start}</button>
          <p className="sub">{L.startHint}</p>
        </div>
      </main>
    );
  }

  if (cards) {
    const c = cards[cardIndex];
    return (
      <main className="elder">
        <button onClick={() => setCards(null)}>{L.back}</button>
        <div className="main">
          {c ? (
            <div className="who">
              <button
                className="ph"
                style={{ padding: 0, border: 0 }}
                onClick={() => say(c.phrase, c.audioUrl)}
                aria-label={L.repeat}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {c.photo ? <img src={c.photo} alt={c.name} /> : c.name.slice(0, 1)}
              </button>
              <div className="phrase">{c.name}</div>
              <div className="sub">{c.phrase}</div>
            </div>
          ) : (
            <p className="sub">—</p>
          )}
        </div>
        {cards.length > 1 && (
          <button
            className="big"
            onClick={() => {
              const n = (cardIndex + 1) % cards.length;
              setCardIndex(n);
              say(cards[n].phrase, cards[n].audioUrl);
            }}
          >
            {L.next}
          </button>
        )}
      </main>
    );
  }

  const active = data?.active ?? null;

  return (
    <main className="elder">
      <div className="clock">
        <span>{data?.now ? L.days[data.now.weekday] : ""}</span>
        <b>{data?.now?.time ?? ""}</b>
      </div>
      {offline && <div className="banner">{L.offline}</div>}

      <div className="main">
        {answer ? (
          <>
            <div className="phrase">{answer.text}</div>
            {answer.heard && <div className="heard">«{answer.heard}»</div>}
          </>
        ) : thanks ? (
          <div className="phrase">{L.thanks}</div>
        ) : active ? (
          <>
            <div className="phrase">{active.phrase}</div>
            <button className="big" onClick={() => act("done")}>{L.done}</button>
            <div className="pair">
              <button onClick={() => say(active.phrase, active.audioUrl)}>{L.repeat}</button>
              <button onClick={() => act("snooze")}>{L.later}</button>
            </div>
            {micButton}
          </>
        ) : (
          <>
            <div className="phrase">{L.nothing}</div>
            {data?.next && <div className="sub">{L.next}: {data.next.time}, {data.next.title}</div>}
          </>
        )}
      </div>

      {!active && data && data.doneToday?.length > 0 && (
        <div>
          <div className="sub">{L.doneToday}</div>
          <ul className="donelist">
            {data.doneToday.map((d, i) => (
              <li key={i}>✓ {d.title}: {d.at}</li>
            ))}
          </ul>
        </div>
      )}
      {!active && micButton}
      {!active && <button onClick={openCards}>{L.who}</button>}
    </main>
  );
}
