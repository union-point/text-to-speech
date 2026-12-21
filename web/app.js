const $ = id => document.getElementById(id);
const form = document.querySelector("form");
const audio = document.querySelector("audio");
const text = $("text");
const language = $("language");
const voice = $("voice");
const play = $("play");
const seek = $("seek");
const download = $("download");
const statusLine = $("status");
const languages = JSON.parse($("languages").textContent);

for (const [code, info] of Object.entries(languages)) {
  language.add(new Option(info.name, code));
}

// Mirror the server's script counts locally, without sending drafts to the server.
function detectLanguage() {
  let best = -1;
  let selected;
  for (const [code, info] of Object.entries(languages)) {
    const count = text.value.match(new RegExp(info.letters, "g"))?.length ?? 0;
    if (count > best) {
      best = count;
      selected = code;
    }
  }
  return selected;
}

function updateEditor() {
  const count = Array.from(text.value).length;
  $("count").textContent = count.toLocaleString() + (count === 1 ? " character" : " characters");
  statusLine.textContent = "";
  const auto = language.value === "auto";
  const code = auto ? detectLanguage() : language.value;
  const info = languages[code];
  language.options[0].text = auto && count ? "Auto (" + code.toUpperCase() + ")" : "Auto-detect";
  if (voice.dataset.language !== code) {
    voice.replaceChildren(...info.voices.map(name => new Option(name, name)));
    voice.dataset.language = code;
  }
}

text.oninput = language.onchange = updateEditor;
updateEditor();

$("paste").onclick = async () => {
  try {
    const clipboard = await navigator.clipboard.readText();
    text.setRangeText(clipboard, text.selectionStart, text.selectionEnd, "end");
    updateEditor();
  } catch {
    statusLine.textContent = "Clipboard unavailable. Paste directly into the text box.";
  }
  text.focus();
};

function time(seconds) {
  return Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2, "0");
}

audio.onloadedmetadata = () => {
  seek.max = audio.duration;
  $("duration").textContent = time(audio.duration);
  seek.disabled = false;
};
audio.ontimeupdate = () => {
  seek.value = audio.currentTime;
  $("elapsed").textContent = time(audio.currentTime);
};
seek.oninput = () => { audio.currentTime = seek.valueAsNumber; };

audio.onplay = audio.onpause = () => {
  play.setAttribute("aria-label", audio.paused ? "Play" : "Pause");
  play.querySelector("path").setAttribute("d", audio.paused
    ? "M7 4v16l13-8Z" : "M6 5h3v14H6ZM15 5h3v14h-3Z");
};

async function startPlayback() {
  try {
    await audio.play();
  } catch {
    statusLine.textContent = "Audio ready. Press Play or download the MP3.";
  }
}
play.onclick = () => audio.paused ? startPlayback() : audio.pause();

function setBusy(busy) {
  form.setAttribute("aria-busy", busy);
  for (const control of form.elements) control.disabled = busy;
  $("generate").querySelector("span").textContent = busy ? "Generating…" : "Generate";
}

form.onsubmit = async event => {
  event.preventDefault();
  if (!text.value.trim()) {
    statusLine.textContent = "Enter some text to generate speech.";
    text.focus();
    return;
  }
  setBusy(true);
  audio.pause();
  statusLine.textContent = "";
  try {
    const response = await fetch("/generate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: text.value, language: language.value, voice: voice.value}),
    });
    if (!response.ok) {
      statusLine.textContent = await response.text();
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    if (audio.src) URL.revokeObjectURL(audio.src);
    audio.src = download.href = url;
    download.removeAttribute("aria-disabled");
    play.disabled = false;
    startPlayback();
  } catch {
    statusLine.textContent = "Could not reach the local server. Check that it’s running.";
  } finally {
    setBusy(false);
  }
};
