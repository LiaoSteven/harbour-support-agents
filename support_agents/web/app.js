const byId = (id) => document.getElementById(id)
let access
let sessionId = crypto.randomUUID()
let work
let loginAttempt = 0

function status(message, error = false, field = "run-status") {
  const el = byId(field)
  el.textContent = message
  el.dataset.error = error
}

async function api(path, options = {}, account = access) {
  const headers = new Headers(options.headers)
  if (account) headers.set("Authorization", "Bearer " + account.token)
  if (options.body) headers.set("Content-Type", "application/json")
  const response = await fetch(path, { ...options, headers })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === "string" ? body.detail : "The request could not be completed.")
  }
  return response
}

function clearTrace() {
  byId("trace-list").replaceChildren()
  byId("trace-empty").hidden = false
  byId("run-id").hidden = true
  byId("answer").textContent = "The reviewed response will appear here."
  byId("answer").classList.add("empty")
  byId("result-status").textContent = ""
  byId("submitted-message").hidden = true
}

function newSession() {
  work?.abort()
  sessionId = crypto.randomUUID()
  clearTrace()
}

async function signIn(user, password) {
  const attempt = ++loginAttempt
  newSession()
  access = undefined
  byId("run").disabled = true
  byId("new-session").disabled = true
  status("Signing in…")
  try {
    const response = await api("/api/login", { method: "POST", body: JSON.stringify({ user, password }) }, null)
    const account = await response.json()
    if (attempt !== loginAttempt) return
    access = account
    byId("run").disabled = false
    byId("new-session").disabled = false
    status("")
    status("Signed in as " + user + ".", false, "signin-status")
  } catch (err) {
    if (attempt !== loginAttempt) return
    status(err.message, true)
    status(err.message, true, "signin-status")
  }
}

function trace(title, detail, state, stage = "") {
  const row = document.createElement("li")
  row.dataset.state = state
  row.dataset.stage = stage
  const dot = document.createElement("span")
  dot.className = "dot"
  dot.setAttribute("aria-hidden", "true")
  const wrapper = document.createElement("div")
  const heading = document.createElement("h3")
  heading.textContent = title
  const description = document.createElement("p")
  description.className = "description"
  description.textContent = detail
  wrapper.append(heading, description)
  row.append(dot, wrapper)
  byId("trace-empty").hidden = true
  byId("trace-list").append(row)
}

function show(event) {
  if (event.type === "started") {
    byId("run-id").textContent = "Run " + event.run_id
    byId("run-id").hidden = false
  } else if (event.type === "routed") {
    trace("Router", (event.routes.join(" + ") || "No matching specialist") + " · " + event.source, event.status)
  } else if (event.type === "receipt") {
    const title = event.node === "orders" ? "Order specialist" : "Policy specialist"
    trace(title, event.tool + " · " + event.status.replaceAll("_", " ") + " · " + event.elapsed_ms + " ms\n" + event.note, event.status)
  } else if (event.type === "warning") {
    trace("Session memory", event.note, event.status)
  } else if (event.type === "reviewed") {
    trace(
      "Evidence review",
      event.handoff ? "Human handoff required" : "Final outcome · " + event.status.replaceAll("_", " "),
      event.status, "review",
    )
  } else if (event.type === "done") {
    byId("answer").textContent = event.answer
    byId("answer").classList.remove("empty")
    byId("result-status").textContent = event.status.replaceAll("_", " ") + " · " + event.elapsed_ms + " ms"
    status(event.handoff ? "A tool could not verify part of the case." : "", event.handoff)
  } else if (event.type === "error") {
    trace("Run ended", event.note, event.status)
    status(event.note, true)
  }
}

async function streamEvents(response, callback) {
  if (!response.headers.get("content-type")?.includes("text/event-stream")) {
    throw new Error("The server did not return a run stream.")
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ""
  let terminal = false
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      for (let separator = buffer.indexOf("\n\n"); separator !== -1; separator = buffer.indexOf("\n\n")) {
        const frame = buffer.slice(0, separator)
        buffer = buffer.slice(separator + 2)
        const data = frame.split("\n").filter((line) => line.startsWith("data: ")).map((line) => line.slice(6))
        if (data.length) {
          const event = JSON.parse(data.join("\n"))
          terminal ||= event.type === "done" || event.type === "error"
          callback(event)
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
  if (!terminal) throw new Error("The connection ended before the run finished. Please retry.")
}

byId("message").addEventListener("invalid", () => status("Enter a message of at least two characters.", true))

byId("case").addEventListener("submit", async (event) => {
  event.preventDefault()
  const account = access
  const currentSession = sessionId
  if (!account || byId("run").disabled) return
  work = new AbortController()
  const message = byId("message").value.trim()
  byId("run").disabled = true
  byId("new-session").disabled = true
  clearTrace()
  byId("submitted-message").textContent = "For “" + message + "”"
  byId("submitted-message").hidden = false
  status("Running specialists…")
  try {
    const response = await api("/api/runs", {
      method: "POST", signal: work.signal,
      body: JSON.stringify({ message, session_id: currentSession }),
    }, account)
    await streamEvents(response, (item) => {
      if (account === access && currentSession === sessionId) show(item)
    })
  } catch (err) {
    if (account === access && currentSession === sessionId) status(err.message, true)
  } finally {
    if (account === access && currentSession === sessionId) {
      byId("run").disabled = false
      byId("new-session").disabled = false
    }
  }
})

byId("new-session").addEventListener("click", () => {
  newSession()
  status("New session started.")
})

for (const element of document.querySelectorAll("[data-example]")) {
  element.addEventListener("click", () => {
    const own = access?.user === "bob" ? "HBR-2099" : "HBR-1042"
    const other = own === "HBR-1042" ? "HBR-2099" : "HBR-1042"
    const choices = {
      combined: "Where is order " + own + " and what is the refund policy?",
      followup: "Can you check my order status again?",
      other: "Where is order " + other + "?",
    }
    byId("message").value = choices[element.dataset.example]
    status("")
    byId("message").focus()
  })
}
byId("account").addEventListener("change", ({ target }) => signIn(target.value, target.value + "-demo"))
byId("signin").addEventListener("submit", (event) => {
  event.preventDefault()
  const { user, password } = event.currentTarget.elements
  signIn(user.value, password.value)
})

try {
  const config = await (await api("/api/config", {}, null)).json()
  byId("memory").textContent = config.memory === "redis" ? "Redis memory" : "Local memory"
  byId("demo-control").hidden = !config.demo
  byId("signin").hidden = config.demo
  if (config.demo) await signIn("alice", "alice-demo")
} catch (err) {
  status(err.message, true)
}
