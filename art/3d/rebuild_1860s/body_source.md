# Анатомическая основа

Тело построено на **Body Male - Realistic** из официального [Blender Studio Human Base Meshes v1.4.1](https://www.blender.org/download/demo-files/), распространяемого под [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Архив [human-base-meshes-bundle-v1.4.1.zip](https://mirror.blender.org/demo/asset-bundles/human-base-meshes/human-base-meshes-bundle-v1.4.1.zip), SHA-256 `811f43accbb31a88266d932f8f5563b2d13586fca0ba2693aad1f5fe582b3515`. Использованы `GEO-body_male_realistic` и два глазных яблока из одноимённого набора объектов.

В чистой клетке 10 582 вершины, 10 570 четырёхугольных граней и 20 треугольников, одна замкнутая компонента и исходная развёртка. Голова, шея, торс, конечности и пальцы соединены общей сеткой. Порядок вершин и граней сохранён. Модификатор **Surface preview** сглаживает поверхность, клетка доступна в Edit Mode. Глаза **Eye.L** и **Eye.R** имеют отдельные центры вращения.

## Сцена и стыковка

Готовый компонент — `art/build/rebuild-1860s/body.blend`, коллекция **Alexander II | Anatomy**, объект **Alexander II | Body**. Подошвы на Z=0, макушка клетки на Z=1, X=0 на уровне лодыжек, +X вперёд, +Y анатомическое лево. Стопы развёрнуты вперёд, руки сведены к нейтральной A-позе, кисти расслаблены. Объём корпуса подогнан по `modeling/body/{front,profile,back}.png`, кисти сверены с `hands-concept.png`. При согласовании профиля учтено, что рука на рисунке расположена иначе, чем на анфасе и сзади.

`body-source/body-normalized.blend` в той же папке сборки — исходная клетка после перехода в шкалу и оси проекта. Готовое тело сохраняет координаты донора при Z≥.872. Для объединения с портретной формой можно прибавить дельты координат от нормализованной клетки к вершинам готового тела с теми же индексами.

Последняя правка согласует высоту трапеций с кромками анфаса и спины и глубину груди с правым профилем. Ключ `--collar-delta` сохраняет JSON со смещениями от предыдущей формы тела. `entries` содержит пары `[индекс вершины, [ΔX, ΔY, ΔZ]]` в единицах H. При переносе на уже собранную предыдущую фигуру одинаковое смещение добавляется к соответствующей вершине в базовой форме и каждом ключе формы.

## Пересборка

Распакуйте архив в `art/build/rebuild-1860s/body-source/`, чтобы файл `human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend` был в этой папке. Другой путь можно передать через `--bundle`.

```powershell
blender -b --factory-startup --python-exit-code 1 --python art/3d/rebuild_1860s/body_build.py
blender -b --factory-startup --python-exit-code 1 --python art/3d/rebuild_1860s/body_build.py -- --normalize-only --output art/build/rebuild-1860s/body-source/body-normalized.blend
blender -b art/build/rebuild-1860s/body.blend --python-exit-code 1 --python art/3d/rebuild_1860s/body_review.py -- --output art/build/rebuild-1860s/body-review
```
