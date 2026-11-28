# Release Process

Russian version: [`../ru/RELEASING.md`](../ru/RELEASING.md). Pre-release testing: [`TESTING.md`](TESTING.md).

The `VERSION` file supplies the version in the archive name and tag. Increase it alongside the integer `version` attribute in `.modinfo` when preparing a new release version.

## Before release

1. `.venv\Scripts\python.exe tools\validate.py` — 0 errors.
2. Run `.venv\Scripts\python.exe tools\install.py`, follow the in-game checklist and review the mod's log entries. Use a new game for colors and the city list. Test an existing save if the release changes how an existing game loads or updates. [In-game checklist](TESTING.md)
3. If images changed: `slice_art.py`, `make_art.py`, `make_leader3d.py` (with the 3D leader on), rebuild BLPs (`tools\build.py`), then `make_preview.py`.
4. Check `VERSION`, the integer `version` in `.modinfo`, both changelogs and the bilingual release notes. Commit the final release changes.

## GitHub Releases

```powershell
.\.venv\Scripts\python.exe tools\package.py
```

The archive contains the `RemselysAlexanderII` folder to unpack into `Mods`. Compare the archive against the final mod manifest and verify its SHA-256. Prepare one release-notes file with the full English description followed by its Russian counterpart. Keep both changelogs up to date separately.

Publish after approval, using the verified release commit on the release branch. Use HTTPS authentication through GitHub CLI. [Git access](../git-access.md)

```powershell
$releaseVersion = (Get-Content VERSION -Raw).Trim()
$releaseTag = "v$releaseVersion"
$releaseRepository = 'Remsely/civ6-russia-alexander-ii'
$releaseArchive = "dist/release/RemselysAlexanderII-$releaseTag.zip"
$releaseNotes = '<release-notes-file>'
git tag $releaseTag
git -c 'credential.helper=' -c 'credential.helper=!"C:/Program Files/GitHub CLI/gh.exe" auth git-credential' push "https://github.com/$releaseRepository.git" "refs/tags/$releaseTag"
& 'C:/Program Files/GitHub CLI/gh.exe' release create $releaseTag $releaseArchive "$releaseArchive.sha256" --repo $releaseRepository --verify-tag --title $releaseTag --notes-file $releaseNotes
```

For an alpha, append `--prerelease` to the release command.

The archive contains the mod manifest and every `<Files>` entry. Development files and documentation stay in the repository.

## Steam Workshop

The Workshop description, preview and settings are in `workshop/description.bbcode`, `workshop/preview.png` and `workshop/workshop.json`. Generate the 512 × 512 preview with `tools/make_preview.py`. The draft uses hidden visibility (`visibility` 2). Upload the verified mod via ModBuddy or steamcmd from an account that owns Civilization VI. After publishing, record the item ID in the `publishedfileid` field of `workshop.json`. The mod ships Windows and macOS BLPs. In-game verification currently covers Windows.
