# Changelog

[Русский](CHANGELOG.ru.md)

## v2.0.0-alpha

- Extend the Liberator agenda with +3 for a shared religion and −12 for conversion of Alexander's own cities under the game's standard condition. Set AI preferences for founding Eastern Orthodoxy and for Holy War when available. Cumulative penalties and reactions to conversion of foreign cities are outside the alpha's scope.
- Rework the Great Reforms. Builders gain +1 charge from the Industrial Era, the empire gains one Governor title on entering that era, and cities with an assigned Governor gain +10% growth from that era. Remove the old Pasture, unit-upgrade and Farm adjacency bonuses.
- Add railway Production from other connected own cities and Gold from connected foreign cities. Each bonus is capped separately by the receiving city's population. Any city can be a rail junction. Gathering Storm is required.
- Apply railway bonuses to city yields and list them separately in the Production and Gold tooltips. Use cached network components and binary-weighted city modifiers to reduce recalculation. Migrate existing saves from the previous plot-based implementation.
- Show the Zemstvo growth bonus separately in the city Food tooltip. Use the actual player IDs for railway recalculation when player slots are nonconsecutive.
- Integrate Russian recordings for 31 core diplomacy texts on Windows, with separate selection for both defeat texts, and loading narration in Russian and English. Add trial routing and RU/EN subtitles for 137 additional statements, agenda reasons and trade-interface lines. Part of the added coverage still needs in-game verification.
- Skip the trade voice extension when a replacement trade view lacks the game callbacks it uses.
- Restore the native era introduction before Alexander's loading narration, using the selected audio language and suppressing Peter's leader segment.
- Expand and revise RU/EN loading and diplomacy text; preserve selected takes, generation settings and listening feedback.
- Update audio validation, listening catalog, documentation and agent skills.

The player confirmed loading narration and the trade conclusion line. Their initial check of the new railway display on an existing Windows save also succeeded. Remaining checks include railway Gold and repeat saves, reforms, the religious agenda, the latest diplomacy exit-button fix, trade edits and subtitles, both defeat variants, and loading across eras and audio languages. [Release checklist](docs/v2.0.0-alpha-release-checklist.md)

## v1.5.0-alpha

- Add the animated 3D Alexander II leader and a diplomacy background.
- Fix eye geometry and bone bindings; add automated checks for cooked leader bindings. The corrected animation was confirmed in game.
- Revise Alexander's city list and change the farm adjacency bonus from Production to Food.
- Update the 3D build pipeline, bilingual documentation and roadmap.

The release remains an alpha: gameplay and compatibility checks continue. Windows was tested in game; macOS has not been tested in game.

## v1.0.0-alpha

First public alpha release; some mechanics still required in-game verification at release.

- Alexander II as an alternate leader of Russia, with the Great Reforms ability (Builders, Pastures, Farms, Zemstvos and unit upgrades).
- The Liberator agenda and 31 diplomacy lines.
- Eleven new city names, including Odessa, Sevastopol, Vladivostok, Tashkent and Samarkand, at the start of Russia's list; Saint Petersburg as capital.
- Black-and-gold colors, portrait, icon, loading and diplomacy backgrounds.
- Loading text and Civilopedia page, without a quote pending verification against printed sources.
- English and Russian text; Windows and macOS BLPs (macOS was not tested in game).
