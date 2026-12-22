// The card already shows its number, so a title that starts with the same one says it twice.
// Stored titles are left as they are.
export function shownTitle(title, position) {
  const found = title.match(/^unit\s+(\d+)\s*:\s*(?=\S)/i)
  return found && Number(found[1]) === position ? title.slice(found[0].length) : title
}
