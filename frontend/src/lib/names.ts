/** Capitalize the first letter of each name part without changing intentional inner capitals. */
export function capitalizeName(value: string): string {
  return value.trim().replace(/(^|[\s'’\-])\p{L}/gu, (part) => part.toLocaleUpperCase());
}
