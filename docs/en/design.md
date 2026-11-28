# Mod Design — Remsely's Russian Empire: Alexander II

> Detailed earlier design notes are preserved in [the historical document](../remselys-alexander-ii.md). For current behaviour, code and in-game tests take precedence.

Design document for the Civilization VI mod: an alternate leader for vanilla Russia.
Russian version: [`../ru/design.md`](../ru/design.md). Game terms follow the glossary in [`terms.md`](terms.md).

## 1. Overview

| Field | Value |
|---|---|
| Mod name | Remsely's Russian Empire: Alexander II (kept in both languages; only the description is translated) |
| Type | Alternate leader for the Russia civilization (`CIVILIZATION_RUSSIA`) |
| Leader | Alexander II Nikolaevich, Emperor of All Russia (1855–1881), called the Tsar Liberator |
| Kept from vanilla Russia | Civilization ability Mother Russia, unique unit Cossack, unique district Lavra |
| New in the mod | Leader ability, AI agenda, city list, colors, 3D leader, art, texts |
| Requirements | Gathering Storm (railroads for the Railway Network; Governors for the Zemstvos) |
| Type prefix | `REMSELY_` (e.g. `LEADER_REMSELY_ALEXANDER_II`) |
| Structural reference | JFD's Russia: Elisabeth (`reference/samples/JFD-Russia-Elisabeth`) |

## 2. Localization

The mod must ship two complete localizations: `en_US` and `ru_RU`. Every `LOC_...` key needs a string in both languages, or players see the raw key. Everything is localized: the mod description, leader name and title, ability and its parts, agenda, city names, diplomacy lines, Civilopedia, loading screen.

Game terms must be official, taken from the game's own localization files (see [`terms.md`](terms.md)); never translate tech, era or building names yourself. The validator fails when a key has no pair.

## 3. Leader Ability: The Great Reforms

The Builder and Governor bonuses begin in the **Industrial Era**, the age of the Great Reforms. The Railway Network becomes useful once cities are connected by rail. Russia keeps its standard starting preferences. See the [ideas bank](ideas.md) for the design history.

### 3.1. Emancipation of the Serfs

From the Industrial Era:

- Builders get **+1 charge**.

The Farm bonus (+1 Food per 2 adjacent Farms) was removed entirely on 3 November 2026 by the user's decision — farms are vanilla now. Pastures (+1 Production) and the Military Reform (50% unit upgrade discount) were removed earlier in v2.0.0; the military theme returns as a unique unit (ROADMAP, v3.5.0).

### 3.2. Zemstvos

- On entering the Industrial Era the empire gains **1 Governor title**.
- From the Industrial Era on, cities with an assigned Governor get **+10% growth**.

Rationale: schools and medicine are the best documented effects of the historical zemstvos. Loyalty is gone: Governors already provide it, and the zemstvos were a hotbed of liberal opposition to the crown. Culture was dropped to keep the trait legible. Analogs: the title grant as Casa de Contratación; growth as the Hanging Gardens and the Colonial Offices policy; growth gated on a city condition as the Palenque city-state (growth with a Campus). Granting a title on an era threshold has no vanilla precedent (titles come from built things), so it is a mandatory in-game check.

### 3.3. Railway Network

- Every city gets **+1 Production for each of your other cities connected to it by railroad**.
- Every city gets **+1 Gold for each foreign city** (city-states and civilizations at war count) **connected to it by railroad**.
- **Each bonus is capped by the city's Population** (a 10-Pop city gets at most +10 of each — the user's rule of 3 November 2026; before that Gold was uncapped). The scale: 15 own cities all interconnected and linked to 10 foreign ones give a 14+ Pop city up to +14 Production and +10 Gold; the technical bound of the tier machinery (200) is beyond any real game.

Two cities are connected by an unbroken path of railroad plots. The path can reach a city on a plot adjacent to its center, and city centers can act as junctions between lines. Transit over foreign rails counts, and the Capital works like any other city. Military Engineers can build railroads after researching Steam Power, an Industrial Era technology. Each railroad segment costs 1 Iron and 1 Coal.

The gameplay script `mod/Lua/RemselysAlexanderII_Railways.lua` stores the population-capped counts as binary properties on the city center. The engine reads them and adds Production and Gold directly to the city through `MODIFIER_PLAYER_CITIES_ADJUST_CITY_YIELD_CHANGE`. Eight weights per yield cover counts up to the technical limit of 200. When the standard Production or Gold tooltip supplies the flat-modifier subtotal, the city panel shows its railway share separately as “from the railway network”. The script caches rail and city locations and writes properties only when counts change. On the first load of an older save, it clears the plot-yield properties and attaches the city modifiers. The old definitions remain available to deserialize the save. Some route add/remove events still require a full map pass while Alexander is alive.

On 29 November 2026, the player reported that the change appeared to work in an existing game. Autosaves on turns 107 and 108 recorded one instance of each of the 16 city modifiers and no active legacy plot flags. Gold, network changes and a second save and reload are tracked in the [in-game checklist](TESTING.md).

### 3.4. Ability texts

Ability descriptions state values explicitly, without references to the Civilopedia. Current texts live in `mod/Text/{en_US,ru_RU}.xml`; the Russian table mirroring them is in [`../ru/design.md`](../ru/design.md).

## 4. AI Agenda: The Liberator

He likes civilizations that have kept the peace and dislikes recent declarations of war. The agenda configures +3 for a shared religion and −12 for conversion of his own cities, using the same native condition as Philip II. The game's standard conversion modifier (initial value −9) remains separate. The AI prefers Eastern Orthodoxy when founding a religion and favors Holy War when that casus belli is available. The displayed modifiers and the AI's choices still need in-game verification. This alpha includes no cumulative penalty, custom −75 cap or reaction to foreign-city conversions. See the [religious agenda research](../religious-agenda-deep-analysis.ru.md).

- Name: The Liberator / «Освободитель»
- Description: Likes peaceful civilizations and those that share his religion. Dislikes recent declarations of war and conversion of his own cities to another religion. Favors Holy War when available.

## 5. Cities

A leader-specific city list: `CityNames` rows with `LeaderType` and `SortIndex = -1` come before Russia's civilization-wide list (the Sukritact pattern); order within is insertion order. The capital is set separately via `CivilizationLeaders.CapitalName`. Other Russian leaders only see rows with an empty `LeaderType` and are unaffected.

The list (positions 1–21; dates and justifications verified against the 1855–1881 reign):

| # | EN | Justification |
|---|---|---|
| 1 | Saint Petersburg | capital of the empire (`CivilizationLeaders.CapitalName`) |
| 2 | Moscow | second capital, largest city after St. Petersburg |
| 3 | Nizhny Novgorod | the empire's largest fair (from 1817) |
| 4 | Kazan | largest city of the Volga region |
| 5 | Odessa | f. 1794; third city of the empire, main grain port |
| 6 | Kharkov | f. 1656; fourth city of the empire, trade and industry |
| 7 | Sevastopol | f. 1783; Black Sea Fleet base, defence of 1854–55 |
| 8 | Vladivostok | f. 1860; main Pacific port |
| 9 | Khabarovsk | f. 1858; center of the Amur region (Treaty of Aigun) |
| 10 | Blagoveshchensk | f. 1858; center of the Amur Cossack Host |
| 11 | Tashkent | taken 1865; capital of Turkestan Governorate-General |
| 12 | Verny | f. 1854; center of Semirechye |
| 13 | Novorossiysk | f. 1838; main commercial Black Sea port after the 1856 Peace of Paris |
| 14 | Rostov-on-Don | f. 1749; grain trade via the Sea of Azov (vanilla "Rostov" is a different city, Rostov Veliky) |
| 15 | Baku | in the empire since 1813; oil boom from 1872 (indeclinable) |
| 16 | Riga | f. 1201; largest Baltic port |
| 17 | Novo-Arkhangelsk | capital of Russian America (sold in 1867) |
| 18 | Yekaterinburg | mining capital of the Urals |
| 19 | Irkutsk | "the capital of Siberia", gold trade center |
| 20 | Omsk | center of Western Siberia and the Steppe Krai |
| 21 | Tomsk | f. 1604; trade center of Western Siberia, first Siberian university (1878) |

They are followed by the remaining 25 vanilla Russian names (Novgorod, Astrakhan, …, Sergiev Posad) — 45 names after the capital.

Of these, 14 names are new mod keys (`LOC_CITY_NAME_REMSELY_*`) and 6 are vanilla (Moscow, Nizhny Novgorod, Kazan, Yekaterinburg, Irkutsk, Omsk) repeated as leader rows for priority: the game skips their original rows lower in the list as already used — the same mechanism by which vanilla handles St. Petersburg, both the capital and the first list row.

**Samarkand is excluded**: in the game it is a city-state (`CIVILIZATION_SAMARKAND`), and a Russian city of the same name would clash with it on Earth maps.

## 6. Colors (PlayerColors)

Black and imperial gold with a white accent (the 1858 flag colors): primary `#1C1C1C`, secondary `#D4A017`, accent `#F5F1E6`. Inserted via `INSERT ... SELECT` with `Alt1..3` from a vanilla leader (the table has no `TextColor` column — an insert with it silently fails).

## 7. Art

### 7.1. Assets

| Asset | Purpose | Status |
|---|---|---|
| Leader selection portrait | Card on the setup screen | done (`LEADER_..._SELECT`) |
| Diplomacy portrait (fallback) | Diplomacy screen without the 3D scene | done (`FALLBACK_NEUTRAL_...`) |
| Leader icon | Round icon in every atlas size | done |
| Loading screen background | Wide 16:9 frame | done |
| Diplomacy background | Dark hall behind the 3D leader | done (`REMSELY_ALEXANDER_II_1`) |
| Steam Workshop preview | Mod cover | done (`tools/make_preview.py`) |

Sources are in `art/source/`, generation prompts and services in `art/prompts.md`; the build pipeline is [`art-pipeline.md`](art-pipeline.md).

### 7.2. Background compositions

Style: painterly, in the manner of vanilla Civ VI leaders; warm side light on the face, cold winter background. Dress: 1860s–1870s military uniform with epaulettes and greatcoat, mutton-chop sideburns. Palette: black, gold, ivory, winter blue.

- **A. Study in the Winter Palace** (primary). The leader at a desk with the Manifesto of 19 February 1861 and a pen; the winter Neva and the Peter and Paul spire outside the window. "The reformer at work".
- **B. Palace Square in winter.** The leader in a greatcoat by the Alexander Column and the General Staff building, light snow. "The sovereign and the empire".
- **C. Map and treaty.** The leader at a table with a map of Russian America and the 1867 treaty. "The sale of Alaska".

## 8. 3D Leader

Instead of a static portrait, diplomacy uses a full 3D leader: the model in the portrait's pose, uniform, regalia, orders; a 16-second idle loop — looks at the camera, breathes, blinks, steps in place. Built from Blender sources in `art/3d/`; the pipeline is [`art-pipeline.md`](art-pipeline.md). The static fallback portrait remains in the mod.

The backdrop behind the 3D leader is not an asset but the UI: `LeaderScene.lua` lays the diplomacy background texture under the model (see 7.1).

## 9. Texts

Written and wired (both languages): leader name and title, ability and its parts, agenda, 31 diplomacy lines, Civilopedia article (with history), loading screen paragraph, mod description. The loading screen **quote is not wired**: wordings are not verified against print editions (rules and candidates below).

### 9.1. Quote rules

Only words Alexander II actually spoke or signed may appear as quotes. Invented lines are never formatted as quotes; diplomacy lines are authorial text, not quotes. Candidates:

| Role | EN | Source | Status |
|---|---|---|---|
| Primary | "It is far better that it should come from above than from below." | Speech to the Moscow nobility, 30 March 1856 | Wording found only on an amateur site — verify against a print edition |
| Spare 1 | "We live in such an age that, in time, this must come to pass." | Same speech, after Tatishchev (1996, vol. 1, p. 331) | Verify spelling |
| Spare 2 | "Cross thyself, Orthodox people, and call with us upon God's blessing for thy free labour." | Manifesto of 19 February 1861 | Confirmed by a secondary source; probable author is Metropolitan Filaret; in-game attribution — "Manifesto of 19 February 1861" |

Not allowed: the opening of the 1856 speech about "rumours" (out of context it means the opposite); anything found only on quote aggregator sites.

Print sources: «Голос минувшего», 1916, № 5–6, p. 393; Tatishchev S. S., Emperor Alexander II, vol. 1, Moscow, 1996, p. 331; Lyashenko L. M., Alexander II, Moscow, 2002, pp. 170–171 (in Russian).

## 10. Voice

Alexander's diplomacy dialogue is spoken in Russian in every interface language, with English and Russian subtitles. The loading narrator has Russian and English recordings. The game audio language selects the recording, which follows the standard era introduction.

The Windows build has recordings for 31 core diplomacy texts, separate audio for the two defeat texts, and trial routes for 137 additional statements, agenda reasons and trade-interface lines. The player confirmed loading narration, pause-menu restart and playback when a trade deal is concluded. Individual routes, the latest exit-button fix, trade edits and subtitles, both defeat variants and the full loading matrix still need verification. Voice integration targets Windows. See the [voice audit](../voice-coverage.ru.md) and [in-game checklist](TESTING.md).

Settings and feedback: `../voice-v2-plan.ru.md`; listening catalog: `../voice-review.ru.md`; integration and verification limits: `../voice-integration.ru.md` (Russian).

## Sources

- Alexander II: https://inventaire.io/entity/wd:Q83171
- The 1858 black-gold-white flag: https://cyclowiki.org/wiki/Чёрно-жёлто-белый_флаг
- JFD's Russia: Elisabeth (structural reference): `reference/samples/JFD-Russia-Elisabeth`
