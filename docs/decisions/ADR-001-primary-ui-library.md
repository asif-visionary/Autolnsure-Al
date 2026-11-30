# ADR-001: Primary UI Library and Component System

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** Frontend (All Customer Portal Modules M01–M14)  

---

## Context
AutoInsure AI requires a modern, accessible, responsive, trustworthy financial-services interface built on React, TypeScript, and Tailwind CSS. The team must select a primary design system and decide how to incorporate specialized components (complex file uploaders, AI chat containers, data tables, restrained animations) without accumulating conflicting styling systems or runtime bloat.

## Options Considered
1. **shadcn/ui + Tailwind CSS (primary) + selective Kibo UI + selective Motion.dev / Animate UI**
2. **Material UI (MUI) or Ant Design** (full opinionated component suites)
3. **Custom hand-rolled Radix UI components from scratch**
4. **Multiple overlapping libraries simultaneously** (e.g., Chakra + DaisyUI + Magic UI + shadcn)

## Decision
Adopt **shadcn/ui** (built on Radix UI primitives and Tailwind CSS variables) as the single primary component foundation. Use **Kibo UI** selectively for complex stateful blocks (dropzones, AI chat blocks, pill badges) that share shadcn/ui's Tailwind + CSS variable architecture, **Lucide React** for icons, and **Motion.dev + Animate UI** selectively for restrained transitions.

## Reasons
- Full source ownership in `src/components/ui/` avoids opaque third-party runtime styling overrides.
- Built-in Radix UI primitives enforce keyboard navigation, focus traps, and ARIA roles (WCAG 2.1 AA).
- Kibo UI integrates via the same shadcn CLI and CSS variables without introducing a competing design language (MIT licensed).
- Animate UI wraps Radix/Motion primitives cleanly (MIT + Commons Clause — permissible for commercial app delivery, prohibiting standalone template resale).

## Trade-Offs
- Component updates are pulled deliberately rather than via `npm update`.
- Developers must adhere strictly to `docs/design.md` tokens so ad-hoc Tailwind classes do not drift visually.
- Animate UI Commons Clause restricts extracting and reselling AutoInsure UI components as a UI kit.

## Security Considerations
- Copied registry components must be reviewed for safe HTML rendering (no `dangerouslySetInnerHTML` on untrusted user/AI/OCR text).
- Form inputs must enforce client-side Zod UX validation while never relying on UI components for authorization or business validation.

## Consequences
- All UI primitives live under `frontend/src/components/ui/` and are governed by `docs/design.md` and `docs/rules.md`.
- Competing libraries (MUI, AntD, Chakra, Bootstrap) are prohibited.
