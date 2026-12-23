// @ts-check
// "Compartilhar" and "Copiar link" on each item of a published edition
// (PDL-162, ADR-0008). The title and the address come from the page's markup,
// never from the address bar, so a parameter there is not passed on.
for (const row of document.querySelectorAll(".compartilhar")) {
  const title = row.getAttribute("data-titulo") ?? "";
  const url = row.getAttribute("data-endereco") ?? "";
  const status = row.querySelector("[role=status]");

  /** @param {string} text */
  const say = (text) => {
    if (status) status.textContent = text;
  };

  /**
   * Shows a button and runs `act` on each click.
   * @param {string} name
   * @param {() => Promise<void>} act
   */
  const enable = (name, act) => {
    const button = row.querySelector(`[data-acao=${name}]`);
    if (!(button instanceof HTMLButtonElement)) return;
    button.hidden = false;
    button.addEventListener("click", () => {
      say("");
      void act();
    });
  };

  // canShare is newer than share: without it, share alone is enough.
  if ("share" in navigator && (navigator.canShare?.({ title, url }) ?? true)) {
    enable("compartilhar", async () => {
      try {
        await navigator.share({ title, url });
      } catch (e) {
        // The reader closed the sheet, or it is still open.
        if (e instanceof DOMException && /^(Abort|InvalidState)Error$/.test(e.name)) return;
        say("Não foi possível abrir o compartilhamento. Copie o link.");
      }
    });
  }
  enable("copiar", async () => {
    try {
      await navigator.clipboard.writeText(url);
      say("Link copiado.");
    } catch {
      say(`Não foi possível copiar. O endereço é ${url}`);
    }
  });
}
