# In-Game Testing

The player performs the in-game checks. Building and installation can be scripted; do not launch the game from the agent. Russian version: [`../ru/TESTING.md`](../ru/TESTING.md).

## Preparation

1. `.venv\Scripts\python.exe tools\install.py` (validate + copy to `Documents\My Games\Sid Meier's Civilization VI\Mods`).
2. **Restart the game** and enable the mod in "Additional Content" → "Mods". Gathering Storm is required (railroads, Governors).
3. Start a **new** game as Russia to check colors and the list of city names. Use an existing game to check railway migration or an art-only update after restarting.

Speed-up: FireTuner — grant techs, change era, assign a Governor.

## Screens

- [ ] Leader setup: Alexander II among Russia's leaders, portrait and icon in place, black-and-gold border.
- [ ] Loading: background, portrait and the leader paragraph.
- [ ] Diplomacy: the **3D leader** in place (no black screen), the hall background behind it, the idle loop (looks at the camera, breathes, blinks, steps), lines, the Liberator agenda in the list.
- [ ] Civilopedia: the leader page with description and history.

## Mechanics

- [ ] Before the Industrial Era check that the trait gives no extra Builder charge, Governor title or growth. Farms, Pastures and unit upgrade costs follow the standard rules.
- [ ] From the Industrial Era: Builders get +1 charge. The Farm adjacency bonus is gone in every era (removed on 3 November 2026).
- [ ] **Governor title**: check for one extra title from the leader ability when entering the Industrial Era. Account for any title granted by the civic completing that turn.
- [ ] In the Industrial Era, check for “+10% Growth bonus from zemstvos” in the Food tooltip of a city with an assigned Governor, including while the Governor is establishing. When other growth sources are present, confirm the tooltip still accounts for them. Check the tooltip without a Governor, before the Industrial Era and during a food deficit.
- [ ] Test +1 Production per other connected city of your civilization and +1 Gold per connected foreign city, including city-states and wartime connections. Rail can run next to the city center, pass through a city or cross foreign territory. Two cities in a network away from the Capital still give each other the bonus.
- [ ] Hover Production and Gold in the city panel. Confirm the “from the railway network” row, the amount and the center tile's ordinary yield. Compare the city total before and after removing a segment that disconnects a city. Try the standard UI and the UI mod setup separately.
- [ ] Complete a second load from the migrated build. The player's first check on 29 November looked successful. Autosaves on turns 107 and 108 contained one instance of each city modifier and no active legacy plot flags. Check that the city total and tooltip remain correct after reopening a migrated save.
- [ ] Check the caps independently. A city with Population 10, 15 connected own cities and 20 connected foreign cities gets +10 Production and +10 Gold. Test growth and confirm both caps update.
- [ ] Check the bonus after a segment is built and after a capture. If it does not update immediately, confirm it recalculates at the start of the next turn. The Military Engineer builds railroads after Steam Power for 1 Iron + 1 Coal per tile.
- [ ] Zemstvos grant no additional Culture or Loyalty to cities with a Governor.
- [ ] AI Alexander plays without errors, the agenda fires (likes peaceful, dislikes recent aggressors).
- [ ] With AI Alexander, verify +3 for a shared religion and −12 for conversion of his own city. Check the displayed reasons, the separate standard conversion modifier and behavior without a founded religion. Repeat a conversion and confirm that no custom accumulating penalty appears.
- [ ] Observe which religion AI Alexander founds when Eastern Orthodoxy is available. When Holy War is available, record the casus belli the AI uses if it declares one. These settings are preferences.

## Cities

- [ ] The first city is Saint Petersburg; then in order: Moscow, Nizhny Novgorod, Kazan, Odessa, Kharkov, Sevastopol, Vladivostok, Khabarovsk, Blagoveshchensk, Tashkent, Verny, Novorossiysk, Rostov-on-Don, Baku, Riga, Novo-Arkhangelsk, Yekaterinburg, Irkutsk, Omsk, Tomsk — then the vanilla reserve (Novgorod, Astrakhan, …).
- [ ] A game as Peter the Great: his city list unchanged (the same vanilla queue).

## 3D leader (when art changed)

- [ ] Close-ups against the portrait: face, orders, the buckle, the neck cross.
- [ ] Motion without mesh breaks: blinking, head turn, the step (see `tools/blend.py stress` in `CLAUDE.md`).

## General

- [ ] Saving and loading a game.
- [ ] Russian and English interface (switch the game language).
- [ ] With Gathering Storm and only this community mod enabled, start a game, inspect the city yield tooltips, and open and close diplomacy and trade with AI Alexander.
- [ ] With CQUI and Quick Deals enabled, check the city tooltips and the diplomacy trade view. Changing quantities should only update the subtitles. Closing a deal through Quick Deals should not start a voice line.
- [ ] The mod alongside BBG and BBM: loads without errors, bonuses don't double.

The mod requires the official Gathering Storm expansion. Loading narration replaces `UI/LoadScreen.lua`. If another mod replaces the same Lua file, load order determines which script runs.

## Logs

`%LOCALAPPDATA%\Firaxis Games\Sid Meier's Civilization VI\Logs\`: `Database.log`, `Modding.log`, `Lua.log`, `ArtDef.log` (3D and art). Look for lines with `ERROR` and `Remsely`/`REMSELY`. `tools/validate.py` does not catch everything: for example, a bad `PlayerColors` column only shows in `Database.log` (look for `[ColorManager] ERROR`).


## Voice confirmation and regression checks

The player has confirmed basic diplomacy playback, the line when concluding a trade deal, loading narration and a restart from the pause menu. Use the latest Windows build for the remaining checks. The player launches the game.

- [ ] First meeting, both war directions and agenda approval/warning: one playback, timely transition to responses, Escape/RMB during speech, leader switching and the speech-volume control.
- [ ] Both defeat texts: the recording matches the subtitles, the two voices never overlap and neither ending is cut off. Lua.log markers: `REMSELY voice: defeat variant FROM_AI` / `FROM_HUMAN`.
- [ ] Other 24 dialogue lines: correct recordings for delegations, friendship, deals, borders and peace; opening the scene does not immediately stop them.
- [ ] Extended voice routes: sample a statement, an agenda reason and a deal-interface line. Compare timing and audio to the English and Russian subtitles. Check that “Goodbye”, Escape and right-click stop a playing line, while a follow-up response can finish after an automatic close. The 137 additional routes have not all been verified.
- [ ] Trade: change a resource amount several times, leave the screen and conclude a deal. Check that voice does not replay on quantity changes, and that subtitles and the deal conclusion line work. Test the standard UI and the UI mod setup independently.
- [ ] Test Russian and English loading narration at the in-game volume. For a new game, a second game in the same session, a restart and a saved game, check that the era introduction is followed by the selected narrator and that entering the game stops playback. Include a later era.
- [ ] In both Russian and English interfaces, Alexander speaks Russian and subtitles follow the interface language.

Quality review by number: [catalog](../voice-review.ru.md); build, limitations and current routes: [integration](../voice-integration.ru.md) (Russian). A recording's presence in the bank does not complete a listening check.
