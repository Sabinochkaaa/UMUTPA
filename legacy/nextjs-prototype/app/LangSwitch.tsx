"use client";

import type { UiLang } from "@/lib/i18n";

export function LangSwitch({ lang, onChange }: { lang: UiLang; onChange: (l: UiLang) => void }) {
  return (
    <div className="tabs" role="group" aria-label="Тіл / Язык">
      <button className="small" aria-pressed={lang === "kk"} onClick={() => onChange("kk")}>
        Қазақша
      </button>
      <button className="small" aria-pressed={lang === "ru"} onClick={() => onChange("ru")}>
        Русский
      </button>
    </div>
  );
}
