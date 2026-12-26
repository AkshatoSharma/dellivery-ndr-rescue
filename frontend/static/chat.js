const log = document.getElementById("log"), form = document.getElementById("composer");
const box = document.getElementById("text"), replies = document.getElementById("replies"), send = form?.querySelector("button");
const url = document.body.dataset.url;
let last = 0, busy = false;

function bubble(message) {
  const div = document.createElement("div");
  div.className = message.sender === "customer" ? "b me" : "b";
  if (message.sender === "desk") {
    const who = document.createElement("b");
    who.textContent = "Support team";
    div.append(who);
  }
  const time = document.createElement("time");
  time.textContent = message.time;
  div.append(message.text, time);
  return div;
}

function show(data) {
  document.querySelectorAll(".pending").forEach((node) => node.remove());
  for (const message of data.messages) {
    if (message.id <= last) continue;
    log.append(bubble(message));
    last = message.id;
  }
  if (data.online) document.getElementById("pay").textContent = "to pay online";
  replies.replaceChildren(...data.buttons.map((text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.onclick = () => submit(text);
    return button;
  }));
  log.scrollTop = log.scrollHeight;
}

function pending(node) {
  node.classList.add("pending");
  log.append(node);
  log.scrollTop = log.scrollHeight;
}

async function submit(text) {
  if (busy || !text.trim()) return;
  busy = send.disabled = true;
  box.value = "";
  replies.replaceChildren();
  pending(bubble({ sender: "customer", text, time: "" }));
  const typing = document.createElement("div");
  typing.className = "b typing";
  typing.setAttribute("aria-label", "Typing");
  typing.append(...[1, 2, 3].map(() => document.createElement("i")));
  pending(typing);
  try {
    const response = await fetch(url, { method: "POST", body: new URLSearchParams({ text, after: last }) });
    if (!response.ok) throw new Error((await response.json()).detail);
    show(await response.json());
  } catch (error) {
    document.querySelectorAll(".pending").forEach((node) => node.remove());
    box.value = text;
    const note = document.createElement("div");
    note.className = "pill";
    note.textContent = typeof error.message === "string" && error.message.startsWith("Too many") ? error.message : "Not sent. Please check your internet and try again.";
    log.append(note);
  }
  busy = send.disabled = false;
  box.focus();
}

async function refresh() {
  if (busy || document.hidden) return;
  const response = await fetch(`${url}?after=${last}`).catch(() => null);
  if (!response || !response.ok || busy) return;
  const data = await response.json();
  if (data.messages.length || !replies.children.length) show(data);
}

form?.addEventListener("submit", (event) => { event.preventDefault(); submit(box.value); });
refresh();
setInterval(refresh, 2500);
