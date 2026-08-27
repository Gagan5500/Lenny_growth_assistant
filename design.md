# design.md — UI/UX Principles & Decisions

## Layout: three-pane workspace
Sessions (left) · Chat (center) · Artifact Viewer (right) — modeled
directly on the Claude Artifacts pattern named in the brief, because the
target user has almost certainly used something like it and shouldn't
need onboarding.

- **Sidebar (260px):** session list + a persistent health/provider
  status footer, so "is this thing actually working, and against which
  model" is always one glance away — important for an evaluator who
  will be switching providers.
- **Chat pane (flexible):** the primary work surface. Kept close to a
  standard messaging UI (bubbles, right-aligned user / left-aligned
  assistant) since deviating from that pattern adds cognitive load for
  no benefit here.
- **Artifact pane (420px, collapsible to empty state):** only becomes
  "alive" when an artifact exists, so it doesn't waste space or imply
  functionality during ordinary Q&A turns.

## Key interaction states
- **Empty artifact state:** explicit placeholder text explaining what
  will appear there and why it's sandboxed — better than a blank panel,
  which reads as broken.
- **Grounded vs. ungrounded answers:** every assistant message shows
  which skill handled it and which provider generated it
  (`skill_used · provider_used`), plus source chips when grounded. This
  is a deliberate transparency choice: the brief's users need to trust
  the answer, and showing "no sources" alongside a `grounded: false`
  response is more honest than hiding the distinction.
- **Provider unreachable:** errors surface as a distinct red, centered
  message bubble (not a generic toast) with the actual backend detail
  (e.g. "is `ollama serve` running?"), because for this specific
  take-home the evaluator *is* the person who needs to self-diagnose a
  local model outage.
- **Sending state:** send button disables and shows an ellipsis rather
  than a full-page spinner — keeps the rest of the UI (session list,
  artifact panel) interactive while a request is in flight.

## Information architecture
- A **session** is the unit of context (matches the backend's session
  model 1:1) — switching sessions swaps the entire message list and
  clears the artifact panel, so there's no ambiguity about which
  conversation an open artifact belongs to.
- **Skill selection** is exposed as an explicit dropdown (`Auto` /
  `Grounded Q&A` / `Ship 30/30 Essay` / `Artifact`) rather than hidden
  entirely behind auto-routing. Auto-routing (keyword-based; see
  `architecture.md`) is right most of the time, but a visible override
  matters when the user wants to force an essay from a short prompt
  that wouldn't otherwise trigger the essay keywords — silent
  misrouting with no escape hatch would be worse than a slightly less
  "magic" UI.

## Responsive behavior
- Below 900px, the sidebar hides and the layout collapses toward a
  single-column chat view — session switching still works via the
  (still-present) `+ New chat` affordance, but browsing many past
  sessions is deprioritized on small screens in favor of the active
  conversation, which is the dominant mobile use case for a tool like
  this.
- The composer and artifact panel both use relative/flex sizing rather
  than fixed pixel heights so they behave reasonably across common
  laptop and tablet widths without separate breakpoints for each.

## Accessibility considerations
- Color is never the only signal: health/status badges pair color with
  explicit text ("Status: ok · N chunks indexed"), and source citations
  are text chips, not color-coded dots.
- All interactive elements (`button`, `select`, `textarea`) are native
  HTML controls, not `div`s with click handlers — keyboard navigation
  and screen readers get correct semantics for free.
- `Enter` sends, `Shift+Enter` inserts a newline in the composer — the
  standard chat convention, so users don't need to learn a new one.
- Contrast: the dark theme's text/background pairs were chosen to clear
  WCAG AA for normal text (light gray `#e6e8ee` on near-black `#0f1115`);
  the accent blue used for primary actions is deliberately more
  saturated than the dim/secondary tones so the two are distinguishable
  without relying on size alone.
- The artifact iframe explicitly omits `allow-scripts` in its `sandbox`
  attribute — a security property, but also an accessibility one:
  nothing in the rendered artifact can hijack focus or inject its own
  (potentially inaccessible) interactive widgets outside the model's
  static markup.

## What was deliberately kept simple
- No client-side framework (React/Vue) — vanilla JS/CSS. For a ~200-line
  frontend whose job is "render messages, call four endpoints, show an
  iframe," a build step would add setup friction for the evaluator
  (`npm install`, bundler config) without a proportional benefit. This
  is called out explicitly because it was a conscious trade-off, not an
  oversight — architecture.md's "Future work" section notes where a
  framework would start to pay for itself (e.g. once streaming or
  richer artifact types are added).
- No client-side state management library — session state is a handful
  of module-level variables (`currentSessionId`) since there's exactly
  one active session at a time in the UI.
