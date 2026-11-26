# Project context for Claude Code

## What this is

Browser-based mini-games about the city of Bamberg, built by a team of 3. Each teammate builds their own games, each with a different, deliberate level of AI assistance — this is part of the assignment, not incidental. This folder holds two games: `game-1-solo` (minimal AI) and `game-3-ai-assisted` (full AI).

## Structure

* Each `game-\*` folder is fully self-contained: its own dependencies (venv / package.json), own tech stack, own assets. Don't share code or dependencies across game folders unless explicitly asked to.
* **Always check the CLAUDE.md inside the specific game folder you're working in before making changes.** It tells you how involved you're allowed to be in that game — this varies deliberately by design and should be respected even if it means doing less than you normally would.

## Shared conventions (fill in as decided)

* Visual style / theme:
* Target platform: browser — desktop-first, mobile-friendly, or both?
* Shared assets (Bamberg map data, fonts, logos, color palette), if any:

## General rules

* When in doubt about how much to do, default to less and ask — the point of this project is that the AI-involvement level is visible and intentional, not maximized.
* Keep commits small and descriptive. Commit history is part of how "how AI-assisted was this" gets shown, so meaningful messages matter more than usual.
* For every function, write a short comment in code, documenting it.

