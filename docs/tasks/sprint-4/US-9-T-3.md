---
id: US-9-T-3
story: US-9
sprint: 4
assignee: Austin Lien
estimate_hours: 2
---

# Keep timeline chart choices while using the app

## Description

Persist the timeline's chart style and bucket size for Story 9 (#149). The
settings work across reloads, shared links, and uploads. The grouping picker
is separate from this task. The timeline continues to group by level.

## Specs

- The log page reads chart style and bucket size from validated URL parameters.
  A link with explicit settings takes precedence over browser preferences.
  The URL can represent both default and nondefault settings.
- Changing a chart setting updates the URL and saves both settings in
  `localStorage`. Opening another file without explicit chart settings uses the
  saved preferences.
- **Reset chart** restores Bars and Auto, as specified in #149, and updates the
  URL and saved preferences. The log filters and selected range stay in place.
- Invalid values fall back independently to valid saved preferences or the
  defaults. The chart remains usable when browser storage reads or writes fail.

## Requirements

- Use the existing log page URL state and timeline controls. Keep the
  histogram API and table filters intact.
- Run frontend lint, build, and Vitest. Prefix new test names with US-9-T-3.

## Acceptance criteria

1. Changing chart style and bucket size writes both choices to the URL.
   Reopening that URL restores both choices, even with different browser
   preferences, and the histogram receives the restored bucket size.
2. Opening a different file without chart parameters restores the last saved
   chart style and bucket size.
3. Reset chart restores Bars and Auto on the current page, in the URL, and
   for the next file, while preserving log filters and the selected range.
4. Invalid URL or stored values fall back to valid settings. Storage access
   failures leave the timeline controls and URL persistence usable.
