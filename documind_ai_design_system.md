---
name: "DocuMind AI"
description: "A dark-navy and soft-blue SaaS design system engineered for high-clarity AI document intelligence, citation traceability, and calm analytical focus."
---

## Overview

DocuMind AI is an enterprise-ready AI document intelligence workspace designed for legal analysts, researchers, financial teams, and knowledge workers who spend hours reading, querying, and verifying dense documents. The interface pairs a deep navy nocturnal canvas with soft blue interactive accents to reduce eye strain during long reading sessions while keeping citations, active states, and AI responses unmistakable.

The aesthetic follows a **Corporate / Modern** SaaS direction: crisp typographic hierarchy, generous breathing room, tonal surface layering, subtle ambient shadows, and consistent rounded geometry. Every view prioritizes scannability and trust—making AI answers verifiable at a glance.

## Colors

The palette is anchored in deep slate-navy surfaces (`surface-container-lowest` at `#0C0E16` through `surface-container-highest` at `#32343D`) paired with soft periwinkle-blue interactive accents (`primary` `#B4C5FF` and `primary-container` `#2563EB`). Text uses high-legibility cool off-white (`on-surface` `#E1E2ED`) and muted slate (`on-surface-variant` `#C3C6D7`) to maintain WCAG AA contrast without harsh pure-white halation.

- **Primary & Primary Container:** Soft blue (`#B4C5FF`) for high-emphasis interactive text, active links, and citations; royal blue (`#2563EB`) for primary CTA buttons and active pill fills.
- **Surfaces:** Step outward from `surface-container-lowest` (`#0C0E16` for sidebars and document viewer frames) to `surface` (`#11131B` main canvas), `surface-container-low` (`#191B23` cards), and `surface-container` (`#1D1F27` elevated panels).
- **Semantic Status:** Emerald (`success`), amber (`warning`), and coral (`error`) are reserved strictly for indexing status, confidence indicators, and destructive alerts.

```yaml
colors:
  primary: "#B4C5FF"
  on-primary: "#002A78"
  primary-container: "#2563EB"
  on-primary-container: "#EEEFFF"
  secondary: "#8CA8FF"
  on-secondary: "#00174B"
  secondary-container: "#33467E"
  on-secondary-container: "#DBE1FF"
  tertiary: "#FFB596"
  on-tertiary: "#581E00"
  tertiary-container: "#BC4800"
  on-tertiary-container: "#FFEDE6"
  success: "#34D399"
  on-success: "#052E16"
  success-container: "#064E3B"
  on-success-container: "#A7F3D0"
  warning: "#FBBF24"
  on-warning: "#451A03"
  warning-container: "#78350F"
  on-warning-container: "#FDE68A"
  error: "#FFB4AB"
  on-error: "#690005"
  error-container: "#93000A"
  on-error-container: "#FFDAD6"
  background: "#11131B"
  on-background: "#E1E2ED"
  surface: "#11131B"
  surface-dim: "#11131B"
  surface-bright: "#373942"
  surface-container-lowest: "#0C0E16"
  surface-container-low: "#191B23"
  surface-container: "#1D1F27"
  surface-container-high: "#282A32"
  surface-container-highest: "#32343D"
  on-surface: "#E1E2ED"
  surface-variant: "#434655"
  on-surface-variant: "#C3C6D7"
  outline: "#8D90A0"
  outline-variant: "#434655"
  inverse-surface: "#E1E2ED"
  inverse-on-surface: "#2E3039"
  inverse-primary: "#0053DB"
  shadow: "#000000"
  scrim: "#000000"
```

## Typography

DocuMind AI pairs **Wix Madefor Display** for crisp geometric headings, **Instrument Sans** for highly legible body copy and UI controls, and **Spline Sans Mono** for document IDs, token counts, page citations, and API keys.

```yaml
typography:
  display-lg:
    fontFamily: "Wix Madefor Display"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Wix Madefor Display"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Wix Madefor Display"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 36px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Wix Madefor Display"
    fontSize: 22px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.15px
  headline-sm:
    fontFamily: "Wix Madefor Display"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  title-md:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  title-sm:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-md:
    fontFamily: "Spline Sans Mono"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
```

## Layout & Spacing

The desktop application uses a **Persistent Left Navigation Rail** (`240px` fixed width on `surface-container-lowest`) paired with a **Fluid Workspace Canvas** (`min-h-screen`, `24px`–`32px` page padding, max content width `1440px`). Split-pane views such as AI Document Chat divide the workspace using CSS Grid into a document preview pane and a conversation pane with clear 1px `outline-variant` dividers. A strict `4px` / `8px` spacing grid governs all gaps and padding.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy is established primarily through **tonal surface layering** combined with **low-contrast hairline borders** (`outline-variant` at subtle opacity) and **soft ambient shadows** on floating popovers, modals, and primary cards. Avoid heavy drop shadows or neon glow effects.

## Shapes

Corners are consistently soft and modern: `12px` (`md`) for primary cards and panels, `8px` (`DEFAULT`) for buttons, inputs, and list items, `6px` (`sm`) for badges and citation chips, and `9999px` (`full`) for avatars and status pills.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp and purposeful. Hover and focus transitions settle within `120ms`, while drawers and modals decelerate over `220ms`. Nothing loops or bounces.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of voice:** Clear, analytical, and reassuring—like a sharp research assistant. Avoid marketing buzzwords.
- **Capitalisation:** Sentence case for headings, buttons, and labels; title case only for product and document names.
- **Terminology:** Use "Documents" (not "Files" or "Assets"), "Sources" or "Citations" (for AI references), and "Workspace" (for the user's account area).
- **Button and action labels:** Verb-first phrases (`Upload PDF`, `Ask DocuMind`, `Export Summary`, `Save Changes`).
- **Numbers, dates, and units:** Tabular numerals for all metrics, page counts, file sizes (`2.4 MB`), and timestamps (`Dec 6, 2026`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
