# Konquer

A quarterly view of your goals for the year. The page is a dashboard on claude.ai that shows:

- events from Google Calendar, month by month
- open tasks from Todoist
- the year's goals from an Obsidian note, which you place in quarters, star and tick off

## Getting started

You need Python 3.9 or later, and Google Calendar and Todoist connected to your Claude account.

1. Run `cp config.example.json config.json` and fill in your values.
2. Run `python3 konquer.py` to read the goals and build the page into `build/`.
3. Open the folder in Claude Code. The first time, ask Claude to create a dashboard from `build/` and add its slug to `config.json`. After that, `/sync` is enough.

To try it without your own data: `python3 konquer.py --config config.example.json`. To run the tests: `python3 -m unittest`.

## Config

| Field | Meaning |
| --- | --- |
| `title`, `year` | Heading and year |
| `language` | Interface language: `en` (default) or `sv` |
| `artifact` | Slug and address of the published page |
| `theme` | A folder in `themes/`: `fire-goat` or `plain` |
| `quarters` | Colour (`#rrggbb`) and mood for Q1–Q4 |
| `goals.note`, `goals.heading` | Path to the note, and the heading above the numbered list of goals |
| `goals.skip`, `goals.notes` | Items to leave out, and your own notes by goal id |
| `calendars` | Calendars. `id: null` is the main calendar, `per_quarter` fetches one quarter at a time |
| `strip_from_titles` | Texts to remove from event titles |
| `todoist` | Projects. The first is shown section by section, the others only add tasks that have a date |

## Languages

Interface texts live in `locales/`, one file per language. To add a language, copy `en.json`, translate the values and set the file's name as `language`. Your own content, such as goals and calendar events, is shown as you wrote it.

## Themes

A theme is a folder in `themes/` with a `theme.json` (colours, font and a tagline per language) and optionally an `emblem.svg`. Copy an existing folder, change it and set the folder's name as `theme`. The quarter colours are separate from the theme and stay when you switch. The text colour on them is chosen automatically so that it stays readable.

## What stays on your computer

`config.json`, `local/` and `build/` are ignored by git. No passwords or API keys are needed: Claude handles the sign-in to Google and Todoist.

`local/` remembers the ids of your goals, so that your choices stay with a goal when you reword it. Keep a copy if you change computers.

## License

[MIT](LICENSE)
