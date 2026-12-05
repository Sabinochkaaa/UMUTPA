/**
 * Точка входа ИИ-части для сайта, бота и серверной проверки.
 * Подробности и примеры: docs/AI.md.
 */
export { aiEnabled, MODELS } from "./client";
export { intake, type Draft, type DraftTask } from "./intake";
export { makePhrase, understandReply, answerText, type Intent } from "./reminder";
export { summarize, findPatterns, type Pattern, type ReportDay } from "./report";
export { synthesize, transcribe } from "./voice";
export { prepareTask, prepareCard } from "./prepare";
