// The WhatsApp link of the share row (PDL-162). Pure: no Astro or JSON imports,
// so tests/share.test.mjs runs it under plain Node.

// The documented form for a message with no number: WhatsApp opens with the
// text written and the reader picks who gets it. `titulo` is AI text: mark its
// doses first (§4, marcarDoses, which also drops what cannot be encoded).
export function linkWhatsApp(titulo: string, endereco: string): string {
  return `https://wa.me/?text=${encodeURIComponent(`${titulo}\n${endereco}`)}`;
}
