\# Background

* create game with focus on Data Visualization and User interaction
* idea: for city of Bamberg, based on OSM, games where users test their knowledge
* gather data to learn about perception of bamberg
* My topic: work with points of interest, amenities, etc on a grid based map

## \# Rules for Claude Code in this folder

* Take initiative on code structure, code quality, and visual polish — don't wait to be asked for obvious next steps.
* Iterate freely and propose improvements as you go, regarding consistency of visuals.
* Prioritize a genuinely good-looking, working end result over minimal-diff caution.
* Remember: game premise and general design comes from the user
* brief but precise comments where necessary, all in english
* Standing authorization: while implementing an approved multi-step plan for this game, commit locally to the current branch on your own as you go — sensibly sized, logically coherent commits with short/helpful messages, no need to ask each time. Commit boundaries don't have to match the plan's own step boundaries; use judgment on what's a sensible chunk to commit. This covers game-3 feature work even when it touches shared files outside this folder (e.g. `backend/main.py` for game-3's own tables/endpoints). Never push to the remote without asking first, each time.

## \# First Game brief

* Concept: a map of Bamberg with a grid overlay (H3, for example, hexagonal). grid cell size later adjustable, part of map visible adjustable
* Core mechanic: the user is tasked to click on cells according to how many e.g. bars are in it. the cells should grow with each click, preferably smoothly. In a sort of Gastner-Newman-style map, so warp grid on the fly if computationally feasible. Color scheme: orange, red, shades of these colours, grey
* Map-based? (y/n): yes
* Tech stack: what you deem fitting, python/web-app/OpenStreetMap data







