"use client";

import { useEffect, useState } from "react";
import { UI, type UiLang } from "./i18n";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    cache: "no-store",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error((data as { error?: string }).error || "Ошибка сервера");
  return data as T;
}

/** Язык кабинета родственника: казахский или русский, запоминается в браузере. */
export function useUiLang() {
  const [lang, setLang] = useState<UiLang>("ru");
  useEffect(() => {
    try {
      const saved = localStorage.getItem("umutpa-ui");
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (saved === "kk" || saved === "ru") setLang(saved);
    } catch {}
  }, []);
  const change = (l: UiLang) => {
    setLang(l);
    try {
      localStorage.setItem("umutpa-ui", l);
    } catch {}
  };
  return { lang, t: UI[lang], change };
}
