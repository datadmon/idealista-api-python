// Saves the search you have open on idealista.com, idealista.it or idealista.pt as JSON. No key, no program to install.
// Open the results page, press F12, choose "Console", paste all of this, press Enter. It reads one page every four seconds.
// A search shows at most 1,800 results. For more, put a price range into the search and run it once per range.
(async () => {
  const homes = new Map();
  const digits = text => Number((text || "").replace(/\D/g, "")) || null;
  let page = document;
  while (true) {
    for (const card of page.querySelectorAll("article.item[data-element-id]")) {
      const link = card.querySelector("a.item-link");
      if (!link) continue;                                    // an advert for a new development, not a result
      const details = [...card.querySelectorAll(".item-detail")].map(d => d.textContent.trim());
      const size = details.map(d => d.match(/^([\d.,]+)\s*m²/)).find(Boolean);
      const price = digits(card.querySelector(".item-price")?.textContent);
      const areaSqm = size ? digits(size[1]) : null;
      homes.set(card.dataset.elementId, {
        listingId: card.dataset.elementId,
        title: (link.title || link.textContent).trim(),
        price,
        previousPrice: digits(card.querySelector(".pricedown_price")?.textContent),
        areaSqm,
        pricePerSqm: price && areaSqm ? Math.round(price / areaSqm) : null,
        details: details.join(" | "),
        url: new URL(link.getAttribute("href"), location.origin).href,
      });
    }
    const next = page.querySelector(".pagination .next a");
    if (!next) break;
    await new Promise(done => setTimeout(done, 4000));
    const answer = await fetch(next.getAttribute("href"));
    if (!answer.ok) { console.log("stopped at", next.getAttribute("href"), "HTTP", answer.status); break; }
    page = new DOMParser().parseFromString(await answer.text(), "text/html");
  }
  // The number in the page title and the number saved should be the same, give or take an advert that came or went.
  console.log(document.querySelector("h1")?.textContent.trim(), "| saved:", homes.size);
  const file = new Blob([JSON.stringify([...homes.values()], null, 1)], { type: "application/json" });
  Object.assign(document.createElement("a"), { href: URL.createObjectURL(file), download: "homes.json" }).click();
  globalThis.homes = [...homes.values()];                     // also in the console, as `homes`
})();
