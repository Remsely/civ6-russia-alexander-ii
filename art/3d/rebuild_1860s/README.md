# Александр II · модель 1860-х

Из корня проекта запусти `.\harness.ps1` для поиска текущей сцены и превью или `.\harness.ps1 check` для технических проверок. [Как проверить движение и найти кадр](../../../docs/harness.md).

В портретной сцене переработаны форма надбровий, складки межбровья, волоски бровей и поверхность глаз. На сравнении видны лицо целиком и оба глаза при совмещённом взгляде. [Рисунок, прежняя и обновлённая модели](../../build/rebuild-1860s/brow-character/review/published/face-eyes-cheek.png) · [Контуры бровей](../../build/rebuild-1860s/brow-character/review/published/hair-outline.png) · [Мимика и речь](../../build/rebuild-1860s/brow-character/motion/published/portrait-12fps.mp4) · [Замеры и условия сравнения](../../build/rebuild-1860s/brow-character/summary.ru.md)

Под нижними веками переработан переход в щёку. Складка века и расположенный ниже валик размечены по отдельности для каждого глаза. При моргании край века движется вместе с кожей. [Рисунок, до и после](../../build/rebuild-1860s/infraorbital/review/final/face-eyes-cheek.png) · [Наложение контуров](../../build/rebuild-1860s/infraorbital/review/final/registered-contours.png) · [Мимика и речь](../../build/rebuild-1860s/infraorbital/motion/final/portrait-12fps.mp4) · [Сечения и условия проверки](../../build/rebuild-1860s/infraorbital/summary.ru.md)

[Сравнение век до и после](../../build/rebuild-1860s/eyelid-fit/review/published/face-eyes-fitted.png) показывает анфас и три четверти с одинаковым направлением взгляда. В сцене `alexander_portrait.blend` веки огибают глазное яблоко у наружного угла и следуют за вертикальным движением глаза. [Обводки обоих глаз](../../build/rebuild-1860s/eyelid-fit/review/published/eyelid-contours.png) · [Моргание в движении](../../build/rebuild-1860s/eyelid-fit/motion/published/portrait-12fps.mp4) · [Условия и результаты проверок](../../build/rebuild-1860s/eyelid-fit/summary.ru.md).

[Исходная проверка портретного сходства](../../build/rebuild-1860s/likeness-diagnosis/diagnosis.ru.md) сопоставляет предыдущую версию модели с рисунком и прижизненными фотографиями. В листе приведены раздельные пробы ресниц, глубины наружного угла века и диаметра зрачка.

## Возрастные детали лица и исторический профиль

В сцене `alexander_portrait.blend` объём под нижним веком переходит в скулу через два мягких участка. Нависание у наружной части верхнего века, межбровье и верхняя часть носогубной складки заданы в геометрии. Мелкие складки лба, век и щёк построены в нейтральных координатах кожи. Отдельный слой задаёт цвет кожи, блеск и рельеф пор. [Рисунок, прежняя и текущая модели](../../build/rebuild-1860s/face-age/review/portrait-age-comparison.jpg) · [Крупный план в три четверти при одинаковом масштабе](../../build/rebuild-1860s/face-age/skin/original-mature-three-quarter-native.png) · [Восемь ракурсов](../../build/rebuild-1860s/face-age/review/all-views.jpg).

Для [сравнения носа с тремя прижизненными фотографиями](../../build/rebuild-1860s/face-age/nose/nose-mature-comparison.jpg) камеры подбирались по глазам, уху и подбородку. На музейном профиле 1860-х хорошо совпадают средняя и нижняя части спинки и закругление кончика. Разница у переносицы чувствительна к выбору наклона головы. [Параметры совмещения](../../build/rebuild-1860s/face-age/nose/registration-mature.json) · [Публикация краеведческого музея](https://www.vestarchive.ru/2013-3/2655-kollekciia-fotografii-chlenov-imperatorskoi-semi-romanovyh-v-fondah-krasnoiarskogo-kraevogo-kraevedc.html) · [Фотография Левицкого в Библиотеке Конгресса](https://www.loc.gov/item/99615678/).

Моргание, подмигивания, речь и крепление волос проверены на геометрии этой версии. Пигмент, складки и поры следуют за поверхностью в проверенных позах. [Кадры движения и результаты проверок](../../build/rebuild-1860s/face-age/qa/mature/summary.ru.md) · [Проверка материала](../../build/rebuild-1860s/face-age/skin/unified-material-audit-762d093e.json).

## Передняя прядь у правого виска

Зачёс огибает правый висок Александра. Вдоль гребня и на его внутреннем сгибе уложены 645 дополнительных волосков с креплением к голове и запаздыванием свободных концов при повороте. На внутренней стороне сгиба между волосками местами просматривается основание пряди. [Сравнение с референсом и предыдущей сценой](../../build/rebuild-1860s/front-wave/plates/release/front-wave-comparison.jpg) снято при одном освещении для обеих версий модели.

На [масках геометрии](../../build/rebuild-1860s/front-wave/plates/release/temple-arch-geometry.jpg) в правом профиле среднее отклонение внутреннего края пряди от рисунка уменьшилось с 15,84 до 12,98 пикселя, в три четверти с 8,61 до 6,40, в анфас с 4,97 до 4,80. Единица измерения соответствует рисунку шириной 512 пикселей. [Семь ракурсов](../../build/rebuild-1860s/front-wave/plates/release/head-seven-views.jpg) показывают голову целиком, [кадры анимации](../../build/rebuild-1860s/front-wave/motion-poses.jpg) показывают зачёс при повороте, моргании и речи.

## Профиль подбородка и передний зачёс

Предыдущая прибавка объёма под нижней губой дала слишком тяжёлый выступ в нижнем ракурсе. Текущий подбородок построен от сохранённой формы челюсти, предшествующей той правке. Его передняя точка немного отступает за нижнюю губу, а нижний край закругляется к щекам. [Сравнение подбородка](../../build/rebuild-1860s/chin-forelock/plates/chin-comparison.png) показывает форму в материале и прижизненный профиль Александра. Высота и глубина снимались с нейтральной поверхности, контрольные сечения проходят также через нижнюю губу. Усы на исторической фотографии скрывают край губы.

Передняя волна волос прилегает ближе ко лбу. [Сравнение зачёса](../../build/rebuild-1860s/chin-forelock/plates/forelock-comparison.png) показывает направление пряди от пробора. [Крупный план обоих профилей](../../build/rebuild-1860s/chin-forelock/plates/forelock-profiles.jpg) показывает, как край пряди сходит ко лбу. Затылок и основа висков взяты из предыдущей проверки объёма. [Подбородок с нижнего ракурса](../../build/rebuild-1860s/chin-forelock/plates/chin-same-angle.jpg) снят при одинаковом свете и в одинаковой позе для обеих версий.

## Предыдущая проверка подбородка и причёски

В [сравнении с пользовательским скриншотом](../../build/rebuild-1860s/scalp-relief/qa/chin/screenshot-comparison.jpg) обе версии сняты в ортографическом виде Blender с азимутом 52° и наклоном −28,4°. Кадр совмещён по деталям носа, губы и воротника. Под нижней губой добавлен объём по сторонам от середины подбородка. [Архивный профиль и фотография в три четверти](../../build/rebuild-1860s/scalp-relief/qa/chin/chin-photo-comparison.jpg) служат ориентирами для этой формы. [Сечения поверхности](../../build/rebuild-1860s/scalp-relief/qa/chin/chin-sections.json) измерены на постоянной глубине и высоте.

На [листе причёски](../../build/rebuild-1860s/scalp-relief/plates/hair-comparison.png) рисунок, прежняя и текущая модель показаны в одних ракурсах. Высота прядей уменьшена у верхнего затылка и локально над ушами. Край правого виска отведён по поверхности головы. Анфас и затылок художественного референса в одной зоне расходятся на 10–22 пикселя из 512. Там использован промежуточный контур. [Наложения](../../build/rebuild-1860s/scalp-relief/measure/registered-release.png) и [проверка крепления волос](../../build/rebuild-1860s/scalp-relief/qa/release-contacts/scalp-contact-audit.json) относятся к этой версии.

## Предыдущая правка нижней части лица

Нижние щёки переходят в широкую дугу челюсти. Подбородочная подушка округляется по бокам, а край в профиль сохраняет глубину портрета. [Сравнение с рисунком](../../build/rebuild-1860s/jaw-contour/plates/lower-face-comparison.jpg) включает анфас, три четверти и проверку модели снизу. Для нижнего ракурса есть только сопоставление двух версий модели. [Сечения сетки](../../build/rebuild-1860s/jaw-contour/jaw-sections.jpg) показывают ширину передней части челюсти на трёх уровнях. [Профили и затылок](../../build/rebuild-1860s/jaw-contour/plates/lower-face-side-views.jpg) и [контуры кожи под бакенбардами](../../build/rebuild-1860s/jaw-contour/plates/lower-face-bare-contours.jpg) сняты одними камерами для обеих версий.

## Предыдущая правка век и надбровий

На рисунке в три четверти Александр смотрит в сторону зрителя. Для сравнения обе версии модели сняты с одинаковым поворотом глаз через контроллер `Eyes | Gaze`. [Сравнение направлений взгляда](../../build/rebuild-1860s/portrait-views/gaze-reference.jpg) показывает этот поворот на одной и той же голове при неподвижной камере.

[Референс, прежняя и текущая модели](../../build/rebuild-1860s/portrait-views/face-likeness.jpg) показаны в анфас и в три четверти. Для второго ряда камера подобрана по ориентирам носа, уха, подбородка и межбровья и зафиксирована для обеих моделей. [Веки и форма щёк крупным планом](../../build/rebuild-1860s/portrait-views/eyelid-likeness.jpg) показаны в тех же координатах. В нижнем ряду отдельно приведены реконструкция лица без бороды и поверхность обеих моделей со скрытыми бакенбардами.

Форму мягких тканей щёк и внутреннего надбровного гребня задаёт сетка. Нижнее веко переходит в щёку широким валиком. При моргании его форма меняется отдельно для каждого глаза. Корни верхних ресниц следуют за поверхностью века на трёх уровнях детализации. Мелкий рельеф кожи вокруг глаз хранится отдельно от пигмента и освещается в сцене.

[Подмигивание правым и левым глазом](../../build/rebuild-1860s/portrait-views/wink-reference.jpg) снято по отдельности и сопоставлено с рисунком мимики. [Контуры при полном моргании](../../build/rebuild-1860s/portrait-views/brow-blink-comparison.png) показывают, насколько опускается середина каждой брови. На [листе в одном масштабе](../../build/rebuild-1860s/portrait-views/brows-reference.png) видны форма обеих бровей и направление волосков в анфас. Область глаз можно сравнить с рисунком [в анфас](../../build/rebuild-1860s/portrait-views/eye-comparison-front.jpg) и [с обеих сторон в профиль и три четверти](../../build/rebuild-1860s/portrait-views/eye-comparison-sides.jpg). На каждом листе рядом стоят референс, прежняя и текущая модели. Отдельно обведены костный гребень, бровь, складка века, разрез глаза, нижнее веко и слёзная борозда. [Ракурсы со скриншотов](../../build/rebuild-1860s/portrait-views/brow-refit-cameras.jpg) показывают выступ над глазом сбоку и левую бровь снизу. [Те же ракурсы с убранными волосками](../../build/rebuild-1860s/portrait-views/brow-refit-skin.jpg) позволяют рассмотреть сам рельеф. [Крупные планы в движении](../../build/rebuild-1860s/portrait-views/eye-expressions.jpg) показывают, как меняется расстояние между бровью и веком.

[Брови, межбровье, усы и бакенбарды](../../build/rebuild-1860s/portrait-views/brows-temples-profile.jpg) приведены рядом с рисунками в анфас, три четверти и профиль. Для сравнения линий бровей используются ориентиры глаз, а для усов и бакенбард в левом профиле — совмещение лба и носа со сдвигом на 16 пикселей. [Верх виска у ушной раковины](../../build/rebuild-1860s/portrait-views/upper-ear-gap.jpg) показан отдельно в двух профилях. [Сравнение в ракурсах скриншотов](../../build/rebuild-1860s/portrait-views/screenshot-angles.jpg) показывает изменения с пользовательских точек обзора.

В [круговом сравнении головы](../../build/rebuild-1860s/portrait-views/turntable.html) обе версии сняты одной камерой через каждые 10°. По отдельности включаются контуры бровей, межбровья, усов, бакенбард, волос над ухом, наружного угла глаза, ушной чаши и левого завитка усов. Стороны указаны от лица Александра. [Сводный лист](../../build/rebuild-1860s/portrait-views/three-details.jpg) показывает угол глаза, чашу уха и завиток рядом с портретными референсами в анфас и профиль.

## Просмотр модели и мимики

Откройте [Александра в мундире](alexander_portrait.blend) в Blender 4.5. В сцене `AUDIENCE` камера показывает лицо, награды и кушак. В списке сцен выберите `PORTRAIT` для мимики крупным планом или `WORK` для фигуры в полный рост. Все три сцены используют одни и те же редактируемые объекты. Пробел запускает шестисекундную пробу движения в 24 кадра/с.

| Кадр | Что смотреть |
| --- | --- |
| 1 | Нейтральная поза, открытые глаза и сомкнутые губы |
| 11 | Полное моргание |
| 35 | Улыбка, движение уголков рта и усов, поворот головы и перевод взгляда |
| 69 | Нахмуренные брови и поворот в другую сторону |
| 80 | Моргание внутри выражения |
| 109 | Открытая гласная «А», положение языка, зубов, жест правой кисти и посадка обшлага |
| 127 | Вытянутые губы для «О/У» |
| 144 | Возврат к исходной позе |

Локальные материалы проверки можно открыть отдельно от Blender. [Мимика крупным планом, 24 кадра/с](../../build/rebuild-1860s/jaw-contour/motion/portrait-24fps.mp4) · [Поза и жесты в предыдущей съёмке](../../build/rebuild-1860s/structure-pass/delivery/audience-frames/audience-motion.gif) · [Детали лица до и после](../../build/rebuild-1860s/portrait-views/portrait-details.jpg) · [Голова с наложением контура](../../build/rebuild-1860s/portrait-views/iteration-comparison.jpg) · [Мундир с четырёх сторон](../../build/rebuild-1860s/portrait-views/uniform-comparison.jpg).

Для проверки сходства по отдельным чертам сохранены [уголки глаз, брови и переносица](../../build/rebuild-1860s/portrait-views/eye-registration.png), [возрастные складки](../../build/rebuild-1860s/portrait-views/age-guides.jpg), [контуры усов в анфас](../../build/rebuild-1860s/portrait-views/groom/front-facial-contours.jpg), [волосы над правым](../../build/rebuild-1860s/portrait-views/groom/right-scalp-contours.jpg) и [левым ухом](../../build/rebuild-1860s/portrait-views/groom/left-scalp-contours.jpg), [силуэт мундира и брюк в четырёх видах](../../build/rebuild-1860s/portrait-views/figure-guides.jpg). На листе глаз бирюзовая линия обводит цель, охристая показывает измеренную границу видимой поверхности глазного яблока. Расстояние между зрачками отмечено отдельно. На профильных кропах переносицы рисунок и рендер совмещены по верхней части лба. На ростовых видах руки разведены для сверки плеч, талии и посадки одежды.

Общий [лист сравнения в анфас](../../build/rebuild-1860s/portrait-views/portrait-and-coat.jpg) показывает лицо и мундир рядом с референсом и предыдущей моделью. На [чертеже глаз](../../build/rebuild-1860s/portrait-views/eye-blueprints.png) можно сравнить предыдущую и текущую форму в четырёх ракурсах. В [сравнении без волос и рисунка кожи](../../build/rebuild-1860s/portrait-views/facial-form.jpg) видно, как свет ложится на надбровье и обе щеки. Полный [векторный комплект](../../build/rebuild-1860s/portrait-views/contour-drawings.zip) включает чертежи головы, фигуры и прозрачные растровые слои для совмещения.

Четыре листа одежды сняты до последней правки надбровий. На них видны [посадка мундира](../../build/rebuild-1860s/portrait-views/coat-structure.jpg), [мундир в движении](../../build/rebuild-1860s/portrait-views/coat-motion.jpg), [сукно, шнуры и муар крупным планом](../../build/rebuild-1860s/portrait-views/textiles.jpg) и [ширина ленты и размеры орденов](../../build/rebuild-1860s/portrait-views/decorations.jpg).

При сборке `finish_likeness` уточняет переносицу, крылья носа, костный край глазницы, переход от нижнего века к щеке и нижнюю дугу подбородка. Деформирующая решётка задаёт наклон лба и распределение объёма щеки. Форма и направление прядей усов, бровей и передней волны причёски задаются на существующих волосках. После изменения кожи функция заново привязывает их к лицу в мимических позах. Мелкая фактура на скулах, висках и ушах следует за кожей. На мундире геометрия задаёт проймы, посадку талии и складки. Диагональное переплетение сукна следует за тканью при сгибании рук. Витки аксельбанта, кольца орденов и кромки пластрона можно редактировать отдельно.

На объекте `Alexander II | Body` расположены ключи `Blink.L`, `Blink.R`, `Expression | Content`, `Expression | Stern`, `Speech | Open` и `Speech | Round`. Чтобы опробовать собственную комбинацию ползунков, временно отключите действие ключей формы в редакторе действий. Стороны подписаны от лица Александра. Усы, бакенбарды и брови следуют за своими участками кожи. Кость `Head` позволяет повернуть голову и наклонить её, отдельный параметр `Strand lag` задаёт запаздывание свободных концов прядей. Смыкание век учитывает второй уровень Multires. Для проверки моргания оставьте его включённым.

Причёска, брови и бакенбарды находятся в коллекциях `Scalp`, `Brows`, `Whiskers`. Мундир со стойкой и обшлагами находится в `Tunic`, шаровары и сапоги — в `Lower dress`. Эполеты, аксельбант на правом плече, награды, Андреевская лента, кушак и сабля на двух пасиках собраны в `Orders and waist sash`. За цвет и крой костюма отвечает [комплект референсов с историческими источниками](../../source/alexander-ii-1860s/modeling/costume/README.md). Положение ленты на спине и форма сапог реконструированы по дополнительным видам.

Горизонтальный и вертикальный поворот обоих глаз задают параметры `Yaw` и `Pitch` объекта `Eyes | Gaze`. В демонстрации глаза переводят взгляд перед поворотом головы. Верхние и нижние веки имеют объёмные складки, которые разглаживаются при моргании. Отражение в глазах создаёт отдельный студийный источник света.

За плечи, локти и кисти отвечает `Alexander II | Audience rig`. В позе аудиенции руки опущены, правая сопровождает речь, левая проходит рядом с ножнами. Переключатель **Armature → Skeleton → Rest Position** на этом риге возвращает руки в исходную позу для сравнения с ростовыми листами.

## Повторная сборка одетой модели

Для воспроизводимой сборки из корня репозитория используй `.\harness.ps1 build --fresh`. Проверенная версия Blender 4.5.10, четыре потока на процесс. [Слой авторских данных и проверка копии](../../../docs/harness-repro.md).

Ниже показаны отдельные вызовы для пустого каталога вывода. Нужны Blender 4.5 и Python с Pillow для сравнительных листов. Библиотеки компонентов создаются в `art/build/rebuild-1860s`.

```powershell
$src = 'art/3d/rebuild_1860s'
$out = 'art/build/rebuild-1860s'
blender -b --factory-startup --disable-autoexec "$src/alexander_foundation.blend" -t 4 --python-exit-code 1 --python "$src/portrait_skin.py" -- --out "$out/portrait-neutral.blend"
blender -b --factory-startup --disable-autoexec "$out/portrait-neutral.blend" -t 4 --python-exit-code 1 --python "$src/portrait_blink.py" -- --out "$out/portrait-skin.blend"
blender -b --factory-startup --disable-autoexec "$out/portrait-neutral.blend" -t 4 --python-exit-code 1 --python "$src/scalp_waves.py" -- --output "$out/scalp-waves.blend"
blender -b --factory-startup --disable-autoexec "$out/portrait-neutral.blend" -t 4 --python-exit-code 1 --python "$src/whiskers_groom.py" -- --library "$out/whiskers-groom.blend"
blender -b --factory-startup --disable-autoexec "$src/alexander_foundation.blend" -t 4 --python-exit-code 1 --python "$src/lower_dress.py" -- --output "$out/lower-dress.blend"
blender -b --factory-startup --disable-autoexec "$src/alexander_foundation.blend" -t 4 --python-exit-code 1 --python "$src/tunic_build.py" -- --output "$out/tunic.blend"
blender -b --factory-startup --disable-autoexec "$out/portrait-skin.blend" -t 4 --python-exit-code 1 --python "$src/assemble_portrait.py" -- --output "$out/portrait-procedural.blend"
blender -b --factory-startup --disable-autoexec "$out/portrait-procedural.blend" -t 4 --python-exit-code 1 --python "$src/portrait_finish.py" -- --output "$out/alexander_portrait.blend"
```

## Проверка сохранённой модели

Следующие команды проверяют лицо, посадку волос и воротника, ход кистей и рукавов, зазор до ножен и возврат в нейтральную позу. Для ростовых сравнений руки автоматически возвращаются в исходную A-позу. Контур анфаса и профилей строится по альфа-каналу рендера в камерах ортографических референсов. Отдельный вид в три четверти служит для проверки объёма.

```powershell
$model = "$src/alexander_portrait.blend"
blender -b $model -t 3 --python-exit-code 1 --python "$src/performance_review.py" -- "$out/portrait-performance"
blender -b $model -t 3 --python-exit-code 1 --python "$src/portrait_motion_review.py" -- "$out/neck-final-audit.json"
blender -b $model -t 3 --python-exit-code 1 --python "$src/speech_review.py" -- "$out/portrait-speech"
blender -b $model -t 3 --python-exit-code 1 --python "$src/audience_review.py" -- "$out/audience-review.json"
blender -b $model -t 3 --python-exit-code 1 --python "$src/portrait_blink_review.py" -- --out "$out/blink-audit.json"
blender -b $model -t 3 --python-exit-code 1 --python "$src/whisker_review.py" -- "$out/whisker-contact-audit.json"
blender -b $model -t 3 --python-exit-code 1 --python "$src/scalp_review.py" -- "$out" --contacts
blender -b $model -t 3 --python-exit-code 1 --python "$src/review_foundation.py" -- "$out/portrait-views" --samples 20
blender -b $model -t 3 --python-exit-code 1 --python "$src/performance_review.py" -- "$out/portrait-frames" --motion --gpu --samples 44
blender -b $model -t 3 --python-exit-code 1 --python "$src/performance_review.py" -- "$out/audience-frames" --scene AUDIENCE --motion --gpu --samples 32
python "$src/portrait_sheets.py" "$out/final-views" "$out/portrait-views" --frames "$out/portrait-frames" --audience-frames "$out/audience-frames"
```

Чтобы повторить обводки, снимите исходную и изменённую сцены через `review_foundation.py` с одинаковыми камерами и числом сэмплов. Для каждой сохраните отдельный JSON командой `blender -b $model --python-exit-code 1 --python "$src/portrait_eye_guides.py" -- sample $outputJson`. Подкоманда `sheet` принимает два JSON и два каталога рендеров. Для складок кожи те же каталоги использует `portrait_age_review.py`. Наложения фигуры строит `portrait_figure_registration.py -- --views <каталог рендеров> --output <каталог наложений>` в Blender.

Для измерения контура волос укажите в `$beforeModel` исходный файл Blender, в `$beforeViews` и `$afterViews` каталоги соответствующих снимков. Blender присваивает коже, волосам, усам и бакенбардам раздельные цвета на время съёмки. На листах белыми точками отмечен измеренный край волос, отрезками — расстояние до контура референса.

```powershell
blender -b $beforeModel -t 3 --python-exit-code 1 --python "$src/portrait_groom_ids.py" -- "$out/before-ids"
blender -b $model -t 3 --python-exit-code 1 --python "$src/portrait_groom_ids.py" -- "$out/after-ids"
python "$src/portrait_groom_measure.py" "$out/before-ids" "$out/after-ids" "$afterViews/groom-measurements.json"
python "$src/portrait_groom_review.py" $beforeViews $afterViews "$afterViews/groom"
```

GIF содержит каждый второй кадр и сохраняет исходную длительность сцены. Для видео в 24 кадра/с доснимите промежуточные кадры и соберите их с помощью FFmpeg.

```powershell
$even = 1..71 | ForEach-Object { 2 * $_ }
blender -b $model -t 4 --python-exit-code 1 --python "$src/performance_review.py" -- "$out/portrait-even" --motion --gpu --samples 44 --frames $even
python "$src/portrait_sheets.py" "$out/final-views" "$out/portrait-views" --frames "$out/portrait-frames" --even-frames "$out/portrait-even"
```

Для подготовки исходного каталога `final-views` используйте команды проверки основы ниже. Файл сохраняет авторские кривые и скульпт высокого разрешения. Для игровой версии потребуются облегчённые волосы и одежда, экспорт скелета и движений в формат Civ VI и синхронизация с озвучкой. Кисти в этой сцене сохраняют открытую форму, ноги стоят неподвижно.

## Предыдущая анатомическая основа

Откройте [рабочую модель](alexander_foundation.blend) в Blender 4.5. Сцена `WORK` показывает фигуру в нейтральной A-позе. В списке сцен выберите `PORTRAIT` для крупного плана. В обоих видах редактируется одна фигура. Если камера вышла из активного вида, нажмите `Num0`.

## Слои сцены

- В коллекции `Anatomy` лежат единая сетка тела и головы и два отдельных глаза. Базовая клетка задаёт пропорции и суставы. Ключ `Alexander II | Portrait` задаёт крупную форму лица и связан с посадкой глаз. Два уровня `Portrait | Sculpt surface` хранят мелкую геометрию. Форму удобнее рассматривать при значении портретного ключа 1.
- `BODY`, `HEAD` и `UNIFORM` содержат упакованные референсы. Включите видимость нужной коллекции в Outliner и перейдите в ортографический вид. `Num3` показывает анфас, `Num1` — правый профиль Александра, `Ctrl+Num1` — левый. За масштаб принята высота фигуры H=1. Для согласования независимого крупного плана с ростовым листом плоскости головы уменьшены до 95% относительно макушки и смещены вперёд на 0,044 H.
- В `Studio` находятся освещение и две камеры. Слой волос, костюм и риг относятся к следующим этапам. Для последовательных правок сохраняйте отдельные версии сцены.

## Источники и воспроизведение

[Исходная анатомическая сетка Blender Studio CC0 и команды подготовки тела](body_source.md) · [Референсы фигуры, лица и мундира](../../source/alexander-ii-1860s/modeling/README.md).

После создания `body.blend` и `body-normalized.blend` командами из описания тела выполните из корня проекта:

```powershell
$src = 'art/3d/rebuild_1860s'
$out = 'art/build/rebuild-1860s'
blender -b "$out/body.blend" --python-exit-code 1 --python "$src/face_build.py"
blender -b --python-exit-code 1 --python "$src/assemble_foundation.py" -- "$out/face.blend"
```

## Как повторить проверку

### Чертёж контуров

[Сравнение по отдельным деталям лица](../../build/rebuild-1860s/portrait-views/face-details.html) показывает один выбранный контур крупно для каждого доступного ракурса. Стрелки переключают детали в порядке от глаз до линии роста волос. Снимите флажок «Обводка на портрете», чтобы оценить саму поверхность. На правой панели остаются наложенные линии. [Печатные листы в PNG](../../build/rebuild-1860s/portrait-views/facial-feature-plates.zip) используют исходную регистрацию камер.

[Сводный лист шести деталей](../../build/rebuild-1860s/portrait-views/featured-face-details.jpg) показывает снимки без линий рядом с контурами. В соседней папке [trace-sources](../../build/rebuild-1860s/portrait-views/trace-sources) лежат измерения, ручные обводки и зарегистрированные снимки губ. Для повторного построения атласа этой пары сцен передайте `--detail-overrides` с путём к её `facial-lines.json`. При работе со следующей версией заново проверьте обводки мягких тканей и ушного хряща по её снимкам. Атлас проверяет хэши обеих сцен.

Для губ есть отдельный анфас с отключёнными усами. Его ориентиром служит вспомогательная реконструкция лица без усов, совмещённая по зрачкам. Граница цвета губ и гребень их объёма вынесены на разные листы. В обычных ракурсах видимые границы кожи обрезаются по маске объёмных волос. Для левого профиля лба, носа, уха и подбородка переключатель локального совмещения сдвигает оба контура модели на 16 пикселей влево в столбце наложения. Смещение измерено по силуэту лба, межбровья, носа и подбородка. Фотографии сохраняют исходную регистрацию.

[Открыть интерактивный атлас](../../build/rebuild-1860s/portrait-views/contours.html). Выберите сторону от лица Александра и включите «Глаза крупно». Слои показывают надбровную дугу, волоски брови, верхнюю складку, разрез век, радужку, зрачок и нижний переход к щеке. «Расхождения брови и век» соединяет точки двух разметок в общих столбцах. Линейка и экспорт SVG работают в координатах исходного кадра.

Новая пара сохранённых портретных сцен снимается в отдельных процессах Blender. Для формирования чертежей нужны Python с OpenCV, NumPy и Pillow. Запустите из корня проекта, подставив пути к двум версиям:

```powershell
python art/3d/rebuild_1860s/portrait_contour_atlas.py --before-blend $before --after-blend $after --out art/build/rebuild-1860s/contour-study
```

Каталог результата содержит автономный HTML, общие листы головы и фигуры, лист глаз и результаты измерений. Точки складок на модели восстанавливаются по кривизне поверхности, границы радужки и бровей — по видимой геометрии. Камера и хэш сцены входят в метаданные экспортируемого SVG. В режиме исходной регистрации сохраняется кадрирование каждой пластины. Сдвиг для локального сравнения по глазу показан под листом. Контрольный вид в три четверти и отдельные рисунки затылка и профилей допускают расхождения проекций.

Ниже исходная база и подогнанная модель сняты в одинаковом освещении и неподвижных камерах. Анфас, профили и спина привязаны к плоскостям референсов. Три четверти служат независимой проверкой объёма. Проекции роста, положения рук и объёма волос на исходных рисунках приблизительны.

```powershell
blender -b --python-exit-code 1 --python "$src/assemble_foundation.py" -- "$out/body-source/body-normalized.blend" --output "$out/source-review.blend"
blender -b "$out/source-review.blend" --python-exit-code 1 --python "$src/review_foundation.py" -- "$out/source-views" --samples 16 --views body-front body-right body-back head-front head-right head-three-quarter
blender -b "$src/alexander_foundation.blend" --python-exit-code 1 --python "$src/review_foundation.py" -- "$out/final-views" --samples 16 --against "$out/face.blend"
blender -b "$src/alexander_foundation.blend" --python-exit-code 1 --python "$src/review_foundation.py" -- "$out/repeated-view" --samples 16 --views head-right
.venv/Scripts/python.exe "$src/comparison_sheets.py" "$out/source-views" "$out/final-views" --repeat "$out/repeated-view"
blender -b "$src/alexander_foundation.blend" --python-exit-code 1 --python "$src/face_check.py" -- --out "$out/portrait-contact.json"
.venv/Scripts/python.exe tools/blend.py audit "$src/alexander_foundation.blend" --scene WORK
```

В `final-views` сохраняются исходные рендеры, сравнения тела и головы, лист сечений и `audit.json`. В отчёте указаны камеры, хэши сцены и референсов, связность сетки и пересечения сглаженной поверхности. Перенос фигуры в рабочую сцену проверяется по координатам вершин тела и обоих глаз. При повторной съёмке контрольного вида сравниваются декодированные пиксели. Для испытаний моргания, речи, плеч и кистей следующим этапом потребуются риг и сохранённые позы.

В нейтральном анфасе проверяются площадь видимого участка каждого глаза и направление граней глазных яблок. Отдельная команда `face_check.py` ищет самопересечения тела в пяти положениях портретного ключа от 0 до 1.
