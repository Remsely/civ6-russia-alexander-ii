# Roadmap: Remsely’s Russian Empire: Alexander II

[Русский](ROADMAP.ru.md) · [Ideas bank](docs/en/ideas.md) · [Release history](CHANGELOG.md)

The release order reflects the agreed direction. Dates are unset; mechanics that still need design or testing are identified below.

## v1.5.0-alpha — 3D leader

The prerelease was published on GitHub on 31 October 2026. The player confirmed the corrected idle animation in game. [v1.5.0-alpha](https://github.com/Remsely/civ6-russia-alexander-ii/releases/tag/v1.5.0-alpha)

- [x] Leader model and diplomacy idle animation.
- [x] Eye and attachment fixes.
- [x] Prepare and publish the GitHub prerelease.

## v2.0.0 — reforms and voice

The [v2.0.0-alpha prerelease](https://github.com/Remsely/civ6-russia-alexander-ii/releases/tag/v2.0.0-alpha) includes the reforms, railways, religious agenda and expanded voice coverage. The in-game checks listed below continue.

- [x] Rework the ability: from the Industrial Era, +1 Builder charge, a one-time Governor title and +10% growth for cities with an assigned Governor; remove Pasture Production, the unit upgrade discount and (3 Nov 2026) the Farm adjacency bonus entirely.
- [x] Implement the railway network. Each city gets +1 Production per other rail-connected own city and +1 Gold per rail-connected foreign city. Each bonus is capped separately by the receiving city's population. City-states and civilizations at war count. Gathering Storm is required.
- [x] Move railway bonuses to city yields and show the railway contribution in the city panel. The player reported that the revised display works in an initial check on their existing Windows save.
- [ ] Complete in-game checks of the ability, including foreign-city railway gold, network changes, repeat save/load and compatibility. [Testing checklist](docs/en/TESTING.md)
- [x] Integrate the Liberator's religious agenda using the game's existing conditions: +3 for shared faith, −12 for conversion of his own cities, a preference for founding Eastern Orthodoxy and an AI preference for Holy War.
- [ ] Verify the religious agenda in game, including the displayed modifiers and the interaction with the standard conversion penalty. Cumulative penalties and reactions to conversion of foreign cities are outside this alpha's scope. See the [engine research](docs/religious-agenda-deep-analysis.ru.md).
- [x] Select a Russian voice and integrate six core diplomacy recordings on Windows; the user confirmed the earlier build on November 1, 2026 after loop, duration and speech-stop fixes.
- [x] Prepare recordings for all 31 core diplomacy texts, including the other 24 lines and the second defeat variant. Integrate trial routing, separate audio selection for the two defeat texts and full Russian loading narration.
- [ ] Test the loading narration and volume, extended dialogue and both defeat variants in game; refine takes with outstanding feedback. Trial routes for 137 additional recordings cover statements, agenda reasons and trade UI; their reachability and playback are not yet confirmed. [Voice audit (Russian)](docs/voice-coverage.ru.md).
- [x] Integrate the Russian and English loading narrators. The player confirmed playback in the installed build; Alexander's diplomacy lines stay in Russian with RU/EN subtitles.
- [ ] Verify narration for both audio languages across eras, restarts and saved games. Check the latest diplomacy exit-button fix, plus trade subtitles and voice during quantity edits, with and without UI mods.
- [x] Finalize the alpha descriptions, version and verified package for GitHub.
- [x] Pause-menu restart narration: register the loading screen in both FrontEnd and InGame. User reported the restart worked; logs show the early handler running and the fallback skipping. Other eras and languages remain to be tested. [Release notes](docs/v2.0.0-alpha-release-notes.md), [technical history (Russian)](docs/voice-integration.ru.md), [release checklist](docs/v2.0.0-alpha-release-checklist.md).

## v2.5.0 — a living leader

- [ ] Refine the 3D model based on feedback.
- [ ] Add movement animations for different diplomacy situations.
- [ ] Before reworking the 2D backgrounds, inspect the number and purpose of vanilla leaders' separate loading and diplomacy backgrounds; distinguish independent variants from parallax layers. Determine whether the game supports switching backgrounds between diplomacy scenes/situations and assess whether Alexander would benefit from different backgrounds. If supported and useful, define the variants and test switching with one prototype.
- [ ] Improve the 2D backgrounds on the loading and diplomacy screens based on the findings.

## v3.0.0 — unique district and speech

- [ ] Create a financial unique district and State Bank building; design original mechanics closer to implementation.
- [ ] Research and implement mouth movement timed to speech; first test synchronization with one line.

## v3.5.0 — military reform

- [ ] Add a unique unit: a Berdan rifleman is the candidate. Determine bonuses during development.

## v3.7.0 — natural wonder

- [ ] Add the Lena Pillars; determine mechanics and visual execution during development.

## v3.8.0 — city-state

- [ ] Add a historical city-state from Alexander II's era: choose between Frankfurt and Lübeck during implementation.
- [ ] Check the name against Germany's city list and compatibility with installed mods.

## Earlier release

v1.0.0-alpha was published. See the [changelog](CHANGELOG.md); the previous plan is preserved in [the archive](docs/roadmap-archive.md).
