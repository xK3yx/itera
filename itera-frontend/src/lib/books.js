// Open Library titles can end in an edition ("…, 2nd edition"), which says nothing about what to read.
const WORD = String.raw`(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|new|revised|updated|expanded|anniversary|and|&)`
const EDITION = String.raw`(?:${WORD}[\s-]+)*(?:edition|ed\.|edn\.?)`
// Only after punctuation or a bracket, or with a number: "The First Edition" is a title.
const TRAILING = new RegExp(
  String.raw`(?:\s*[,:;]\s*|\s+[-–—]\s+|\s*[([]\s*)${EDITION}\s*[)\]]?\s*$|\s+\d+(?:st|nd|rd|th)\s+(?:edition|ed\.|edn\.?)\s*$`,
  'i',
)

export const bookTitle = (title) => title.replace(TRAILING, '') || title
