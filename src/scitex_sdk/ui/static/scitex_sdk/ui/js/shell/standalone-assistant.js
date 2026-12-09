(() => {
  const { destinationUrl, streamUrl } = document.currentScript.dataset;
  const badge = document.getElementById("stx-shell-ai-model-badge");
  const input = document.getElementById("stx-shell-ai-input");
  const send = document.getElementById("stx-shell-ai-send");
  const messages = document.getElementById("stx-shell-ai-messages");
  if (!badge || !input || !send || !messages) return;

  let route;
  let history = [];
  let sending = false;

  async function loadDestination() {
    route = undefined;
    send.disabled = true;
    badge.textContent = "Checking AI destination…";
    try {
      const response = await fetch(destinationUrl, { cache: "no-store" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error);
      const { provider, model, api_base: endpoint } = data.destination;
      badge.textContent = `${provider} · ${model} · ${endpoint}`;
      route = data;
      send.disabled = false;
    } catch {
      badge.textContent = "AI destination unavailable. Check the app server configuration.";
    }
  }

  function addMessage(role, text) {
    messages.querySelector(".stx-shell-ai-empty")?.remove();
    const message = document.createElement("div");
    message.className = `stx-shell-ai-msg stx-shell-ai-msg--${role}`;
    message.style.whiteSpace = "pre-wrap";
    message.textContent = text;
    messages.append(message);
    return message;
  }

  async function submit() {
    const prompt = input.value.trim();
    if (!route || sending || !prompt) return;
    sending = true;
    send.disabled = true;
    try {
      const response = await fetch(streamUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": route.csrf_token,
        },
        body: JSON.stringify({ prompt, history, destination_id: route.destination.id }),
      });
      if (!response.ok) {
        const { error } = await response.json();
        if (response.status === 409 || response.status === 503) {
          history = [];
          await loadDestination();
        }
        throw new Error(error);
      }
      addMessage("user", prompt);
      input.value = "";
      const reply = addMessage("assistant", "");
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      let completed = false;
      try {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += value;
          const events = buffer.split("\n\n");
          buffer = events.pop();
          for (const event of events) {
            if (!event.startsWith("data: ")) continue;
            if (event === "data: [DONE]") continue;
            const data = JSON.parse(event.slice(6));
            if (data.type === "error") throw new Error(data.error);
            if (data.type === "done") completed = true;
            if (data.type === "chunk") reply.textContent += data.text;
          }
          messages.scrollTop = messages.scrollHeight;
        }
      } finally {
        await reader.cancel();
      }
      if (!completed) throw new Error("The AI response ended early.");
      history.push({ role: "user", content: prompt }, { role: "assistant", content: reply.textContent });
    } catch (error) {
      addMessage("error", error.message);
    } finally {
      sending = false;
      send.disabled = !route;
    }
  }

  send.type = "button";
  send.classList.add("stx-shell-ai-send--standalone");
  send.hidden = false;
  send.textContent = "Send";
  send.addEventListener("click", submit);
  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    void submit();
  });
  document.querySelector(".stx-shell-ai-new-chat")?.addEventListener("click", () => {
    if (sending) return;
    history = [];
    messages.replaceChildren();
    void loadDestination();
  });
  void loadDestination();
})();
