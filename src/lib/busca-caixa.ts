// The search popup (PDL-93), on every page but the calculators' and the 404 (Busca.astro).
// The header icon is a link to /busca/; this script opens the popup instead.
// The index is fetched once, on the first search, and searched here: what is
// typed goes into no request, address or storage. Edition text only ever
// becomes text nodes, and an address is built only from a validated edition id
// and item number (src/lib/busca.ts). The markup and every sentence but the
// result line are in Busca.astro.
import { buscar, buscarComeco, contarLetras, enderecoItem, lerIndice, type ItemBusca } from "./busca.ts";
import { CATEGORIAS, type Categoria } from "./categorias.ts";
import config from "../config/search.json";

const SVG = "http://www.w3.org/2000/svg";

function el(tag: string, classe: string, ...filhos: (Node | string)[]): HTMLElement {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  e.append(...filhos);
  return e;
}

// The badge of Categoria.astro.
function selo(c: Categoria): HTMLElement {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", CATEGORIAS[c].glifo);
  svg.append(path);
  return el("span", `cat cat-${c}`, svg, el("span", "cat-rotulo", CATEGORIAS[c].rotulo));
}

function linha(i: ItemBusca): HTMLElement {
  const a = document.createElement("a");
  a.href = enderecoItem(i);
  a.append(...(i.categoria ? [selo(i.categoria), " "] : []), el("span", "busca-titulo", i.titulo), " ", el("span", "meta", `${i.data} · ${i.fonte}`));
  return el("li", "", a);
}

const contagem = (total: number): string => {
  const n = total === 1 ? "1 item encontrado" : `${total} itens encontrados`;
  return total > config.maxResults ? `${n}; aqui estão os ${config.maxResults} primeiros.` : `${n}.`;
};

// The results for a last letter still being typed (buscarComeco).
const contagemComeco = (total: number, letra: string): string => {
  const n = total === 1 ? "1 item" : `${total} itens`;
  const com = `com palavras que começam com “${letra}”`;
  return total > config.maxResults ? `Mostrando os ${config.maxResults} primeiros de ${n} ${com}.` : `Mostrando ${n} ${com}.`;
};

export function montarBusca(): void {
  const caixa = document.querySelector<HTMLDialogElement>("dialog.busca");
  const campo = caixa?.querySelector("input");
  const estado = caixa?.querySelector<HTMLElement>(".busca-estado");
  const lista = caixa?.querySelector("ol");
  const categorias = caixa?.querySelector("nav");
  // Without <dialog> the icon stays a plain link to /busca/.
  if (!caixa || !campo || !estado || !lista || !categorias || typeof caixa.showModal !== "function") return;

  let indice: Promise<ItemBusca[]> | undefined;
  let vez = 0;

  const carregar = (): Promise<ItemBusca[]> => {
    if (indice) return indice;
    const limite = new AbortController();
    const relogio = setTimeout(() => limite.abort(), config.timeoutMs);
    indice = fetch(`/${config.index}`, { signal: limite.signal })
      .then((r) => {
        if (!r.ok) throw new Error(`search index: ${r.status}`);
        return r.json();
      })
      .then(lerIndice)
      .catch((e: unknown) => {
        indice = undefined; // the next keystroke tries again
        throw e;
      })
      .finally(() => clearTimeout(relogio));
    return indice;
  };

  const mostrar = (texto: string, itens: readonly ItemBusca[] = []): void => {
    estado.textContent = texto;
    lista.replaceChildren(...itens.slice(0, config.maxResults).map(linha));
    lista.hidden = itens.length === 0;
    categorias.hidden = itens.length > 0;
    lista.parentElement?.scrollTo(0, 0);
  };

  const procurar = async (): Promise<void> => {
    const minha = ++vez;
    const consulta = campo.value;
    const letras = contarLetras(consulta);
    if (letras < config.minCharacters) return mostrar(letras ? (estado.dataset["curta"] ?? "") : "");
    if (!indice) mostrar(estado.dataset["carregando"] ?? "");
    try {
      const itens = await carregar();
      // The reader has typed something else, or closed the popup, meanwhile.
      if (minha !== vez) return;
      const achados = buscar(itens, consulta);
      const comeco = buscarComeco(itens, consulta);
      if (comeco) return mostrar(contagemComeco(comeco.itens.length, comeco.letra), comeco.itens);
      mostrar(achados.length ? contagem(achados.length) : (estado.dataset["nada"] ?? ""), achados);
    } catch {
      if (minha === vez) mostrar(estado.dataset["erro"] ?? "");
    }
  };

  const abrir = (consulta = ""): void => {
    campo.value = consulta;
    if (!caixa.open) caixa.showModal();
    campo.focus();
    void procurar();
  };

  for (const a of document.querySelectorAll<HTMLElement>("[data-abre-busca]")) {
    a.hidden = false; // the button of /busca/, which needs this script
    a.addEventListener("click", (e) => {
      // A new tab or window is the reader's choice: leave the link alone.
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      abrir();
    });
  }

  campo.addEventListener("input", () => void procurar());
  caixa.querySelector(".busca-fechar")?.addEventListener("click", () => caixa.close());
  // A press and release on the faded page, not a selection dragged out of the field.
  let fora = false;
  caixa.addEventListener("pointerdown", (e) => (fora = e.target === caixa));
  caixa.addEventListener("click", (e) => {
    if (fora && e.target === caixa) caixa.close();
  });
  // An item of the page the reader is on: nothing loads, so the popup must go.
  let paraItem = false;
  lista.addEventListener("click", (e) => {
    const a = (e.target as Element).closest("a");
    if (a?.pathname !== location.pathname || e.ctrlKey || e.metaKey || e.shiftKey) return;
    paraItem = true;
    caixa.close();
    // close() gave the focus back to the icon; move it to the item, so the next
    // Tab reaches the item's first link (PDL-230). Leaving it to the jump is
    // not enough: Firefox then skips that link.
    const item = document.getElementById(a.hash.slice(1));
    if (!item) return;
    item.tabIndex = -1;
    // A ring around the whole item is for the keyboard only, whose click has no
    // pointer type (Firefox gives it a click count of 1, like a mouse).
    if ((e as PointerEvent).pointerType) item.style.outline = "none";
    item.addEventListener(
      "blur",
      () => {
        item.removeAttribute("tabindex");
        item.style.outline = "";
      },
      { once: true },
    );
    // A jump to the address already open would do the same after the focus.
    if (a.hash === location.hash) {
      e.preventDefault();
      item.scrollIntoView();
    }
    item.focus({ preventScroll: true });
  });
  caixa.addEventListener("close", () => {
    if (caixa.open) return; // the event comes late, and the reader has reopened it
    campo.value = "";
    void procurar();
    if (paraItem) return void (paraItem = false);
    // It opened by itself (below), so the browser has no focus to give back:
    // it is on the body, or still inside the closed popup (WebKit, Firefox).
    const foco = document.activeElement;
    if (foco === document.body || caixa.contains(foco)) document.querySelector<HTMLElement>(".lupa")?.focus({ preventScroll: true });
  });
  // Back from a result: the browser refills the field, so the search reopens.
  // /busca/ exists to search, so it opens there at once.
  addEventListener("pageshow", () => {
    if (!caixa.open && (campo.value || location.pathname === config.page)) abrir(campo.value);
  });
}
