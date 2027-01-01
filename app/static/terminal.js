// A terminal in a failed machine that was kept. Each command is one request.

const node = (kind, text, name = "") => Object.assign(document.createElement(kind), { textContent: text, className: name });
const $ = (id) => document.getElementById(id);

export class Terminal {
  /** What a failed machine said is shown again with `seen`, once it is gone: {title: output}.
   *  `send` asks the app to run a command: {run, world, command, folder} gives {output, code, folder}. */
  constructor(send) {
    Object.assign(this, { send, at: null, folder: "/", said: [], busy: false });
    $("leave").addEventListener("click", () => this.close());
    $("terminal").addEventListener("keydown", (event) => { if (event.key === "Escape") this.close(); });
    $("command").addEventListener("keydown", (event) => this.recall(event));
    $("command").addEventListener("submit", (event) => {
      event.preventDefault();
      const field = event.target.elements.command, { value } = field;
      field.value = "";
      if (value.trim()) this.run(value);
    });
  }

  open(run, world, where, look, seen) {
    this.at = { run, world }; this.seen = seen; this.folder = "/"; this.past = [];
    $("where").textContent = `Inside the failed machine${where ? ` on ${where}` : ""}`;
    $("look").replaceChildren(...Object.entries(look).map(([title, command]) => {
      const button = node("button", title); button.type = "button";
      button.addEventListener("click", () => this.run(command, title)); return button;
    }));
    $("truth").textContent = seen ? "Recorded when it failed. This machine no longer runs." : "It failed, and it still runs. Nothing here is a recording.";
    $("command").hidden = $("look").hidden = Boolean(seen);
    $("screen").replaceChildren();
    $("terminal").hidden = false;
    this.prompt();
    if (!seen) return $("command").elements.command.focus();
    for (const [title, command] of Object.entries(look)) if (title in seen) this.run(command, title);
  }

  close() { this.at = null; $("terminal").hidden = true; $("enter").focus(); }

  prompt() { $("folder").textContent = `${this.folder} #`; }

  /** With a title, the command stands behind a question in plain words. */
  async run(command, title) {
    if (this.busy || !this.at) return;
    this.busy = true;
    const { at } = this, screen = $("screen");
    if (!title) this.past.push(command);
    screen.append(node("p", title ?? `${this.folder} # ${command}`, title ? "question" : "typed"));
    try {
      const { output, code, folder } = this.seen
        ? { output: this.seen[title] ?? "This was not recorded.", code: 0, folder: "/" } : await this.send({ ...at, command, folder: this.folder });
      if (this.at !== at) return;
      screen.append(node("pre", output.trimEnd() || (code ? "" : "(nothing was written)")));
      if (code) screen.append(node("p", code === 137 ? "Ended after 10 seconds" : `Ended with code ${code}`, "code"));
      this.folder = folder;
    } catch (error) {
      screen.append(node("p", error.message, "code"));
    } finally {
      this.busy = false;
      this.prompt();
      screen.scrollTop = screen.scrollHeight;
    }
  }

  /** Arrow up and down bring back what was typed before. */
  recall(event) {
    const by = { ArrowUp: -1, ArrowDown: 1 }[event.key];
    if (!by || !this.past.length) return;
    event.preventDefault();
    const now = this.past.indexOf(event.target.value), last = this.past.length;
    const next = Math.max(0, Math.min(last, (now < 0 ? last : now) + by));
    event.target.value = this.past[next] ?? "";
  }
}
