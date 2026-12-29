---
name: civ6-mod-build
description: Сборка BLP через SDK cooker, XLP, ModBuddy, .dep и Art.xml. Используй для пересборки пакетов, установки сборки и устранения ошибок сборки.
---

# Сборка без ModBuddy

Для локальной сборки из корня выполни `.venv\Scripts\python.exe tools\build.py --no-install`. Проверяй результат в `mod/`. При наличии речевого банка скрипт также запускает `tools/voice_animations.ps1`. Для сравнения уже установленной копии используй `civ6-mod-verify`.

Если в задачу входит установка, сначала проверь целевую папку. `.venv\Scripts\python.exe tools\build.py` без флага после сборки вызывает `install.py`.

`build.py` вызывает `...\Civilization VI SDK\AssetModTools\Cooker\Civ6AssetCooker_FinalRelease.exe --mode XLP` для каждого `mod/XLPs/*.xlp` и платформ Windows/MacOS, `--pantry` = `mod/` + пантри SDK Assets по `RequiredGameArtIDs` из `.dep`. Результат в `mod/Platforms/*/BLPs/` совпадает с ModBuddy байт в байт. При наличии FGX лидера после cook проверяются палитры костей BLP обеих платформ; при ошибке установка останавливается. Отдельная проверка: `python tools/validate.py --leader-bindings`.

Перед установкой проверь исходный worktree и целевой каталог: `install.py` удаляет каталог установленного мода целиком, включая файлы вне `<Files>`. Не теряй чужие или вручную изменённые файлы; при необходимости сохрани их вне `Mods`. После установки сверь состав и хеши значимых файлов с нужной сборкой. Если игра уже запущена, текущий процесс может использовать прежние данные: сообщи, что лежит в `Mods` и нужен ли перезапуск, а не называй это тем, что уже загружено в игру. Для временной диагностики обозначь отличие от обычной сборки и способ отката.

## Что когда запускать
- Правка картинок: `slice_art.py` → `make_art.py` → `make_leader3d.py` (если включён 3D-лидер: `make_art.py` перезаписывает `Leaders.artdef` и `.dep`) → `build.py --no-install`.
- Правка `.fgx`/`.ast` 3D-лидера → `build.py --no-install` (пакет `leaders/leader_remsely_alexander_ii`).
- Правка `.modinfo` → `make_modbuddy.py` (если пользователь работает в ModBuddy) → `build.py --no-install`.
- Новый файл BLP появляется только после cook: `make_leader3d.py` вносит его в `<Files>`, когда он есть на диске.

## Проверка результата (вместо «вроде собралось»)
- Вывод `build.py`: `ok` по каждому XLP; при `FAIL` печатается лог cooker. Предупреждение «99 percent solid color» безвредно.
- В `mod\RemselysAlexanderII.dep` наш id `9c1f5b0e-…` и `PackageDependencies` у `Leader`, `LeaderFallback`, `UITexture`; в `<ArtDefDependencies>` три artdef.
- Есть `Platforms/Windows/BLPs/{UI/Icons,LeaderFallbacks,leaders/leader_remsely_alexander_ii}.blp`.
- После установки и запуска игры пользователем: `ArtDef.log` — `Loading Package: C:/.../Mods/RemselysAlexanderII/...blp` для каждого пакета; `Modding.log` — `ModArtLoader - Loading RemselysAlexanderII.dep`. Логи в `%LOCALAPPDATA%\Firaxis Games\Sid Meier's Civilization VI\Logs\` читаю сам.
- Что в игре не проверено — так и говорю.

## ModBuddy (если пользователь всё же собирает в нём)
- Решение `RemselysAlexanderII.civ6sln` в корне, проект `mod/RemselysAlexanderII.civ6proj` — генерирует `tools/make_modbuddy.py` из `.modinfo` (руками не править). Мод в `mod/`, а не в корне: Asset Editor и cooker сканируют всю папку проекта и ломаются о `reference/` (junction на игру и SDK).
- ModBuddy при сборке пишет **свой** `.dep` из `.Art.xml`. Пустые списки пакетов в Art.xml = в игре пропадают портрет, иконка, фон загрузки, а вместо 3D-лидера Клеопатра. Поэтому `make_modbuddy.py` строит Art.xml из нашего `.dep`, а проект после сборки копирует наш `.dep` (цель `RestoreDep`). После смены проекта ModBuddy нужно закрыть и заново открыть решение — иначе он собирает старую версию из памяти.
- Сборка ModBuddy кладёт мод в ту же папку, что `install.py` (`Mods\RemselysAlexanderII`): последняя сборка перезаписывает предыдущую.

## Озвучка

Если изменён только аудиобанк и не изменились игровые арт-ассеты или их длительности, повторный cook арта может не требоваться. Конкретную сборку банка, зависимости и проверку речи см. в `civ6-leader-voice`; наличие BLP платформы не доказывает работоспособности её аудио.
