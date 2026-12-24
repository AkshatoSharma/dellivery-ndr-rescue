// Refresh the live parts of the page without touching what the desk is typing.
const PARTS = ["queue-list", "tabs", "log", "facts", "timeline", "who"];
const log = document.getElementById("log");
const toBottom = () => { if (log) log.scrollTop = log.scrollHeight; };
toBottom();

setInterval(async () => {
  if (document.hidden) return;
  const response = await fetch(location.href).catch(() => null);
  if (!response || !response.ok || response.redirected) return;
  const fresh = new DOMParser().parseFromString(await response.text(), "text/html");
  for (const id of PARTS) {
    const now = document.getElementById(id), next = fresh.getElementById(id);
    if (!now || !next || now.innerHTML === next.innerHTML) continue;
    now.replaceChildren(...next.childNodes);
    if (id === "log") toBottom();
  }
}, 4000);

document.addEventListener("click", (event) => {
  const opener = event.target.closest("[data-open]");
  if (opener) document.getElementById(opener.dataset.open).showModal();
  if (event.target.closest("[data-close]")) event.target.closest("dialog").close();
  const quick = event.target.closest("[data-quick]");
  if (quick) {
    const box = document.getElementById("reply");
    box.value = quick.dataset.quick;
    box.focus();
  }
});
