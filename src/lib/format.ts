// Dates in the frontmatter are calendar days parsed at UTC midnight; format
// them in UTC so a reader west of Greenwich never sees the previous day.
export function formatarData(data: Date): string {
  return data.toLocaleDateString("pt-BR", { timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric" });
}

// Weekday of a calendar day, in UTC like formatarData: "segunda-feira".
export function formatarDiaSemana(data: Date): string {
  return data.toLocaleDateString("pt-BR", { timeZone: "UTC", weekday: "long" });
}

// An item link is rendered only for https (F2-01 later rejects anything else).
export function linkSeguro(url: string): string | undefined {
  return url.startsWith("https://") ? url : undefined;
}
