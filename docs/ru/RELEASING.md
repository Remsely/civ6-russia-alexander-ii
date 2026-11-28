# Выпуск релиза

Английское зеркало: [`../en/RELEASING.md`](../en/RELEASING.md). Проверка перед релизом — [`TESTING.md`](TESTING.md).

Из файла `VERSION` берётся версия для имени архива и тега. При подготовке новой версии повысьте её вместе с целочисленным атрибутом `version` в `.modinfo`.

## Перед релизом

1. `.venv\Scripts\python.exe tools\validate.py` — 0 ошибок.
2. Запустите `.venv\Scripts\python.exe tools\install.py`, пройдите игровые проверки и просмотрите записи мода в логах. Цвета и список городов проверяйте в новой партии. Если выпуск меняет загрузку или обновление существующей партии, проверьте её на подходящем сохранении. [Игровой чек-лист](TESTING.md)
3. Если менялись картинки: `slice_art.py`, `make_art.py`, `make_leader3d.py` (если 3D-лидер включён), пересборка BLP (`tools\build.py`), затем `make_preview.py`.
4. Сверьте `VERSION`, целочисленный `version` в `.modinfo`, оба ченджлога и двуязычные заметки. Создайте коммит с итоговыми изменениями выпуска.

## GitHub Releases

```powershell
.\.venv\Scripts\python.exe tools\package.py
```

В архиве находится папка `RemselysAlexanderII` для распаковки в `Mods`. Сверьте содержимое архива с итоговым манифестом и проверьте SHA-256. Подготовьте единый файл заметок с полным английским текстом и соответствующим русским переводом следом. Оба ченджлога обновляйте отдельно.

Публикуйте выпуск после согласования, с проверенного коммита в ветке выпуска. Используйте HTTPS и авторизацию GitHub CLI. [Доступ к GitHub](../git-access.md)

```powershell
$releaseVersion = (Get-Content VERSION -Raw).Trim()
$releaseTag = "v$releaseVersion"
$releaseRepository = 'Remsely/civ6-russia-alexander-ii'
$releaseArchive = "dist/release/RemselysAlexanderII-$releaseTag.zip"
$releaseNotes = '<путь-к-файлу-заметок>'
git tag $releaseTag
git -c 'credential.helper=' -c 'credential.helper=!"C:/Program Files/GitHub CLI/gh.exe" auth git-credential' push "https://github.com/$releaseRepository.git" "refs/tags/$releaseTag"
& 'C:/Program Files/GitHub CLI/gh.exe' release create $releaseTag $releaseArchive "$releaseArchive.sha256" --repo $releaseRepository --verify-tag --title $releaseTag --notes-file $releaseNotes
```

Для альфы добавьте флаг `--prerelease` к команде создания выпуска.

В архив входят манифест мода и все файлы из `<Files>`. Файлы для разработки и документация остаются в репозитории.

## Steam Workshop

Текст, превью и настройки Workshop находятся в `workshop/description.bbcode`, `workshop/preview.png` и `workshop/workshop.json`. Превью 512 × 512 собирает `tools/make_preview.py`. У черновика скрытая видимость (`visibility` 2). Загрузите проверенную сборку через ModBuddy или steamcmd с аккаунта, на котором есть Civilization VI. После публикации запишите ID страницы в поле `publishedfileid` в `workshop.json`. В мод входят BLP для Windows и macOS. Игровая проверка пока проводилась на Windows.
